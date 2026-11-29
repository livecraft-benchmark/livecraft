package livecraft;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.datafixers.util.Either;
import com.mojang.datafixers.util.Pair;
import java.util.ArrayDeque;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.Optional;
import net.minecraft.commands.arguments.blocks.BlockStateParser;
import net.minecraft.core.BlockPos;
import net.minecraft.core.Holder;
import net.minecraft.core.HolderSet;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.core.registries.Registries;
import net.minecraft.resources.ResourceKey;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerLevel;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.entity.boss.enderdragon.EndCrystal;
import net.minecraft.world.entity.boss.enderdragon.EnderDragon;
import net.minecraft.world.level.Level;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.chunk.status.ChunkStatus;
import net.minecraft.world.level.dimension.end.EndDragonFight;
import net.minecraft.world.level.levelgen.Heightmap;
import net.minecraft.world.level.levelgen.feature.SpikeFeature;
import net.minecraft.world.level.levelgen.structure.BoundingBox;
import net.minecraft.world.level.levelgen.structure.Structure;
import net.minecraft.world.level.levelgen.structure.StructureStart;

/**
 * Host-only, read-only server state that vanilla commands cannot report: block counts around the
 * player, the dragon fight, the respawn point and structure starts. Runs on the server thread.
 */
final class Probe {
	private static final int MAX_RADIUS = 16;

	private Probe() {
	}

	static JsonObject run(MinecraftServer server, ServerPlayer player, JsonObject request) throws Exception {
		JsonObject reply = new JsonObject();
		reply.addProperty("ok", true);
		if (player != null) {
			reply.addProperty("dimension", player.level().dimension().location().toString());
			reply.add("pos", xyz(player.getX(), player.getY(), player.getZ()));
			BlockPos spawn = player.getRespawnPosition();
			if (spawn != null) {
				JsonObject respawn = new JsonObject();
				respawn.addProperty("dimension", player.getRespawnDimension().location().toString());
				respawn.add("pos", xyz(spawn.getX(), spawn.getY(), spawn.getZ()));
				reply.add("respawn", respawn);
			}
		}
		BlockPos worldSpawn = server.overworld().getSharedSpawnPos();
		reply.add("world_spawn", xyz(worldSpawn.getX(), worldSpawn.getY(), worldSpawn.getZ()));
		if (request.has("surface")) {
			// Top of the highest motion-blocking, non-leaf block of an Overworld column (generates it if needed).
			JsonArray xz = request.getAsJsonArray("surface");
			int x = xz.get(0).getAsInt(), z = xz.get(1).getAsInt();
			ServerLevel overworld = server.overworld();
			overworld.getChunk(x >> 4, z >> 4);
			reply.addProperty("surface_y", overworld.getHeight(Heightmap.Types.MOTION_BLOCKING_NO_LEAVES, x, z));
		}
		if (request.has("near")) {
			JsonArray counts = new JsonArray();
			for (JsonElement query : request.getAsJsonArray("near")) {
				JsonObject q = query.getAsJsonObject();
				// Centre: "at" (+ "dimension") if given, else the player.
				ServerLevel level;
				BlockPos center;
				if (q.has("at")) {
					JsonArray at = q.getAsJsonArray("at");
					level = server.getLevel(ResourceKey.create(Registries.DIMENSION, ResourceLocation.parse(q.get("dimension").getAsString())));
					center = BlockPos.containing(at.get(0).getAsDouble(), at.get(1).getAsDouble(), at.get(2).getAsDouble());
				} else if (player != null) {
					level = player.serverLevel();
					center = player.blockPosition();
				} else {
					level = null;
					center = null;
				}
				counts.add(level == null ? 0 : countNear(level, center, q.get("block").getAsString(),
						Math.min(q.get("radius").getAsInt(), MAX_RADIUS)));
			}
			reply.add("near", counts);
		}
		if (request.has("enclosed") && player != null) {
			reply.add("enclosed", enclosed(player, request.get("enclosed").getAsInt()));
		}
		if (request.has("dragon") && request.get("dragon").getAsBoolean()) {
			reply.add("dragon", dragon(server));
		}
		if (request.has("structure")) {
			reply.add("structure", structure(server, player, request.getAsJsonObject("structure")));
		}
		return reply;
	}

	private static JsonArray xyz(double x, double y, double z) {
		JsonArray a = new JsonArray();
		a.add(x);
		a.add(y);
		a.add(z);
		return a;
	}

	/** Blocks matching a block[state] string in the cube of the given radius around a centre (loaded chunks only). */
	private static int countNear(ServerLevel level, BlockPos center, String spec, int radius) throws Exception {
		// "minecraft:bed[part=head]" or a tag such as "#minecraft:beds"
		Either<BlockStateParser.BlockResult, BlockStateParser.TagResult> target =
				BlockStateParser.parseForTesting(BuiltInRegistries.BLOCK.asLookup(), spec, false);
		BlockPos.MutableBlockPos pos = new BlockPos.MutableBlockPos();
		int count = 0;
		for (int dx = -radius; dx <= radius; dx++) {
			for (int dz = -radius; dz <= radius; dz++) {
				int x = center.getX() + dx, z = center.getZ() + dz;
				if (!level.hasChunk(x >> 4, z >> 4)) {
					continue;
				}
				for (int dy = -radius; dy <= radius; dy++) {
					pos.set(x, center.getY() + dy, z);
					if (matches(level.getBlockState(pos), target)) {
						count++;
					}
				}
			}
		}
		return count;
	}

