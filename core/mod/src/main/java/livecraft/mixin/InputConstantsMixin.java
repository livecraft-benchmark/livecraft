package livecraft.mixin;

import com.mojang.blaze3d.platform.InputConstants;
import livecraft.Controller;
import org.lwjgl.glfw.GLFWCharModsCallbackI;
import org.lwjgl.glfw.GLFWCursorPosCallbackI;
import org.lwjgl.glfw.GLFWDropCallbackI;
import org.lwjgl.glfw.GLFWKeyCallbackI;
import org.lwjgl.glfw.GLFWMouseButtonCallbackI;
import org.lwjgl.glfw.GLFWScrollCallbackI;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Only the controller's virtual keyboard/mouse reach the game. */
@Mixin(InputConstants.class)
public abstract class InputConstantsMixin {
	@Inject(method = "isKeyDown", at = @At("HEAD"), cancellable = true)
	private static void livecraft$virtualKey(long window, int key, CallbackInfoReturnable<Boolean> cir) {
		if (Controller.INSTANCE != null) {
			cir.setReturnValue(Controller.INSTANCE.input.isKeyDown(key));
		}
	}

	@Inject(method = "setupKeyboardCallbacks", at = @At("HEAD"), cancellable = true)
	private static void livecraft$noKeyboard(long window, GLFWKeyCallbackI keys, GLFWCharModsCallbackI chars, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			ci.cancel();
		}
	}

	@Inject(method = "setupMouseCallbacks", at = @At("HEAD"), cancellable = true)
	private static void livecraft$noMouse(long window, GLFWCursorPosCallbackI move, GLFWMouseButtonCallbackI press,
			GLFWScrollCallbackI scroll, GLFWDropCallbackI drop, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			ci.cancel();
		}
	}
}
