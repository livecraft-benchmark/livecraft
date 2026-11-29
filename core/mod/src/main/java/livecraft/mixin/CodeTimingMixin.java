package livecraft.mixin;

import livecraft.ServerHost;
import net.minecraft.server.MinecraftServer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import java.util.function.BooleanSupplier;

/** Dedicated-server pause: keep the event loop and host requests alive, skip simulation ticks. */
@Mixin(MinecraftServer.class)
public abstract class CodeTimingMixin {
    @Inject(method = "tickServer", at = @At("HEAD"), cancellable = true)
    private void livecraft$pauseCode(BooleanSupplier haveTime, CallbackInfo ci) {
        if (ServerHost.codePaused) {
            MinecraftServer server = (MinecraftServer) (Object) this;
            for (var player : java.util.List.copyOf(server.getPlayerList().getPlayers())) {
                ((CodeKeepAliveInvoker) player.connection).livecraft$keepConnectionAlive();
            }
            ci.cancel();
        }
    }
}
