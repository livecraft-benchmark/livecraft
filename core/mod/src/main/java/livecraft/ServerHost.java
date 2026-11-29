package livecraft;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;
import net.fabricmc.api.DedicatedServerModInitializer;
import net.minecraft.server.MinecraftServer;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.io.OutputStreamWriter;
import java.io.Writer;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;

/**
 * Evaluation endpoint of a dedicated server (the code interface's world), so it is scored by the same
 * HostOps / Probe as the client's integrated server. Started only when -Dlivecraft.host.port is set;
 * listens on 127.0.0.1 only (the evaluator runs next to the server, agents never reach it).
 *
 * Protocol: one JSON object per line, one reply per line.
 *   {"type": "command", "command": "..."}   -> {ok, success, result, messages}   (run as the evaluated player)
 *   {"type": "probe", ...}                  -> Probe reply (same fields as the client's "probe" request)
 *   {"type": "state"}                       -> {ok, tick, player_online}
 * The evaluated player is -Dlivecraft.host.player (default "Agent").
 */
public final class ServerHost implements DedicatedServerModInitializer {
	public static volatile boolean codePaused = false;
	private static final String PLAYER = System.getProperty("livecraft.host.player", "Agent");

	@Override
	public void onInitializeServer() {
		// The server instance does not exist yet; DedicatedServerMixin calls start() once it is initialised.
	}

	public static void start(MinecraftServer server) {
		String port = System.getProperty("livecraft.host.port");
		if (port == null) {
			return;
		}
		try {
			ServerSocket socket = new ServerSocket(Integer.parseInt(port), 8, InetAddress.getLoopbackAddress());
			Thread accept = new Thread(() -> {
				while (!socket.isClosed()) {
					try {
						Socket client = socket.accept();
						Thread worker = new Thread(() -> serve(server, client), "livecraft-host-client");
						worker.setDaemon(true);
						worker.start();
					} catch (Exception ignored) {
						// socket closed with the server
					}
				}
			}, "livecraft-host");
			accept.setDaemon(true);
			accept.start();
			System.out.println("[livecraft] evaluation host listening on 127.0.0.1:" + port);
		} catch (Exception error) {
			throw new IllegalStateException("Cannot open the evaluation host port " + port, error);
		}
	}

	private static void serve(MinecraftServer server, Socket client) {
		try (client;
		     BufferedReader in = new BufferedReader(new InputStreamReader(client.getInputStream(), StandardCharsets.UTF_8));
		     Writer out = new OutputStreamWriter(client.getOutputStream(), StandardCharsets.UTF_8)) {
			String line;
			while ((line = in.readLine()) != null) {
				JsonObject reply;
				try {
					JsonObject request = JsonParser.parseString(line).getAsJsonObject();
					String type = request.get("type").getAsString();
					reply = switch (type) {
						case "command" -> HostOps.command(server, PLAYER, request.get("command").getAsString());
						case "probe" -> HostOps.probe(server, PLAYER, request);
						case "state" -> state(server);
						case "timing" -> timing(server, request);
						default -> error("unknown request type " + type);
					};
				} catch (Exception failure) {
					reply = error(failure.toString());
				}
				out.write(reply.toString());
				out.write('\n');
				out.flush();
			}
		} catch (Exception ignored) {
			// client went away
		}
	}

	private static JsonObject timing(MinecraftServer server, JsonObject request) {
		// Acknowledge on the server thread, after any in-flight tick has completed.
		return server.submit(() -> {
			codePaused = request.get("paused").getAsBoolean();
			return state(server);
		}).join();
	}

	private static JsonObject state(MinecraftServer server) {
		JsonObject reply = new JsonObject();
		reply.addProperty("ok", true);
		reply.addProperty("tick", server.getTickCount());
		reply.addProperty("paused", codePaused);
		reply.addProperty("player_online", HostOps.player(server, PLAYER) != null);
		return reply;
	}

	private static JsonObject error(String message) {
		JsonObject reply = new JsonObject();
		reply.addProperty("ok", false);
		reply.addProperty("error", message);
		return reply;
	}
}
