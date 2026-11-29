package livecraft;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import com.mojang.blaze3d.pipeline.RenderTarget;
import com.mojang.blaze3d.platform.GlStateManager;
import com.mojang.blaze3d.platform.NativeImage;
import livecraft.mixin.BackupConfirmScreenAccessor;
import livecraft.mixin.BlockableEventLoopInvoker;
import livecraft.mixin.ConfirmScreenAccessor;
import livecraft.mixin.DatapackLoadFailureScreenAccessor;
import livecraft.mixin.MouseHandlerInvoker;
import net.minecraft.client.Minecraft;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.gui.screens.BackupConfirmScreen;
import net.minecraft.client.gui.screens.ConfirmScreen;
import net.minecraft.client.gui.screens.DatapackLoadFailureScreen;
import net.minecraft.client.gui.screens.Screen;
import net.minecraft.network.chat.contents.TranslatableContents;
import net.minecraft.client.gui.screens.GenericMessageScreen;
import net.minecraft.client.gui.screens.LevelLoadingScreen;
import net.minecraft.client.gui.screens.ProgressScreen;
import net.minecraft.client.gui.screens.ReceivingLevelScreen;
import net.minecraft.client.gui.screens.TitleScreen;
import net.minecraft.client.gui.screens.inventory.AbstractContainerScreen;
import net.minecraft.client.renderer.texture.DynamicTexture;
import net.minecraft.client.server.IntegratedServer;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.core.BlockPos;
import net.minecraft.core.registries.BuiltInRegistries;
import net.minecraft.world.effect.MobEffectInstance;
import net.minecraft.world.entity.Entity;
import net.minecraft.world.level.block.state.BlockState;
import net.minecraft.world.level.block.state.properties.Property;
import net.minecraft.world.level.material.FluidState;
import net.minecraft.world.phys.BlockHitResult;
import net.minecraft.world.phys.HitResult;
import net.minecraft.network.chat.Component;
import net.minecraft.resources.ResourceLocation;
import net.minecraft.server.level.ServerPlayer;
import net.minecraft.world.Difficulty;
import net.minecraft.world.entity.player.Inventory;
import net.minecraft.world.inventory.AbstractContainerMenu;
import net.minecraft.world.inventory.MenuType;
import net.minecraft.world.inventory.Slot;
import net.minecraft.world.item.ItemStack;
import net.minecraft.world.level.GameRules;
import net.minecraft.world.level.GameType;
import net.minecraft.world.level.LevelSettings;
import net.minecraft.world.level.WorldDataConfiguration;
import net.minecraft.world.level.levelgen.WorldOptions;
import net.minecraft.world.level.levelgen.presets.WorldPresets;
import net.minecraft.world.level.storage.LevelResource;
import org.lwjgl.opengl.GL11;
import org.lwjgl.opengl.GL30;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;

/**
 * Render-thread side of the environment.
 *
 * Before a world is ready the game loop runs freely and requests are polled.
 * In a world the loop is lock-stepped: each frame blocks for a request, a
 * "step" applies the virtual input, runs one client tick plus one server tick,
 * renders, and replies with the frame and host-side state.
 */
public final class Controller {
	public static Controller INSTANCE;

	private static final ResourceLocation CURSOR = ResourceLocation.fromNamespaceAndPath("livecraft", "cursor");
	private static final int CURSOR_SIZE = 16;
	private static final long SERVER_TICK_TIMEOUT_MS = 60_000;

	public final VirtualInput input = new VirtualInput();
	private final Bridge bridge;
	private boolean lockstep;
	private JsonObject step;
	private long tick;
	private ByteBuffer pixels;
	private byte[] frame = new byte[0];
	private int frameLength;
	private int frameWidth;
	private int frameHeight;
	private boolean cursorLoaded;
	private Screen answeredPrompt;
	// Per-step phase timestamps (ns): input applied, client tick done, server tick done, rendered.
	private long tInput;
	private long tClient;
	private long tServer;

	Controller(Bridge bridge) {
		this.bridge = bridge;
	}

	public boolean lockstep() {
		return lockstep;
	}

