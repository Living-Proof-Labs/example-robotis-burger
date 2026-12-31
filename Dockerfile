# SPDX-License-Identifier: Apache-2.0
# Repository-owned multi-arch (linux/amd64 and linux/arm64) tooling and demo
# image for the simulation-only ROBOTIS TurtleBot3 Burger example.
# Reuses the pinned Living Proof development image so contributor checks, the
# development container, and the one-command MuJoCo demo share one index digest.
ARG BASE_IMAGE=ghcr.io/living-proof-labs/livingproof:17.9.33-development@sha256:b2581e561be3c51bacd0b2dff68f76c4af85f0df728033af0923113b4b24314c
FROM ${BASE_IMAGE} AS base

FROM base AS wheel-builder
USER root
ARG VERSION="0.1.0"
ENV UV_CACHE_DIR=/tmp/burger-build-uv-cache
WORKDIR /build
COPY LICENSE pyproject.toml ./
COPY src ./src
COPY tools/fetch_robotis_assets.py ./tools/fetch_robotis_assets.py
# Fetch the pinned ROBOTIS assets, verify SHA256SUMS, and build the wheel.
RUN set -eu; \
    python3 tools/fetch_robotis_assets.py; \
    (cd src/livingproof_robotis_burger/model && sha256sum -c SHA256SUMS); \
    uv build --wheel --no-python-downloads --out-dir /out; \
    wheel="/out/livingproof_robotis_burger-${VERSION}-py3-none-any.whl"; \
    test -f "$wheel"; \
    (cd /out && sha256sum "livingproof_robotis_burger-${VERSION}-py3-none-any.whl" > SHA256SUMS)

FROM base AS final
ARG VERSION="0.1.0"
ARG BASE_NAME="ghcr.io/living-proof-labs/livingproof:17.9.33-development"
ARG BASE_DIGEST="sha256:b2581e561be3c51bacd0b2dff68f76c4af85f0df728033af0923113b4b24314c"
ARG REVISION=""
LABEL org.opencontainers.image.source="https://github.com/Living-Proof-Labs/example-robotis-burger"
LABEL org.opencontainers.image.title="example-robotis-burger"
LABEL org.opencontainers.image.description="ROBOTIS TurtleBot3 Burger MuJoCo verification example and contributor tooling image (linux/amd64 and linux/arm64)."
LABEL org.opencontainers.image.version="${VERSION}"
LABEL org.opencontainers.image.base.name="${BASE_NAME}"
LABEL org.opencontainers.image.base.digest="${BASE_DIGEST}"
LABEL org.opencontainers.image.revision="${REVISION}"
LABEL org.opencontainers.image.licenses="Apache-2.0"

# Install only the checksum-verified Burger wheel into the inherited Living Proof
# environment without changing any base dependency versions, then verify
# dependency compatibility. Preserve LIVINGPROOF_IMAGE_VERSION from the base
# image so run.json provenance reports it.
USER root
RUN --mount=from=wheel-builder,source=/out,target=/tmp/burger-dist \
    set -eu; \
    umask 022; \
    wheel="/tmp/burger-dist/livingproof_robotis_burger-${VERSION}-py3-none-any.whl"; \
    test -f "$wheel"; \
    (cd /tmp/burger-dist && sha256sum -c SHA256SUMS); \
    uv pip install --offline --no-cache --no-deps --python /opt/livingproof/bin/python "$wheel"; \
    uv pip check --python /opt/livingproof/bin/python

COPY --chmod=644 .github/livingproof/verify.json /opt/livingproof-burger/verify.json
COPY --chmod=644 LICENSE /opt/livingproof-burger/LICENSE
COPY --chmod=644 src/livingproof_robotis_burger/model/LICENSE /opt/livingproof-burger/ROBOTIS-model-LICENSE
COPY --chmod=644 src/livingproof_robotis_burger/model/SHA256SUMS /opt/livingproof-burger/ROBOTIS-model-SHA256SUMS

ENV LIVINGPROOF_BURGER_IMAGE_VERSION="${VERSION}" \
    LIVINGPROOF_BURGER_VERIFY_CONFIG="/opt/livingproof-burger/verify.json"

USER vscode
