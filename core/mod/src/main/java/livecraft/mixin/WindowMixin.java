package livecraft.mixin;

import com.mojang.blaze3d.platform.Window;
import livecraft.EglContext;
import org.lwjgl.glfw.GLFW;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

/** -Dlivecraft.gl=egl: a context-less GLFW null window plus our own EGL context. */
@Mixin(Window.class)
public abstract class WindowMixin {
	@Redirect(method = "<init>", at = @At(value = "INVOKE", target = "Lorg/lwjgl/glfw/GLFW;glfwWindowHint(II)V", remap = false))
	private void livecraft$noGlfwContext(int hint, int value) {
		if (EglContext.ENABLED && hint == GLFW.GLFW_CLIENT_API) {
			value = GLFW.GLFW_NO_API;
		}
		GLFW.glfwWindowHint(hint, value);
	}

	@Redirect(method = "<init>", at = @At(value = "INVOKE", target = "Lorg/lwjgl/glfw/GLFW;glfwMakeContextCurrent(J)V", remap = false))
	private void livecraft$makeCurrent(long window) {
		if (EglContext.ENABLED) {
			int[] width = new int[1];
			int[] height = new int[1];
			GLFW.glfwGetFramebufferSize(window, width, height);
			EglContext.makeCurrent(width[0], height[0]);
		} else {
			GLFW.glfwMakeContextCurrent(window);
		}
	}

	@Redirect(method = "updateVsync", at = @At(value = "INVOKE", target = "Lorg/lwjgl/glfw/GLFW;glfwSwapInterval(I)V", remap = false))
	private void livecraft$swapInterval(int interval) {
		if (!EglContext.ENABLED) {
			GLFW.glfwSwapInterval(interval);
		}
	}
}