	public int ticksThisFrame() {
		return step != null ? 1 : 0;
	}

	// ---- frame hooks -------------------------------------------------------

	public void beforeFrame(Minecraft mc) {
		if (lockstep && (mc.player == null || mc.level == null || mc.getSingleplayerServer() == null)) {
			leaveLockstep();
		}
		if (!lockstep && inWorld(mc)) {
			enterLockstep();
		}
		if (!lockstep) {
			JsonObject request;
			while ((request = bridge.poll(0)) != null) {
				handle(mc, request);
			}
			// Community maps (experimental features, custom worldgen, older versions) ask whether
			// to back up first; we load a private copy, so continue without a backup.
			// Once per prompt: proceeding loads asynchronously while the prompt is still shown.
			if (mc.screen != null && mc.screen != answeredPrompt) {
				answerLoadingPrompt(mc.screen);
			}
			return;
		}
		// Lock-step: block until a step arrives; other requests are answered meanwhile.
		while (step == null) {
			JsonObject request = bridge.poll(1000);
			if (request != null) {
				handle(mc, request);
			}
			if (mc.player == null) {
				return;
			}
		}
	}

	public void afterClientTick(Minecraft mc) {
		if (!lockstep || step == null) {
			return;
		}
		tClient = System.nanoTime();
		NetSync.clientToServer(mc, mc.getSingleplayerServer());
		try {
			if (!ServerSync.step(SERVER_TICK_TIMEOUT_MS)) {
				throw new IllegalStateException("Integrated server did not finish the tick");
			}
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			throw new IllegalStateException(e);
		}
		// Apply what the server sent during its tick before rendering.
		NetSync.serverToClient(mc, mc.getSingleplayerServer());
		((BlockableEventLoopInvoker) mc).livecraft$runAllTasks();
		tServer = System.nanoTime();
	}

	public void beforeBlit(Minecraft mc) {
		if (step == null) {
			return;
		}
		JsonObject request = step;
		step = null;
		tick++;
		boolean wantFrame = !request.has("frame") || request.get("frame").getAsBoolean();
		long tRender = System.nanoTime();
		if (wantFrame) {
			capture(mc.getMainRenderTarget());
		}
		JsonObject obs = observation(mc);
		JsonObject timing = new JsonObject();
		timing.addProperty("client_tick", (tClient - tInput) / 1e6);
		timing.addProperty("server_tick", (tServer - tClient) / 1e6);
		timing.addProperty("render", (tRender - tServer) / 1e6);
		timing.addProperty("readback", (System.nanoTime() - tRender) / 1e6);
		obs.add("timing_ms", timing);
		bridge.send(obs, frame, wantFrame ? frameLength : 0);
	}

	public void drawCursor(GuiGraphics graphics) {
		Minecraft mc = Minecraft.getInstance();
		if (mc.screen == null || mc.getOverlay() != null || !lockstep) {
			return;
		}
		if (!cursorLoaded) {
			loadCursor(mc);
		}
		double scale = mc.getWindow().getGuiScale();
		graphics.pose().pushPose();
		graphics.pose().translate(0, 0, 1000);
		graphics.pose().scale((float) (1 / scale), (float) (1 / scale), 1);
		graphics.blit(CURSOR, (int) Math.round(mc.mouseHandler.xpos()), (int) Math.round(mc.mouseHandler.ypos()),
				0, 0, CURSOR_SIZE, CURSOR_SIZE, CURSOR_SIZE, CURSOR_SIZE);
		graphics.pose().popPose();
	}

