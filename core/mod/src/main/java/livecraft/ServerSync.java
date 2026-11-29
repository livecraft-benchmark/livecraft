package livecraft;

import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * Runs the integrated server exactly one tick per client step while active.
 * The server thread parks in waitUntilNextTick (still draining its task queue)
 * until the client grants a permit; the client then waits for that tick.
 */
public final class ServerSync {
	private static volatile boolean active;
	private static volatile boolean waiting;
	private static final AtomicInteger permits = new AtomicInteger();
	private static final Semaphore done = new Semaphore(0);

	private ServerSync() {
	}

	public static boolean active() {
		return active;
	}

	// Server thread.
	public static boolean mayTick() {
		waiting = true;
		return !active || permits.get() > 0;
	}

	public static void beginTick() {
		waiting = false;
		if (active) {
			permits.decrementAndGet();
		}
	}

	public static void flushConnections(net.minecraft.server.MinecraftServer server) {
		NetSync.flushServer(server);
	}

	public static void endTick() {
		if (active) {
			done.release();
		}
	}

	// Client thread.
	public static void activate() throws InterruptedException {
		permits.set(0);
		waiting = false;
		active = true;
		// Let a tick that was already running finish, then forget its signal.
		long deadline = System.nanoTime() + TimeUnit.SECONDS.toNanos(10);
		while (!waiting && System.nanoTime() < deadline) {
			Thread.sleep(1);
		}
		done.drainPermits();
	}

	public static void deactivate() {
		active = false;
		permits.set(0);
		done.drainPermits();
	}

	public static boolean step(long timeoutMillis) throws InterruptedException {
		permits.incrementAndGet();
		return done.tryAcquire(timeoutMillis, TimeUnit.MILLISECONDS);
	}
}
