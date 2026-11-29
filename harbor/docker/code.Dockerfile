# Game service for the Basic and Macro settings (code interface): the game image plus the vanilla 1.21.1 dedicated
# server, Bun and the vendored mine-ai MCP (Macro tools) with the Basic tools on top (code_limited/).
ARG GAME_IMAGE=livecraft-game:v2
FROM ${GAME_IMAGE}
ARG R=/opt/livecraft/.runtimes/livecraft
# The dedicated server jar Loom downloaded from Mojang while building the game image (official 1.21.1 server).
RUN mkdir -p $R/server && cp $R/gradle-home/caches/fabric-loom/1.21.1/minecraft-server.jar $R/server/minecraft-server-1.21.1.jar \
    && echo "59353fb40c36d304f2035d51e7d6e6baa98dc05c  $R/server/minecraft-server-1.21.1.jar" | sha1sum -c -
RUN curl -fsSL -o /tmp/bun.zip https://github.com/oven-sh/bun/releases/download/bun-v1.4.4/bun-linux-x64.zip \
    && mkdir -p $R/bun && unzip -q /tmp/bun.zip -d $R/bun && rm /tmp/bun.zip && $R/bun/bun-linux-x64/bun --version
COPY core/vendor/mine-ai-mcp /opt/livecraft/core/vendor/mine-ai-mcp
RUN cd /opt/livecraft/core/vendor/mine-ai-mcp && $R/bun/bun-linux-x64/bun install --production --frozen-lockfile
COPY core/livecraft /opt/livecraft/core/livecraft
# Dedicated-server pause support must match the MCP timing controller.
COPY core/mod/src /opt/livecraft/core/mod/src
RUN cd /opt/livecraft/core && bash tools/build_mod.sh
# The Basic tools (LIVECRAFT_CODE_TOOLS=limited) run on mine-ai's installed dependencies.
COPY core/code_limited/observations.ts core/code_limited/server.ts core/code_limited/visibility.ts core/code_limited/visible-blocks.ts \
     /opt/livecraft/core/code_limited/
RUN ln -s ../vendor/mine-ai-mcp/node_modules /opt/livecraft/core/code_limited/node_modules
COPY harbor/adapters/code/start_code_game.py harbor/adapters/code/healthcheck_code.py /opt/task/
WORKDIR /opt/livecraft/core
# The agent container reaches the MCP endpoint as http://minecraft:8790; the offline scorer reads the task's spec.
ENV MINE_AI_ALLOWED_HOSTS=minecraft LIVECRAFT_MAINLINE_SPEC=/opt/scene/mainline-spec.json
CMD ["python", "/opt/task/start_code_game.py"]
