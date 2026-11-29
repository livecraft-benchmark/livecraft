package livecraft.mixin;

import net.minecraft.client.gui.screens.DatapackLoadFailureScreen;
import org.spongepowered.asm.mixin.Mixin;
import org.spongepowered.asm.mixin.gen.Accessor;

@Mixin(DatapackLoadFailureScreen.class)
public interface DatapackLoadFailureScreenAccessor {
	@Accessor("safeModeCallback")
	Runnable livecraft$safeMode();
}
