package livecraft;

import net.fabricmc.api.ClientModInitializer;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;

import java.io.IOException;

/** Activates the environment only when the host passes -Dlivecraft.port. */
public final class EnvMod implements ClientModInitializer {
	public static final Logger LOGGER = LoggerFactory.getLogger("livecraft");

	@Override
	public void onInitializeClient() {
		String port = System.getProperty("livecraft.port");
		if (port == null) {
			LOGGER.info("livecraft.port not set; running as a normal client");
			return;
		}
		try {
			Controller.INSTANCE = new Controller(new Bridge(Integer.parseInt(port)));
			LOGGER.info("Environment bridge listening on 127.0.0.1:{}", port);
		} catch (IOException e) {
			throw new IllegalStateException("Cannot open environment bridge on port " + port, e);
		}
	}
}
