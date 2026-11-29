package livecraft.mixin;

import net.minecraft.server.network.ServerCommonPacketListenerImpl;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Invoker;

/** Keep bot and recorder sockets alive without ticking players or the world. */
@Mixin(ServerCommonPacketListenerImpl.class)
public interface CodeKeepAliveInvoker {
    @Invoker("keepConnectionAlive")
    void livecraft$keepConnectionAlive();
}
