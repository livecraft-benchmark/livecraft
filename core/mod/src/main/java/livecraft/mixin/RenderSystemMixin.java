package livecraft.mixin;

import com.mojang.blaze3d.systems.RenderSystem;
import livecraft.EglContext;
import org.lwjgl.glfw.GLFW;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Mixin(RenderSystem.class)
public abstract class RenderSystemMixin {
	/** Nothing is presented with EGL: frames are read back from the framebuffer. */
	@Redirect(method = "flipFrame", at = @At(value = "INVOKE", target = "Lorg/lwjgl/glfw/GLFW;glfwSwapBuffers(J)V", remap = false))
	private static void livecraft$swap(long window) {
		if (!EglContext.ENABLED) {
			GLFW.glfwSwapBuffers(window);
		}
	}
}
