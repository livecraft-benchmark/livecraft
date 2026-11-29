package livecraft.mixin;

import livecraft.Controller;
import net.minecraft.client.DeltaTracker;
import net.minecraft.client.Minecraft;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Inject;
import org.spongepowered.asm.mixin.injection.Redirect;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfo;
import org.spongepowered.asm.mixin.injection.callback.CallbackInfoReturnable;

/** Frame loop hooks: wait for a step, run exactly one tick, capture the frame. */
@Mixin(Minecraft.class)
public abstract class MinecraftMixin {
	@Inject(method = "runTick", at = @At("HEAD"))
	private void livecraft$beforeFrame(boolean tick, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			Controller.INSTANCE.beforeFrame((Minecraft) (Object) this);
		}
	}

	@Redirect(method = "runTick", at = @At(value = "INVOKE",
			target = "Lnet/minecraft/client/DeltaTracker$Timer;advanceTime(JZ)I"))
	private int livecraft$ticks(DeltaTracker.Timer timer, long millis, boolean tick) {
		int ticks = timer.advanceTime(millis, tick);
		return Controller.INSTANCE != null && Controller.INSTANCE.lockstep() ? Controller.INSTANCE.ticksThisFrame() : ticks;
	}

	@Inject(method = "runTick", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/Minecraft;tick()V", shift = At.Shift.AFTER))
	private void livecraft$afterTick(boolean tick, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			Controller.INSTANCE.afterClientTick((Minecraft) (Object) this);
		}
	}

	@Inject(method = "runTick", at = @At(value = "INVOKE",
			target = "Lcom/mojang/blaze3d/pipeline/RenderTarget;blitToScreen(II)V"))
	private void livecraft$beforeBlit(boolean tick, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			Controller.INSTANCE.beforeBlit((Minecraft) (Object) this);
		}
	}

	/** No pause menu: ESC only closes screens, and the game never pauses. */
	@Inject(method = "pauseGame", at = @At("HEAD"), cancellable = true)
	private void livecraft$noPause(boolean debug, CallbackInfo ci) {
		if (Controller.INSTANCE != null) {
			ci.cancel();
		}
	}

	@Inject(method = "isPaused", at = @At("HEAD"), cancellable = true)
	private void livecraft$neverPaused(CallbackInfoReturnable<Boolean> cir) {
		if (Controller.INSTANCE != null) {
			cir.setReturnValue(false);
		}
	}

	/** Xvfb has no window manager focus; keep mouse grabbing and input enabled. */
	@Inject(method = "isWindowActive", at = @At("HEAD"), cancellable = true)
	private void livecraft$alwaysActive(CallbackInfoReturnable<Boolean> cir) {
		if (Controller.INSTANCE != null) {
			cir.setReturnValue(true);
		}
	}
}