	/**
	 * World-open prompts that would block an unattended load:
	 * "back up first?" (experimental settings, custom worldgen, other versions) -> continue without backup;
	 * map datapack failed to load -> safe mode (vanilla data only);
	 * bundled resource pack failed (e.g. shaders) -> continue with vanilla resources.
	 * Other confirm screens are left alone.
	 */
	private void answerLoadingPrompt(Screen screen) {
		if (screen instanceof BackupConfirmScreen backup) {
			answeredPrompt = screen;
			EnvMod.LOGGER.info("World load prompt: continue without backup ({})", backup.getTitle().getString());
			((BackupConfirmScreenAccessor) backup).livecraft$onProceed().proceed(false, false);
		} else if (screen instanceof DatapackLoadFailureScreen) {
			answeredPrompt = screen;
			EnvMod.LOGGER.warn("World load prompt: map datapacks failed to load; using safe mode (vanilla data only)");
			((DatapackLoadFailureScreenAccessor) screen).livecraft$safeMode().run();
		} else if (screen instanceof ConfirmScreen confirm && confirm.getTitle().getContents() instanceof TranslatableContents key
				&& key.getKey().equals("multiplayer.texturePrompt.failure.line1")) {
			answeredPrompt = screen;
			EnvMod.LOGGER.warn("World load prompt: bundled resource pack failed; continuing with vanilla resources");
			((ConfirmScreenAccessor) confirm).livecraft$callback().accept(true);
		}
	}

	/** Without Fabric API mod assets are not in the resource manager; register the texture directly. */
	private void loadCursor(Minecraft mc) {
		cursorLoaded = true;
		try (InputStream in = Controller.class.getResourceAsStream("/livecraft_cursor.png")) {
			mc.getTextureManager().register(CURSOR, new DynamicTexture(NativeImage.read(in)));
		} catch (IOException | NullPointerException e) {
			EnvMod.LOGGER.error("Cannot load the cursor texture", e);
		}
	}

	// ---- requests ----------------------------------------------------------

	private void handle(Minecraft mc, JsonObject request) {
		String op = request.has("op") ? request.get("op").getAsString() : "";
		try {
			switch (op) {
				case "status" -> reply(status(mc));
                case "join_server" -> {
                    requireTitle(mc);
                    String address = request.get("address").getAsString();
                    net.minecraft.client.gui.screens.ConnectScreen.startConnecting(new TitleScreen(), mc,
                        net.minecraft.client.multiplayer.resolver.ServerAddress.parseString(address),
                        new net.minecraft.client.multiplayer.ServerData("Recorder", address,
                            net.minecraft.client.multiplayer.ServerData.Type.OTHER), false, null);
                    reply(ok());
                }
                case "capture" -> {
                    capture(mc.getMainRenderTarget());
                    bridge.send(observation(mc), frame, frameLength);
                }
				case "create_world" -> reply(createWorld(mc, request));
				case "open_world" -> reply(openWorld(mc, request));
				case "step" -> beginStep(mc, request);
				case "observe" -> bridge.send(observation(mc), frame, frameLength);
				case "command" -> reply(command(mc, request.get("command").getAsString()));
				case "probe" -> reply(probe(mc, request));
				case "hud" -> reply(hud(mc));
				case "save" -> reply(save(mc));
				case "quit" -> {
					reply(ok());
					mc.stop();
				}
				default -> throw new IllegalArgumentException("Unknown op: " + op);
			}
		} catch (Exception e) {
			EnvMod.LOGGER.warn("Request {} failed", op, e);
			JsonObject error = new JsonObject();
			error.addProperty("error", e.toString());
			reply(error);
		}
	}

	private void reply(JsonObject header) {
		bridge.send(header, null, 0);
	}

	private static JsonObject ok() {
		JsonObject result = new JsonObject();
		result.addProperty("ok", true);
		return result;
	}

	private JsonObject status(Minecraft mc) {
		JsonObject result = new JsonObject();
		String state;
		if (lockstep) {
			state = "ready";
		} else if (mc.getOverlay() != null) {
			state = "starting";
		} else if (mc.level == null && mc.screen instanceof TitleScreen) {
			state = "title";
		} else {
			state = "loading";
		}
		result.addProperty("state", state);
		result.addProperty("screen", mc.screen == null ? null : mc.screen.getClass().getName());
		result.addProperty("width", mc.getWindow().getWidth());
		result.addProperty("height", mc.getWindow().getHeight());
		return result;
	}

	private void requireTitle(Minecraft mc) {
		if (mc.level != null || mc.getOverlay() != null || !(mc.screen instanceof TitleScreen)) {
			throw new IllegalStateException("A world can only be opened from the title screen");
		}
	}

