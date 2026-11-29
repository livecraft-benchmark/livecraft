package livecraft.mixin;

import net.minecraft.client.MouseHandler;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Invoker;

/** The GLFW callbacks are disconnected; the controller drives these instead. */
@Mixin(MouseHandler.class)
public interface MouseHandlerInvoker {
	@Invoker("onMove")
	void livecraft$onMove(long window, double x, double y);

	@Invoker("onPress")
	void livecraft$onPress(long window, int button, int action, int mods);

	@Invoker("onScroll")
	void livecraft$onScroll(long window, double dx, double dy);
}
