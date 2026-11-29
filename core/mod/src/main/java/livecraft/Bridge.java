package livecraft;

import com.google.gson.JsonObject;
import com.google.gson.JsonParser;

import java.io.BufferedInputStream;
import java.io.BufferedOutputStream;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;

/**
 * Loopback socket to the Python host. One client at a time.
 *
 * Request:  u32 length + UTF-8 JSON object.
 * Response: u32 length + UTF-8 JSON object, then u32 length + raw payload
 * (bottom-up RGB rows for frames; length 0 when there is no payload).
 */
public final class Bridge {
	private final ServerSocket server;
	private final BlockingQueue<JsonObject> inbox = new LinkedBlockingQueue<>();
	private volatile DataOutputStream out;

	public Bridge(int port) throws IOException {
		server = new ServerSocket(port, 1, InetAddress.getLoopbackAddress());
		Thread thread = new Thread(this::serve, "livecraft-bridge");
		thread.setDaemon(true);
		thread.start();
	}

	private void serve() {
		while (true) {
			try (Socket socket = server.accept()) {
				socket.setTcpNoDelay(true);
				DataInputStream in = new DataInputStream(new BufferedInputStream(socket.getInputStream(), 1 << 16));
				out = new DataOutputStream(new BufferedOutputStream(socket.getOutputStream(), 1 << 20));
				while (true) {
					byte[] body = new byte[in.readInt()];
					in.readFully(body);
					inbox.put(JsonParser.parseString(new String(body, StandardCharsets.UTF_8)).getAsJsonObject());
				}
			} catch (IOException ignored) {
				// Client went away; wait for the next one.
			} catch (InterruptedException stop) {
				return;
			} catch (RuntimeException malformed) {
				EnvMod.LOGGER.error("Dropping bridge client after a malformed request", malformed);
			} finally {
				out = null;
			}
		}
	}

	/** Next request, or null after the timeout. */
	public JsonObject poll(long millis) {
		try {
			return inbox.poll(millis, TimeUnit.MILLISECONDS);
		} catch (InterruptedException e) {
			Thread.currentThread().interrupt();
			return null;
		}
	}

	public synchronized void send(JsonObject header, byte[] payload, int length) {
		DataOutputStream stream = out;
		if (stream == null) {
			return;
		}
		try {
			byte[] json = header.toString().getBytes(StandardCharsets.UTF_8);
			stream.writeInt(json.length);
			stream.write(json);
			stream.writeInt(length);
			if (length > 0) {
				stream.write(payload, 0, length);
			}
			stream.flush();
		} catch (IOException e) {
			EnvMod.LOGGER.warn("Bridge send failed: {}", e.toString());
		}
	}
}
