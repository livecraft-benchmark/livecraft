package livecraft;

import com.google.gson.JsonArray;
import com.google.gson.JsonElement;
import com.google.gson.JsonObject;
import livecraft.mixin.MouseHandlerInvoker;
import net.minecraft.client.Minecraft;
import org.lwjgl.glfw.GLFW;

import java.util.HashSet;
import java.util.Set;

/**
 * Virtual keyboard and mouse. A step lists the keys and mouse buttons held
 * during that tick; edges become the same handler calls GLFW callbacks make.
 */
public final class VirtualInput {
	private final Set<Integer> keys = new HashSet<>();
	private final Set<Integer> buttons = new HashSet<>();

	public boolean isKeyDown(int key) {
		return keys.contains(key);
	}

	public void reset() {
		keys.clear();
		buttons.clear();
	}

	/**
	 * The previous step ends before this one starts: releases (keys, then
	 * buttons, at the old cursor position, so a move is not a drag), then the
	 * cursor/camera move, then presses (keys first, so shift is down for a
	 * shift-click; then buttons, at the new position), then the wheel.
	 * Buttons held across steps do drag.
	 */
	void apply(Minecraft mc, MouseHandlerInvoker mouse, JsonObject step) {
		long window = mc.getWindow().getWindow();
		Set<Integer> wantKeys = ints(step.get("keys"));
		Set<Integer> wantButtons = ints(step.get("buttons"));
		for (Integer key : new HashSet<>(keys)) {
			if (!wantKeys.contains(key)) {
				keys.remove(key);
				mc.keyboardHandler.keyPress(window, key, 0, GLFW.GLFW_RELEASE, mods());
			}
		}
		for (Integer button : new HashSet<>(buttons)) {
			if (!wantButtons.contains(button)) {
				buttons.remove(button);
				mouse.livecraft$onPress(window, button, GLFW.GLFW_RELEASE, mods());
			}
		}

		double x = mc.mouseHandler.xpos();
		double y = mc.mouseHandler.ypos();
		if (mc.screen != null && step.has("cursor") && !step.get("cursor").isJsonNull()) {
			JsonArray cursor = step.getAsJsonArray("cursor");
			x = cursor.get(0).getAsDouble();
			y = cursor.get(1).getAsDouble();
		}
		x += number(step, "dx");
		y += number(step, "dy");
		if (mc.screen != null) {
			x = Math.max(0, Math.min(mc.getWindow().getWidth() - 1, x));
			y = Math.max(0, Math.min(mc.getWindow().getHeight() - 1, y));
		}
		if (x != mc.mouseHandler.xpos() || y != mc.mouseHandler.ypos()) {
			// A zero move first: after grabbing, MouseHandler swallows the first move as a reset.
			mouse.livecraft$onMove(window, mc.mouseHandler.xpos(), mc.mouseHandler.ypos());
			mouse.livecraft$onMove(window, x, y);
		}
		// Turn the camera (or hover/drag on a screen) before the tick, not at render time.
		mc.mouseHandler.handleAccumulatedMovement();

		for (Integer key : wantKeys) {
			if (keys.add(key)) {
				mc.keyboardHandler.keyPress(window, key, 0, GLFW.GLFW_PRESS, mods());
			}
		}
		for (Integer button : wantButtons) {
			if (buttons.add(button)) {
				mouse.livecraft$onPress(window, button, GLFW.GLFW_PRESS, mods());
			}
		}

		double scroll = number(step, "scroll");
		if (scroll != 0) {
			mouse.livecraft$onScroll(window, 0, scroll);
		}
	}

	private int mods() {
		int mods = 0;
		if (keys.contains(GLFW.GLFW_KEY_LEFT_SHIFT) || keys.contains(GLFW.GLFW_KEY_RIGHT_SHIFT)) {
			mods |= GLFW.GLFW_MOD_SHIFT;
		}
		if (keys.contains(GLFW.GLFW_KEY_LEFT_CONTROL) || keys.contains(GLFW.GLFW_KEY_RIGHT_CONTROL)) {
			mods |= GLFW.GLFW_MOD_CONTROL;
		}
		if (keys.contains(GLFW.GLFW_KEY_LEFT_ALT) || keys.contains(GLFW.GLFW_KEY_RIGHT_ALT)) {
			mods |= GLFW.GLFW_MOD_ALT;
		}
		return mods;
	}

	private static Set<Integer> ints(JsonElement element) {
		Set<Integer> result = new HashSet<>();
		if (element != null && element.isJsonArray()) {
			for (JsonElement value : element.getAsJsonArray()) {
				result.add(value.getAsInt());
			}
		}
		return result;
	}

	private static double number(JsonObject object, String key) {
		JsonElement value = object.get(key);
		return value == null || value.isJsonNull() ? 0 : value.getAsDouble();
	}
}
