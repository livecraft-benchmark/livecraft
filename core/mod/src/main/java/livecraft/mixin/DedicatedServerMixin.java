package livecraft.mixin;

import livecraft.ServerHost;
import net.minecraft.server.MinecraftServer;
import net.minecraft.server.dedicated.DedicatedServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Starts the evaluation host (ServerHost) once a dedicated server has initialised its worlds. */
@Mixin(DedicatedServer.class)
public abstract class DedicatedServerMixin {
	@Inject(method = "initServer", at = @At("RETURN"))
	private void livecraft$startHost(CallbackInfoReturnable<Boolean> cir) {
		if (cir.getReturnValueZ()) {
			ServerHost.start((MinecraftServer) (Object) this);
		}
	}
}
