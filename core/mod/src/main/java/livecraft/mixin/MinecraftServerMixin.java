package livecraft.mixin;

import livecraft.ServerSync;
import net.minecraft.Util;
import net.minecraft.server.MinecraftServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.Shadow;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;

import java.util.function.BooleanSupplier;

/** Replaces the 20 TPS wall-clock pacing with client-granted ticks (see ServerSync). */
@Mixin(MinecraftServer.class)
public abstract class MinecraftServerMixin {
	@Shadow
	private long nextTickTimeNanos;

	@Inject(method = "waitUntilNextTick", at = @At("HEAD"), cancellable = true)
	private void livecraft$waitForStep(CallbackInfo ci) {
		if (ServerSync.active()) {
			MinecraftServer self = (MinecraftServer) (Object) this;
			self.managedBlock(ServerSync::mayTick);
			// Client packets from the step arrive as tasks; apply them before ticking.
			((BlockableEventLoopInvoker) self).livecraft$runAllTasks();
			ServerSync.beginTick();
			nextTickTimeNanos = Util.getNanos();
			ci.cancel();
		}
	}

	@Inject(method = "tickServer", at = @At("TAIL"))
	private void livecraft$tickDone(BooleanSupplier haveTime, CallbackInfo ci) {
		if (ServerSync.active()) {
			ServerSync.flushConnections((MinecraftServer) (Object) this);
		}
		ServerSync.endTick();
	}
}
