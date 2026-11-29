# Game service for the Screen settings (visual interface): Fabric 1.21.1 client + the LiveCraft mod + Gym server.
# Built locally by scripts/build_images.sh. Minecraft itself is downloaded from Mojang by Fabric Loom during this
# build (never redistributed); building requires accepting the Minecraft EULA: --build-arg MINECRAFT_EULA=true.
# Base images, JDKs, Python packages and paths are those of the image used in the paper.
FROM eclipse-temurin:21.0.12.1_1-jdk-jammy AS java21
FROM eclipse-temurin:25.0.4.1_1-jdk-jammy AS java25
FROM python:3.10.22-slim-bookworm
ARG MINECRAFT_EULA=false
RUN if [ "$MINECRAFT_EULA" != "true" ]; then \
      echo "Building this image downloads Minecraft: Java Edition from Mojang. Read the Minecraft EULA" \
           "(https://aka.ms/MinecraftEULA) and pass --build-arg MINECRAFT_EULA=true to accept it." >&2; exit 1; fi
RUN apt-get update && apt-get install -y --no-install-recommends \
    bash ca-certificates curl unzip xvfb libgl1 libgl1-mesa-dri libegl1 \
    libx11-6 libxext6 libxrender1 libxi6 libxrandr2 libxcursor1 libxinerama1 \
    libxxf86vm1 libasound2 libfreetype6 libfontconfig1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY --from=java21 /opt/java/openjdk /opt/livecraft/.runtimes/livecraft/jdk21
COPY --from=java25 /opt/java/openjdk /opt/livecraft/.runtimes/livecraft/jdk25
COPY harbor/docker/requirements-runtime.txt /opt/task/requirements-runtime.txt
RUN python -m pip install --no-cache-dir -r /opt/task/requirements-runtime.txt
# GPU rendering (gl=egl): Docker's GPU request mounts the NVIDIA EGL driver but not its glvnd vendor file.
RUN mkdir -p /usr/share/glvnd/egl_vendor.d && printf '%s\n' \
    '{"file_format_version": "1.0.0", "ICD": {"library_path": "libEGL_nvidia.so.0"}}' \
    > /usr/share/glvnd/egl_vendor.d/10_nvidia.json
ENV PYTHONPATH=/opt/livecraft/core \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    TMPDIR=/tmp \
    LIVECRAFT_RUNTIME=/opt/livecraft/.runtimes/livecraft \
    LIVECRAFT_JAVA=/opt/livecraft/.runtimes/livecraft/jdk21/bin/java \
    LIVECRAFT_PRIVATE_TMP=0
COPY core/LICENSE core/env.sh core/pyproject.toml /opt/livecraft/core/
COPY core/livecraft /opt/livecraft/core/livecraft
COPY core/mod /opt/livecraft/core/mod
COPY core/tools/build_mod.sh /opt/livecraft/core/tools/build_mod.sh
WORKDIR /opt/livecraft/core
# Compiles the mod; Loom downloads the Minecraft 1.21.1 client, server and assets into the Gradle cache.
RUN bash tools/build_mod.sh
COPY harbor/adapters/visual/start_game.py harbor/adapters/visual/healthcheck.py /opt/task/
CMD ["python", "/opt/task/start_game.py"]