	/**
	 * Flood-fill the passable cells (empty collision shape) connected to the player's feet and head. The
	 * space is enclosed when no reached cell sees the sky and the fill stops on its own within maxCells:
	 * walls, a roof and doors (which have collision shapes) bound it.
	 */
	private static JsonObject enclosed(ServerPlayer player, int maxCells) {
		ServerLevel level = player.serverLevel();
		BlockPos start = player.blockPosition();
		ArrayDeque<BlockPos> queue = new ArrayDeque<>();
		Set<BlockPos> seen = new HashSet<>();
		queue.add(start);
		queue.add(start.above());
		seen.addAll(queue);
		boolean sky = false;
		while (!queue.isEmpty() && seen.size() <= maxCells && !sky) {
			BlockPos pos = queue.poll();
			if (!level.isLoaded(pos) || level.canSeeSky(pos)) {
				sky = true;
				break;
			}
			for (net.minecraft.core.Direction d : net.minecraft.core.Direction.values()) {
				BlockPos next = pos.relative(d);
				if (!seen.contains(next) && level.getBlockState(next).getCollisionShape(level, next).isEmpty()) {
					seen.add(next);
					queue.add(next);
				}
			}
		}
		JsonObject out = new JsonObject();
		out.addProperty("enclosed", !sky && seen.size() <= maxCells);
		out.addProperty("cells", seen.size());
		out.addProperty("sky", sky);
		out.addProperty("light", level.getMaxLocalRawBrightness(start.above()));
		return out;
	}

	private static <T extends Comparable<T>> String valueName(BlockState state, Property<T> property) {
		return property.getName(state.getValue(property));
	}

	private static boolean matches(BlockState state, Either<BlockStateParser.BlockResult, BlockStateParser.TagResult> target) {
		if (target.right().isPresent()) {
			BlockStateParser.TagResult tag = target.right().get();
			if (!state.is(tag.tag())) {
				return false;
			}
			for (Map.Entry<String, String> property : tag.vagueProperties().entrySet()) {
				Property<?> p = state.getBlock().getStateDefinition().getProperty(property.getKey());
				if (p == null || !valueName(state, p).equals(property.getValue())) {
					return false;
				}
			}
			return true;
		}
		BlockStateParser.BlockResult block = target.left().get();
		if (!state.is(block.blockState().getBlock())) {
			return false;
		}
		for (Map.Entry<Property<?>, Comparable<?>> property : block.properties().entrySet()) {
			if (!state.getValue(property.getKey()).equals(property.getValue())) {
				return false;
			}
		}
		return true;
	}

	private static JsonObject dragon(MinecraftServer server) {
		JsonObject out = new JsonObject();
		ServerLevel end = server.getLevel(Level.END);
		EndDragonFight fight = end == null ? null : end.getDragonFight();
		out.addProperty("present", fight != null);
		if (fight == null) {
			return out;
		}
		// Counted live like EndDragonFight.updateCrystalCount (its cached value starts at 0 and is
		// rescanned only every 100 ticks); valid only while every spike top is loaded.
		int crystals = 0;
		boolean loaded = true;
		for (SpikeFeature.EndSpike spike : SpikeFeature.getSpikesForLevel(end)) {
			loaded &= end.hasChunk(spike.getCenterX() >> 4, spike.getCenterZ() >> 4);
			crystals += end.getEntitiesOfClass(EndCrystal.class, spike.getTopBoundingBox()).size();
		}
		out.addProperty("arena_loaded", loaded);
		if (loaded) {
			out.addProperty("crystals_alive", crystals);
		}
		out.addProperty("previously_killed", fight.hasPreviouslyKilledDragon());
		EnderDragon dragon = end.getDragons().isEmpty() ? null : end.getDragons().get(0);
		if (dragon != null) {
			out.addProperty("health", dragon.getHealth());
			out.addProperty("alive", dragon.isAlive());
		}
		return out;
	}