	private JsonObject createWorld(Minecraft mc, JsonObject request) {
		requireTitle(mc);
		String name = request.get("name").getAsString();
		long seed = request.get("seed").getAsLong();
		Difficulty difficulty = Difficulty.byName(string(request, "difficulty", "normal"));
		GameType mode = GameType.byName(string(request, "game_mode", "survival"));
		boolean structures = !request.has("structures") || request.get("structures").getAsBoolean();
		GameRules rules = new GameRules();
		// No death screen: the player respawns at once, as in the legacy environment.
		rules.getRule(GameRules.RULE_DO_IMMEDIATE_RESPAWN).set(true, null);
		LevelSettings settings = new LevelSettings(name, mode, false, difficulty, true, rules, WorldDataConfiguration.DEFAULT);
		mc.createWorldOpenFlows().createFreshLevel(name, settings, new WorldOptions(seed, structures, false),
				WorldPresets::createNormalWorldDimensions, new TitleScreen());
		return ok();
	}

	private JsonObject openWorld(Minecraft mc, JsonObject request) {
		requireTitle(mc);
		mc.createWorldOpenFlows().openWorld(request.get("name").getAsString(), () -> mc.setScreen(new TitleScreen()));
		return ok();
	}

	private void beginStep(Minecraft mc, JsonObject request) {
		if (!lockstep) {
			throw new IllegalStateException("No world is ready");
		}
		input.apply(mc, (MouseHandlerInvoker) mc.mouseHandler, request);
		step = request;
		tInput = System.nanoTime();
	}

	private JsonObject command(Minecraft mc, String command) throws Exception {
		return HostOps.command(requireServer(mc), null, command);
	}

	/** Read-only server state for evaluation (see Probe); runs between ticks, never advances the game. */
	private JsonObject probe(Minecraft mc, JsonObject request) throws Exception {
		return HostOps.probe(requireServer(mc), null, request);
	}

	private JsonObject save(Minecraft mc) throws Exception {
		IntegratedServer server = requireServer(mc);
		CompletableFuture<String> path = new CompletableFuture<>();
		server.execute(() -> {
			try {
				server.getPlayerList().saveAll();
				server.saveAllChunks(false, true, true);
				path.complete(server.getWorldPath(LevelResource.ROOT).toAbsolutePath().normalize().toString());
			} catch (Throwable error) {
				path.completeExceptionally(error);
			}
		});
		JsonObject reply = ok();
		reply.addProperty("path", path.get(SERVER_TICK_TIMEOUT_MS, TimeUnit.MILLISECONDS));
		return reply;
	}

	private static IntegratedServer requireServer(Minecraft mc) {
		IntegratedServer server = mc.getSingleplayerServer();
		if (server == null) {
			throw new IllegalStateException("No world is open");
		}
		return server;
	}

	// ---- lock-step ---------------------------------------------------------

	private static boolean inWorld(Minecraft mc) {
		return mc.player != null && mc.level != null && mc.getSingleplayerServer() != null && mc.getOverlay() == null
				&& !(mc.screen instanceof LevelLoadingScreen || mc.screen instanceof ReceivingLevelScreen
				|| mc.screen instanceof GenericMessageScreen || mc.screen instanceof ProgressScreen);
	}

	private void enterLockstep() {
		try {
			ServerSync.activate();
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			return;
		}
		lockstep = true;
		tick = 0;
		EnvMod.LOGGER.info("World ready; lock-step enabled");
	}

	private void leaveLockstep() {
		ServerSync.deactivate();
		lockstep = false;
		step = null;
		input.reset();
	}

	// ---- observation -------------------------------------------------------

	private void capture(RenderTarget target) {
		int width = target.width;
		int height = target.height;
		int size = width * height * 3;
		if (pixels == null || pixels.capacity() < size) {
			pixels = ByteBuffer.allocateDirect(size);
			frame = new byte[size];
		}
		pixels.clear();
		GlStateManager._glBindFramebuffer(GL30.GL_READ_FRAMEBUFFER, target.frameBufferId);
		GL11.glPixelStorei(GL11.GL_PACK_ALIGNMENT, 1);
		GL11.glReadPixels(0, 0, width, height, GL11.GL_RGB, GL11.GL_UNSIGNED_BYTE, pixels);
		GlStateManager._glBindFramebuffer(GL30.GL_READ_FRAMEBUFFER, 0);
		pixels.get(0, frame, 0, size);
		frameLength = size;
		frameWidth = width;
		frameHeight = height;
	}

