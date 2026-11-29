package livecraft.mixin;

import livecraft.Controller;
import net.minecraft.client.gui.GuiGraphics;
import net.minecraft.client.renderer.GameRenderer;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.injection.At;
import org.spongepowered.asm.mixin.injection.Redirect;

@Mixin(GameRenderer.class)
public abstract class GameRendererMixin {
	/** The OS cursor is not in the framebuffer; draw one on top of screens and toasts. */
	@Redirect(method = "render", at = @At(value = "INVOKE", target = "Lnet/minecraft/client/gui/GuiGraphics;flush()V"))
	private void livecraft$drawCursor(GuiGraphics graphics) {
		if (Controller.INSTANCE != null) {
			Controller.INSTANCE.drawCursor(graphics);
		}
		graphics.flush();
	}
}
