"""Locations of the isolated runtime (JDK, Gradle cache, game instances)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = Path(os.environ.get("LIVECRAFT_RUNTIME", ROOT.parent / ".runtimes" / "livecraft"))
JAVA = Path(os.environ.get("LIVECRAFT_JAVA", RUNTIME / "jdk21" / "bin" / "java"))
MOD_DIR = ROOT / "mod"
LAUNCH_SPEC = MOD_DIR / "build" / "launch.json"
# Dedicated server with the mod's evaluation host (code interface), written by tools/build_mod.sh.
SERVER_LAUNCH_SPEC = MOD_DIR / "build" / "launch-server.json"
INSTANCES = RUNTIME / "instances"
TMP = RUNTIME / "tmp"
# Command-level world (code_env): vanilla dedicated server + Mindcraft (Mineflayer) checkout.
SERVER_JAR = RUNTIME / "server" / "minecraft-server-1.21.1.jar"
MINDCRAFT_DIR = RUNTIME / "mindcraft"