	private JsonObject observation(Minecraft mc) {
		JsonObject obs = new JsonObject();
		obs.addProperty("tick", tick);
		obs.addProperty("width", frameWidth);
		obs.addProperty("height", frameHeight);
		obs.addProperty("screen", mc.screen == null ? null : mc.screen.getClass().getName());
		obs.addProperty("is_gui_open", mc.screen != null);
		// Effective scale: the game lowers the option until the GUI fits the window.
		obs.addProperty("gui_scale", mc.getWindow().getGuiScale());
		JsonArray cursor = new JsonArray();
		cursor.add(mc.mouseHandler.xpos());
		cursor.add(mc.mouseHandler.ypos());
		obs.add("cursor", cursor);
		if (mc.player != null) {
			var player = mc.player;
			obs.addProperty("health", player.getHealth());
			obs.addProperty("food", player.getFoodData().getFoodLevel());
			obs.addProperty("saturation", player.getFoodData().getSaturationLevel());
			obs.addProperty("air", player.getAirSupply());
			obs.addProperty("xp_level", player.experienceLevel);
			obs.addProperty("is_dead", player.isDeadOrDying());
			obs.addProperty("dimension", player.level().dimension().location().toString());
			JsonArray pos = new JsonArray();
			pos.add(player.getX());
			pos.add(player.getY());
			pos.add(player.getZ());
			obs.add("pos", pos);
			obs.addProperty("yaw", player.getYRot());
			obs.addProperty("pitch", player.getXRot());
			Inventory inventory = player.getInventory();
			obs.addProperty("selected_slot", inventory.selected);
			JsonArray items = new JsonArray();
			for (int slot = 0; slot < inventory.getContainerSize(); slot++) {
				ItemStack stack = inventory.getItem(slot);
				if (!stack.isEmpty()) {
					JsonObject item = new JsonObject();
					item.addProperty("slot", slot);
					item.addProperty("item", BuiltInRegistries.ITEM.getKey(stack.getItem()).toString());
					item.addProperty("count", stack.getCount());
					items.add(item);
				}
			}
			obs.add("inventory", items);
			// The open container (crafting grid, chest, furnace...) as the client sees it.
			if (mc.screen instanceof AbstractContainerScreen<?> container) {
				AbstractContainerMenu menu = container.getMenu();
				JsonArray slots = new JsonArray();
				for (Slot slot : menu.slots) {
					if (slot.hasItem()) {
						JsonObject item = new JsonObject();
						item.addProperty("index", slot.index);
						item.addProperty("item", BuiltInRegistries.ITEM.getKey(slot.getItem().getItem()).toString());
						item.addProperty("count", slot.getItem().getCount());
						slots.add(item);
					}
				}
				obs.addProperty("container", BuiltInRegistries.MENU.getKey(menuType(menu)) == null ? "inventory"
						: BuiltInRegistries.MENU.getKey(menuType(menu)).toString());
				obs.add("container_slots", slots);
				ItemStack carried = menu.getCarried();
				obs.addProperty("carried", carried.isEmpty() ? null : BuiltInRegistries.ITEM.getKey(carried.getItem()) + " x" + carried.getCount());
			}
		}
		return obs;
	}

