package livecraft;

import io.netty.channel.Channel;
import io.netty.channel.EventLoop;
import livecraft.mixin.ConnectionAccessor;
import net.minecraft.client.Minecraft;
import net.minecraft.network.Connection;
import net.minecraft.server.MinecraftServer;

import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.TimeUnit;

/**
 * Packets between the client and the integrated server cross Netty event-loop
 * threads. Draining the sender's loop and then the receiver's loop guarantees
 * that everything sent so far has been handed to the receiving game thread,
 * so a step sees the effects of the previous one (no off-by-a-tick races).
 */
final class NetSync {
	private NetSync() {
	}

	static void clientToServer(Minecraft mc, MinecraftServer server) {
		Connection client = clientConnection(mc);
		if (client != null) {
			client.flushChannel();
			drain(client);
		}
		serverConnections(server).forEach(NetSync::drain);
	}

	static void serverToClient(Minecraft mc, MinecraftServer server) {
		serverConnections(server).forEach(NetSync::drain);
		Connection client = clientConnection(mc);
		if (client != null) {
			drain(client);
		}
	}

	/** Server thread, end of tick: push out packets written without a flush. */
	static void flushServer(MinecraftServer server) {
		serverConnections(server).forEach(Connection::flushChannel);
	}

	private static Connection clientConnection(Minecraft mc) {
		return mc.getConnection() == null ? null : mc.getConnection().getConnection();
	}

	private static List<Connection> serverConnections(MinecraftServer server) {
		if (server == null || server.getConnection() == null) {
			return List.of();
		}
		List<Connection> connections = server.getConnection().getConnections();
		synchronized (connections) {
			return new ArrayList<>(connections);
		}
	}

	private static void drain(Connection connection) {
		Channel channel = ((ConnectionAccessor) connection).livecraft$channel();
		if (channel == null || !channel.isOpen()) {
			return;
		}
		EventLoop loop = channel.eventLoop();
		if (!loop.inEventLoop()) {
			loop.submit(() -> {
			}).awaitUninterruptibly(10, TimeUnit.SECONDS);
		}
	}
}
