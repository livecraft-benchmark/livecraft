package livecraft;

import com.google.gson.JsonArray;
import com.google.gson.JsonObject;
import net.minecraft.commands.CommandSource;
import net.minecraft.commands.CommandSourceStack;
import net.minecraft.network.chat.Component;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.level.ServerPlayer;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.TimeUnit;

/**
 * Host-side evaluation operations shared by the client's integrated server (Controller) and a dedicated
 * server (ServerHost), so the visual and the code interface are scored by exactly the same code:
 * a command run as the evaluated player with its success/result from the command callback, and the
 * read-only Probe. Both run on the server thread between ticks.
 */
public final class HostOps {
	static final long TIMEOUT_MS = 30_000;

	private HostOps() {
	}

	/** The evaluated player: by name if given (a dedicated server may also host a recording spectator), else the first. */
	static ServerPlayer player(MinecraftServer server, String name) {
		if (name != null && !name.isEmpty()) {
			return server.getPlayerList().getPlayerByName(name);
		}
		return server.getPlayerList().getPlayers().isEmpty() ? null : server.getPlayerList().getPlayers().get(0);
	}

	/** Run a command with the player's context (@s, ~ ~ ~, dimension); reply {ok, success, result, messages}. */
	static JsonObject command(MinecraftServer server, String playerName, String command) throws Exception {
		List<String> messages = new ArrayList<>();
		CommandSource capture = new CommandSource() {
			@Override
			public void sendSystemMessage(Component component) {
				synchronized (messages) {
					messages.add(component.getString());
				}
			}

			@Override
			public boolean acceptsSuccess() {
				return true;
			}

			@Override
			public boolean acceptsFailure() {
				return true;
			}

			@Override
			public boolean shouldInformAdmins() {
				return false;
			}
		};
		CompletableFuture<int[]> result = new CompletableFuture<>();
		server.execute(() -> {
			try {
				int[] outcome = {0, 0};
				ServerPlayer player = player(server, playerName);
				CommandSourceStack source = server.createCommandSourceStack().withSource(capture).withPermission(4)
						.withCallback((success, value) -> {
							outcome[0] = success ? 1 : 0;
							outcome[1] = value;
						});
				if (player != null) {
					// Same context as the player typing it: @s, ~ ~ ~ and the player's dimension.
					source = source.withEntity(player).withPosition(player.position()).withLevel(player.serverLevel())
							.withRotation(player.getRotationVector());
				}
				server.getCommands().performPrefixedCommand(source, command.startsWith("/") ? command.substring(1) : command);
				result.complete(outcome);
			} catch (Throwable error) {
				result.completeExceptionally(error);
			}
		});
		int[] outcome = result.get(TIMEOUT_MS, TimeUnit.MILLISECONDS);
		JsonObject reply = new JsonObject();
		reply.addProperty("ok", true);
		reply.addProperty("success", outcome[0] == 1);
		reply.addProperty("result", outcome[1]);
		JsonArray output = new JsonArray();
		synchronized (messages) {
			messages.forEach(output::add);
		}
		reply.add("messages", output);
		return reply;
	}

	/** Read-only server state (see Probe) for the named player. */
	static JsonObject probe(MinecraftServer server, String playerName, JsonObject request) throws Exception {
		CompletableFuture<JsonObject> result = new CompletableFuture<>();
		server.execute(() -> {
			try {
				result.complete(Probe.run(server, player(server, playerName), request));
			} catch (Throwable error) {
				result.completeExceptionally(error);
			}
		});
		return result.get(TIMEOUT_MS, TimeUnit.MILLISECONDS);
	}
}
