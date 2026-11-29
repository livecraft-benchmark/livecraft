package livecraft.mixin;

import com.mojang.blaze3d.platform.GLX;
import org.lwjgl.glfw.GLFW;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

import java.util.function.LongSupplier;

/** -Dlivecraft.gl=egl: GLFW's null platform (no X server) with an EGL context, e.g. on a headless GPU. */
@Mixin(GLX.class)
public abstract class HeadlessGlMixin {
	@Inject(method = "_initGlfw", at = @At(value = "INVOKE", target = "Lorg/lwjgl/glfw/GLFW;glfwInit()Z", remap = false))
	private static void livecraft$nullPlatform(CallbackInfoReturnable<LongSupplier> cir) {
		if ("egl".equals(System.getProperty("livecraft.gl"))) {
			GLFW.glfwInitHint(GLFW.GLFW_PLATFORM, GLFW.GLFW_PLATFORM_NULL);
		}
	}
}