	/**
	 * Nearest start of a structure from a point (default: the player): its locate position, the
	 * first piece's bounding box and a standable spot inside it (two air blocks over a solid one).
	 */
	private static JsonObject structure(MinecraftServer server, ServerPlayer player, JsonObject q) {
		ResourceKey<Level> dimension = ResourceKey.create(Registries.DIMENSION,
				ResourceLocation.parse(q.has("dimension") ? q.get("dimension").getAsString() : "minecraft:overworld"));
		ServerLevel level = server.getLevel(dimension);
		JsonObject out = new JsonObject();
		Optional<Holder.Reference<Structure>> holder = server.registryAccess().registryOrThrow(Registries.STRUCTURE)
				.getHolder(ResourceKey.create(Registries.STRUCTURE, ResourceLocation.parse(q.get("id").getAsString())));
		if (level == null || holder.isEmpty()) {
			out.addProperty("error", "unknown dimension or structure");
			return out;
		}
		BlockPos from;
		if (q.has("from")) {
			JsonArray f = q.getAsJsonArray("from");
			from = BlockPos.containing(f.get(0).getAsDouble(), 64, f.get(1).getAsDouble());
		} else if (player != null) {
			from = player.blockPosition();
		} else {
			from = level.getSharedSpawnPos();
		}
		int searchChunks = q.has("search_chunks") ? q.get("search_chunks").getAsInt() : 100;
		Pair<BlockPos, Holder<Structure>> found = level.getChunkSource().getGenerator()
				.findNearestMapStructure(level, HolderSet.direct(holder.get()), from, searchChunks, false);
		if (found == null) {
			out.addProperty("found", false);
			return out;
		}
		BlockPos at = found.getFirst();
		out.addProperty("found", true);
		out.add("locate", xyz(at.getX(), at.getY(), at.getZ()));
		if (!q.has("piece") || !q.get("piece").getAsBoolean()) {
			return out;
		}
		StructureStart start = level.getChunk(at.getX() >> 4, at.getZ() >> 4, ChunkStatus.STRUCTURE_STARTS)
				.getStartForStructure(holder.get().value());
		if (start == null || !start.isValid() || start.getPieces().isEmpty()) {
			return out;
		}
		// Default: the start piece. "piece_type" (e.g. "minecraft:shpr", the stronghold portal room) picks another.
		net.minecraft.world.level.levelgen.structure.StructurePiece piece = start.getPieces().get(0);
		if (q.has("piece_type")) {
			ResourceLocation wanted = ResourceLocation.parse(q.get("piece_type").getAsString());
			piece = null;
			for (var candidate : start.getPieces()) {
				if (wanted.equals(BuiltInRegistries.STRUCTURE_PIECE.getKey(candidate.getType()))) {
					piece = candidate;
					break;
				}
			}
			if (piece == null) {
				out.addProperty("error", "no piece of type " + wanted);
				return out;
			}
		}
		BoundingBox box = piece.getBoundingBox();
		JsonArray bbox = new JsonArray();
		for (int v : new int[]{box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ()}) {
			bbox.add(v);
		}
		out.add("piece_bbox", bbox);
		// Generates the piece's chunks if needed so the spot reflects real blocks.
		BlockPos.MutableBlockPos p = new BlockPos.MutableBlockPos();
		if (q.has("frames") && q.get("frames").getAsBoolean()) {
			JsonArray frames = new JsonArray();
			for (BlockPos f : BlockPos.betweenClosed(box.minX(), box.minY(), box.minZ(), box.maxX(), box.maxY(), box.maxZ())) {
				BlockState state = level.getBlockState(f);
				if (state.is(net.minecraft.world.level.block.Blocks.END_PORTAL_FRAME)) {
					JsonObject frame = new JsonObject();
					frame.add("pos", xyz(f.getX(), f.getY(), f.getZ()));
					frame.addProperty("facing", state.getValue(net.minecraft.world.level.block.EndPortalFrameBlock.FACING).getSerializedName());
					frame.addProperty("eye", state.getValue(net.minecraft.world.level.block.EndPortalFrameBlock.HAS_EYE));
					frames.add(frame);
				}
			}
			out.add("frames", frames);
		}
		if (q.has("bed_spot") && q.get("bed_spot").getAsBoolean()) {
			// Two neighbouring standable cells along x (air, air above, solid floor), not on the portal.
			search:
			for (int y = box.minY(); y <= box.maxY() - 1; y++) {
				for (int x = box.minX(); x < box.maxX(); x++) {
					for (int z = box.minZ(); z <= box.maxZ(); z++) {
						boolean ok = true;
						for (int dx = 0; dx <= 1 && ok; dx++) {
							BlockPos c = new BlockPos(x + dx, y, z);
							ok = level.getBlockState(c).isAir() && level.getBlockState(c.above()).isAir()
									&& level.getBlockState(c.below()).isSolidRender(level, c.below());
						}
						if (ok) {
							out.add("bed_spot", xyz(x, y, z));
							break search;
						}
					}
				}
			}
		}
		for (int y = box.minY(); y <= box.maxY() - 1; y++) {
			for (int x = box.minX(); x <= box.maxX(); x++) {
				for (int z = box.minZ(); z <= box.maxZ(); z++) {
					p.set(x, y, z);
					if (level.getBlockState(p).isAir() && level.getBlockState(p.above()).isAir()
							&& level.getBlockState(p.below()).isSolidRender(level, p.below())) {
						out.add("spot", xyz(x + 0.5, y, z + 0.5));
						return out;
					}
				}
			}
		}
		return out;
	}
}