	/**
	 * What a human player can read from the HUD, the F3 debug screen and their own inventory, beyond the per-tick
	 * observation: biome, time of day, armor, XP progress, active effects and the F3 "Targeted Block / Fluid /
	 * Entity" lines. Client-side reads between ticks; never advances the game. Used by the hybrid visual setting.
	 */
	private JsonObject hud(Minecraft mc) {
		if (!lockstep || mc.player == null || mc.level == null) {
			throw new IllegalStateException("No world is ready");
		}
		var player = mc.player;
		var level = mc.level;
		JsonObject hud = observation(mc);
		BlockPos feet = player.blockPosition();
		hud.addProperty("biome", level.getBiome(feet).unwrapKey().map(key -> key.location().toString()).orElse("unknown"));
		hud.addProperty("day_time", level.getDayTime());
		hud.addProperty("max_health", player.getMaxHealth());
		hud.addProperty("armor", player.getArmorValue());
		hud.addProperty("xp_progress", player.experienceProgress);
		JsonArray effects = new JsonArray();
		for (MobEffectInstance effect : player.getActiveEffects()) {
			JsonObject e = new JsonObject();
			e.addProperty("id", effect.getEffect().unwrapKey().map(key -> key.location().toString()).orElse("unknown"));
			e.addProperty("level", effect.getAmplifier() + 1);
			e.addProperty("ticks", effect.isInfiniteDuration() ? -1 : effect.getDuration());
			effects.add(e);
		}
		hud.add("effects", effects);
		// As the F3 screen: the block and fluid on the crosshair ray up to 20 blocks, and the entity the crosshair is on
		// (within interaction range). "in_reach": the block is the one outlined and interactable right now.
		Entity camera = mc.getCameraEntity() == null ? player : mc.getCameraEntity();
		HitResult block = camera.pick(20.0, 1.0F, false);
		if (block.getType() == HitResult.Type.BLOCK) {
			BlockPos pos = ((BlockHitResult) block).getBlockPos();
			JsonObject target = blockTarget(pos, blockText(level.getBlockState(pos)));
			target.addProperty("face", ((BlockHitResult) block).getDirection().getName());
			target.addProperty("in_reach", mc.hitResult instanceof BlockHitResult hit && mc.hitResult.getType() == HitResult.Type.BLOCK
					&& hit.getBlockPos().equals(pos));
			hud.add("target_block", target);
		}
		HitResult liquid = camera.pick(20.0, 1.0F, true);
		if (liquid.getType() == HitResult.Type.BLOCK) {
			BlockPos pos = ((BlockHitResult) liquid).getBlockPos();
			FluidState fluid = level.getFluidState(pos);
			if (!fluid.isEmpty()) {
				hud.add("target_fluid", blockTarget(pos, BuiltInRegistries.FLUID.getKey(fluid.getType()).toString()));
			}
		}
		Entity entity = mc.crosshairPickEntity;
		if (entity != null) {
			JsonObject target = new JsonObject();
			target.addProperty("id", BuiltInRegistries.ENTITY_TYPE.getKey(entity.getType()).toString());
			if (entity.hasCustomName()) {
				target.addProperty("name", entity.getCustomName().getString());
			}
			hud.add("target_entity", target);
		}
		return hud;
	}

	private static JsonObject blockTarget(BlockPos pos, String id) {
		JsonObject target = new JsonObject();
		JsonArray xyz = new JsonArray();
		xyz.add(pos.getX());
		xyz.add(pos.getY());
		xyz.add(pos.getZ());
		target.add("pos", xyz);
		target.addProperty("id", id);
		return target;
	}

	/** "minecraft:oak_log[axis=y]": the id and block-state properties, as the F3 screen lists them. */
	private static String blockText(BlockState state) {
		StringBuilder text = new StringBuilder(BuiltInRegistries.BLOCK.getKey(state.getBlock()).toString());
		List<String> props = new ArrayList<>();
		for (Property<?> property : state.getProperties()) {
			props.add(property.getName() + "=" + propertyValue(state, property));
		}
		if (!props.isEmpty()) {
			text.append('[').append(String.join(",", props)).append(']');
		}
		return text.toString();
	}

	private static <T extends Comparable<T>> String propertyValue(BlockState state, Property<T> property) {
		return property.getName(state.getValue(property));
	}

	private static MenuType<?> menuType(AbstractContainerMenu menu) {
		try {
			return menu.getType();
		} catch (UnsupportedOperationException playerInventory) {
			return null;
		}
	}

	private static String string(JsonObject object, String key, String fallback) {
		JsonElement value = object.get(key);
		return value == null || value.isJsonNull() ? fallback : value.getAsString();
	}
}
