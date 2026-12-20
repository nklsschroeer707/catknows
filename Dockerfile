# catknows: Skool MCP server (not affiliated with Skool), started over stdio.
# Slim image for MCP directories (Glama builds this and talks to it on stdin/stdout).
# The MCP handshake and the tool list need no Skool login and no browser.
FROM python:3.12-slim

# Pinned for reproducible builds. Bump this on every new catknows release.
ARG CATKNOWS_VERSION=0.2.2
# Set to 1 to also bake Chromium into the image (image grows from about 0.5 GB to 2.1 GB).
# A container has no screen, so the login window cannot open there anyway:
# pass your Skool Cookie header with -e CATKNOWS_COOKIE=... in both variants.
ARG WITH_BROWSER=0

ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright

RUN pip install "skool-mcp-server==${CATKNOWS_VERSION}" \
 && if [ "$WITH_BROWSER" = "1" ]; then \
      apt-get update \
      && apt-get install -y --no-install-recommends libatomic1 \
      && playwright install --with-deps chromium \
      && rm -rf /var/lib/apt/lists/* \
      && chmod -R a+rX /ms-playwright; \
    fi

# Writing (posts, comments, DMs) stays off unless you opt in:
#   docker run -i -e CATKNOWS_ALLOW_WRITE=1 ...
RUN useradd --create-home catknows
USER catknows

# stdio transport is the default, no flags needed.
ENTRYPOINT ["skool-mcp-server"]
