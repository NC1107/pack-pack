package dev.nc1107.packpack;

import com.mojang.logging.LogUtils;
import java.io.IOException;
import java.io.InputStream;
import java.lang.reflect.Field;
import java.nio.ByteBuffer;
import java.nio.IntBuffer;
import java.util.concurrent.ScheduledExecutorService;
import java.util.concurrent.ScheduledFuture;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import net.neoforged.fml.earlydisplay.DisplayWindow;
import net.neoforged.fml.loading.ImmediateWindowHandler;
import org.lwjgl.glfw.GLFW;
import org.lwjgl.opengl.GL32C;
import org.lwjgl.stb.STBImage;
import org.lwjgl.system.MemoryStack;
import org.lwjgl.system.MemoryUtil;
import org.slf4j.Logger;

/**
 * A swimming fish (tools/loading_fish.py) in place of the running fox on NeoForge's loading screen.
 *
 * <p>The early window loads its fox from its own jar before any mod is found, so no pack file can replace it. What a mod
 * can do, from its construction on, is upload another picture into the fox's texture: the fox's element keeps drawing
 * that texture frame by frame, in its place and at its pace, until the game takes the window over and after, in the
 * startup overlay that reuses the same elements. The upload runs on the early window's own render thread, holding the
 * lock its frames hold, because the GL context belongs to that thread.
 *
 * <p>The fox is the texture on unit {@link #FOX_UNIT} that is {@link #FOX_SIZE} big (fmlearlywindow 4.0's
 * {@code RenderElement.fox}); anything else there means the early window has changed, and the fox is left alone.
 */
final class EarlyWindowFish {

    static final String SHEET = "/assets/packpack_tweaks/textures/gui/loading_fish.png";
    /** The fox is texture number 2 of the early window's elements, which binds it to unit 5 + 2. */
    static final int FOX_UNIT = GL32C.GL_TEXTURE0 + 7;
    static final int[] FOX_SIZE = {256, 3584};

    private static final Logger LOGGER = LogUtils.getLogger();
    private static final long LOCK_WAIT_S = 2;

    private EarlyWindowFish() {
    }

    static void swimIn() {
        try {
            if (!(field(ImmediateWindowHandler.class, null, "provider") instanceof DisplayWindow window)) {
                return;
            }
            byte[] sheet = sheet();
            ScheduledExecutorService renderThread = (ScheduledExecutorService) field(DisplayWindow.class, window, "renderScheduler");
            renderThread.execute(() -> upload(window, sheet));
        } catch (ReflectiveOperationException | IOException | RuntimeException e) {
            LOGGER.warn("The loading screen keeps its fox: {}", e.toString());
        }
    }

    private static void upload(DisplayWindow window, byte[] sheet) {
        try {
            Semaphore frames = (Semaphore) field(DisplayWindow.class, window, "renderLock");
            if (!frames.tryAcquire(LOCK_WAIT_S, TimeUnit.SECONDS)) {
                LOGGER.warn("The loading screen keeps its fox: its frames never paused");
                return;
            }
            try {
                if (field(DisplayWindow.class, window, "windowTick") instanceof ScheduledFuture<?> tick && !tick.isDone()) {
                    GLFW.glfwMakeContextCurrent((long) field(DisplayWindow.class, window, "window"));
                    try {
                        replaceFox(sheet);
                    } finally {
                        GLFW.glfwMakeContextCurrent(0L);
                    }
                }
            } finally {
                frames.release();
            }
        } catch (ReflectiveOperationException | RuntimeException | InterruptedException e) {
            LOGGER.warn("The loading screen keeps its fox: {}", e.toString());
        }
    }

    private static void replaceFox(byte[] sheet) {
        GL32C.glActiveTexture(FOX_UNIT);
        try {
            int width = GL32C.glGetTexLevelParameteri(GL32C.GL_TEXTURE_2D, 0, GL32C.GL_TEXTURE_WIDTH);
            int height = GL32C.glGetTexLevelParameteri(GL32C.GL_TEXTURE_2D, 0, GL32C.GL_TEXTURE_HEIGHT);
            if (width != FOX_SIZE[0] || height != FOX_SIZE[1]) {
                LOGGER.warn("The loading screen keeps its fox: unit 7 holds a {}x{} texture, not the fox", width, height);
                return;
            }
            ByteBuffer file = MemoryUtil.memAlloc(sheet.length).put(sheet).flip();
            try (MemoryStack stack = MemoryStack.stackPush()) {
                IntBuffer w = stack.mallocInt(1);
                IntBuffer h = stack.mallocInt(1);
                IntBuffer channels = stack.mallocInt(1);
                ByteBuffer pixels = STBImage.stbi_load_from_memory(file, w, h, channels, 4);
                if (pixels == null) {
                    LOGGER.warn("The loading screen keeps its fox: {}", STBImage.stbi_failure_reason());
                    return;
                }
                try {
                    GL32C.glTexImage2D(GL32C.GL_TEXTURE_2D, 0, GL32C.GL_RGBA, w.get(0), h.get(0), 0, GL32C.GL_RGBA,
                        GL32C.GL_UNSIGNED_BYTE, pixels);
                    // The sheet is pixel art drawn small; the fox's linear filter would blur it when scaled up.
                    GL32C.glTexParameteri(GL32C.GL_TEXTURE_2D, GL32C.GL_TEXTURE_MIN_FILTER, GL32C.GL_NEAREST);
                    GL32C.glTexParameteri(GL32C.GL_TEXTURE_2D, GL32C.GL_TEXTURE_MAG_FILTER, GL32C.GL_NEAREST);
                } finally {
                    STBImage.stbi_image_free(pixels);
                }
            } finally {
                MemoryUtil.memFree(file);
            }
            LOGGER.info("The loading screen's fox is a fish now");
        } finally {
            GL32C.glActiveTexture(GL32C.GL_TEXTURE0);
        }
    }

    private static byte[] sheet() throws IOException {
        try (InputStream in = EarlyWindowFish.class.getResourceAsStream(SHEET)) {
            if (in == null) {
                throw new IOException(SHEET + " is not in the jar");
            }
            return in.readAllBytes();
        }
    }

    private static Object field(Class<?> owner, Object instance, String name) throws ReflectiveOperationException {
        Field field = owner.getDeclaredField(name);
        field.setAccessible(true);
        return field.get(instance);
    }
}
