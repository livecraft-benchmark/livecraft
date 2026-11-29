package livecraft;

import org.lwjgl.PointerBuffer;
import org.lwjgl.egl.EGL10;
import org.lwjgl.egl.EGL12;
import org.lwjgl.egl.EGL14;
import org.lwjgl.egl.EGL15;
import org.lwjgl.egl.EXTDeviceEnumeration;
import org.lwjgl.egl.EXTPlatformBase;
import org.lwjgl.egl.EXTPlatformDevice;
import org.lwjgl.system.MemoryStack;

import java.nio.IntBuffer;

/**
 * An OpenGL 3.2 core context on a GPU without any display server: EGL device
 * platform + a pbuffer the size of the window. Minecraft renders into its own
 * framebuffer object, so the pbuffer only receives the final blit.
 */
public final class EglContext {
	public static final boolean ENABLED = "egl".equals(System.getProperty("livecraft.gl"));
	private static long display;
	private static long surface;
	private static long context;

	private EglContext() {
	}

	public static void makeCurrent(int width, int height) {
		if (context == 0) {
			create(width, height);
		}
		check(EGL10.eglMakeCurrent(display, surface, surface, context), "eglMakeCurrent");
		// GL entry points come from glvnd's libGL, which dispatches to the current EGL context.
	}

	private static void create(int width, int height) {
		int index = Integer.getInteger("livecraft.gpu", 0);
		try (MemoryStack stack = MemoryStack.stackPush()) {
			IntBuffer count = stack.mallocInt(1);
			check(EXTDeviceEnumeration.eglQueryDevicesEXT(null, count), "eglQueryDevicesEXT");
			PointerBuffer devices = stack.mallocPointer(count.get(0));
			check(EXTDeviceEnumeration.eglQueryDevicesEXT(devices, count), "eglQueryDevicesEXT");
			if (index < 0 || index >= count.get(0)) {
				throw new IllegalStateException("livecraft.gpu=" + index + " but EGL reports " + count.get(0) + " devices");
			}
			display = EXTPlatformBase.eglGetPlatformDisplayEXT(EXTPlatformDevice.EGL_PLATFORM_DEVICE_EXT, devices.get(index), (IntBuffer) null);
			IntBuffer major = stack.mallocInt(1);
			IntBuffer minor = stack.mallocInt(1);
			check(display != EGL10.EGL_NO_DISPLAY && EGL10.eglInitialize(display, major, minor), "eglInitialize");
			check(EGL14.eglBindAPI(EGL14.EGL_OPENGL_API), "eglBindAPI");
			IntBuffer attributes = stack.ints(
					EGL10.EGL_SURFACE_TYPE, EGL10.EGL_PBUFFER_BIT,
					EGL12.EGL_RENDERABLE_TYPE, EGL14.EGL_OPENGL_BIT,
					EGL10.EGL_RED_SIZE, 8, EGL10.EGL_GREEN_SIZE, 8, EGL10.EGL_BLUE_SIZE, 8, EGL10.EGL_ALPHA_SIZE, 8,
					EGL10.EGL_DEPTH_SIZE, 24,
					EGL10.EGL_NONE);
			PointerBuffer config = stack.mallocPointer(1);
			IntBuffer found = stack.mallocInt(1);
			check(EGL10.eglChooseConfig(display, attributes, config, found) && found.get(0) > 0, "eglChooseConfig");
			surface = EGL10.eglCreatePbufferSurface(display, config.get(0),
					stack.ints(EGL10.EGL_WIDTH, width, EGL10.EGL_HEIGHT, height, EGL10.EGL_NONE));
			check(surface != EGL10.EGL_NO_SURFACE, "eglCreatePbufferSurface");
			context = EGL10.eglCreateContext(display, config.get(0), EGL10.EGL_NO_CONTEXT, stack.ints(
					EGL15.EGL_CONTEXT_MAJOR_VERSION, 3, EGL15.EGL_CONTEXT_MINOR_VERSION, 2,
					EGL15.EGL_CONTEXT_OPENGL_PROFILE_MASK, EGL15.EGL_CONTEXT_OPENGL_CORE_PROFILE_BIT,
					EGL15.EGL_CONTEXT_OPENGL_FORWARD_COMPATIBLE, EGL10.EGL_TRUE,
					EGL10.EGL_NONE));
			check(context != EGL10.EGL_NO_CONTEXT, "eglCreateContext");
			EnvMod.LOGGER.info("EGL {}.{} context on GPU {} ({}x{} pbuffer)", major.get(0), minor.get(0), index, width, height);
		}
	}

	private static void check(boolean ok, String call) {
		if (!ok) {
			throw new IllegalStateException(call + " failed: EGL error 0x" + Integer.toHexString(EGL10.eglGetError()));
		}
	}
}
