#!/usr/bin/env bash
# Copyright 2026 Cloud-Dog, Viewdeck Engineering Limited
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# sql-agent-mcp-server — Docker Build Script (PS-91 / PS-97 v1.1 §1.1.3)
# Uses BuildKit secret mount for private PyPI auth — credentials never enter image layers.
#
# Variant selector (PS-97 v1.1 §1.1.3):
#   --variant public  (default) builds Dockerfile.public for external boundary
#                      publication. Package index defaults to public PyPI via the
#                      PUBLIC_PYPI_INDEX_URL build ARG; no internal index/host leaks.
#   --variant dev      builds Dockerfile.dev (internal/CI checkout) when present;
#                      falls back to Dockerfile for backward compatibility.
#
# Usage:
#   docker-build.sh [VERSION] [--variant dev|public]
#
# PUBLICATION_TAG_SUFFIX (e.g. boundary-test) still appends an isolation
# suffix so publication-test images never collide with dev/release tags.
set -euo pipefail

# ── Argument parsing ────────────────────────────────────────────
VARIANT="${PUBLICATION_BUILD_VARIANT:-public}"
POSITIONAL=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --variant)
      VARIANT="${2:-dev}"
      shift 2
      ;;
    --variant=*)
      VARIANT="${1#*=}"
      shift
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done
set -- "${POSITIONAL[@]}"

case "${VARIANT}" in
  dev|public) ;;
  *)
    echo "ERROR: --variant must be 'dev' or 'public' (got: ${VARIANT})" >&2
    exit 2
    ;;
esac

# Resolve the Dockerfile for the chosen variant. The internal/dev build kept its
# historical name "Dockerfile"; honour that when Dockerfile.dev is absent.
if [[ "${VARIANT}" == "dev" ]]; then
  if [[ -f "Dockerfile.dev" ]]; then
    DOCKERFILE="Dockerfile.dev"
  else
    DOCKERFILE="Dockerfile"
  fi
else
  DOCKERFILE="Dockerfile.${VARIANT}"
fi
if [[ ! -f "${DOCKERFILE}" ]]; then
  echo "ERROR: ${DOCKERFILE} not found (variant=${VARIANT})" >&2
  exit 2
fi

VERSION="${1:-latest}"
CONTAINER="sql-agent-mcp-server"
FOLDER="cloud-dog"
REGISTRY="${REGISTRY:-}"
PIP_CONF=".pip.conf.build"
CA_BUNDLE_FILE=".ca-bundle.build"
cleanup_build_secrets() {
  rm -f "${PIP_CONF}" "${CA_BUNDLE_FILE}"
}
trap cleanup_build_secrets EXIT

# ── Publication tag isolation (W28A-831) ──────────────────────────
# PUBLICATION_TAG_SUFFIX appends an isolation suffix (e.g. boundary-test)
# so publication test images never collide with dev/
# release tags. Empty (the default) leaves behaviour unchanged.
PUBLICATION_TAG_SUFFIX="${PUBLICATION_TAG_SUFFIX:-}"
if [[ -n "${PUBLICATION_TAG_SUFFIX}" ]]; then
  if [[ ! "${PUBLICATION_TAG_SUFFIX}" =~ ^[a-z0-9]([a-z0-9-]*[a-z0-9])?$ ]]; then
    echo "ERROR: PUBLICATION_TAG_SUFFIX must match ^[a-z0-9]([a-z0-9-]*[a-z0-9])?\$ (got: '${PUBLICATION_TAG_SUFFIX}')" >&2
    exit 2
  fi
  case "${PUBLICATION_TAG_SUFFIX}" in
    latest|dev|prod|release|stable)
      echo "ERROR: PUBLICATION_TAG_SUFFIX '${PUBLICATION_TAG_SUFFIX}' is reserved" >&2
      exit 2 ;;
  esac
  EFFECTIVE_TAG="${VERSION}-${PUBLICATION_TAG_SUFFIX}"
  echo "Publication test build: tag suffix '-${PUBLICATION_TAG_SUFFIX}' (internal registry tag will be skipped)."
else
  EFFECTIVE_TAG="${VERSION}"
fi
# CA sources (any that exist will be merged in this order)
CUSTOM_CA_CERT="${CUSTOM_CA_CERT:-}"
CORPORATE_CA_CERT="${CORPORATE_CA_CERT:-/usr/local/share/ca-certificates/cloud-dog.net.ca.crt}"
ACME_CA_CERT="${ACME_CA_CERT:-}"

echo "=========================================="
echo "Docker Build: ${FOLDER}/${CONTAINER}:${VERSION} (variant=${VARIANT}, dockerfile=${DOCKERFILE})"
echo "=========================================="

# ── PyPI Configuration ───────────────────────────────────────────
# Public variant: single public index (default public PyPI), passed to the build
# as the PUBLIC_PYPI_INDEX_URL ARG. No internal index and no secondary index
# (PS-97 v1.1 §3.3 / §4). Dev variant: configured internal single index.
if [[ "${VARIANT}" == "public" ]]; then
  PUBLIC_PYPI_INDEX_URL="${PUBLIC_PYPI_INDEX_URL:-https://pypi.org/simple/}"
  PYPI_URL="${PYPI_URL:-${PUBLIC_PYPI_INDEX_URL}}"
else
  PUBLIC_PYPI_INDEX_URL=""
  # Internal/dev builds supply their package index via the PYPI_URL env var.
  # No internal host literal is committed here; CI/dev sets PYPI_URL at build time.
  PYPI_URL="${PYPI_URL:-https://pypi.example.com/simple}"
fi
PYPI_USERNAME="${PYPI_USERNAME:-}"
PYPI_PASSWORD="${PYPI_PASSWORD:-}"
# Only the secret-mounted pip.conf may contain URL userinfo. Derive credential-free
# values via argv so credentials cannot enter shell source, build args, image history,
# or diagnostics when callers provide an authenticated index URL directly.
readarray -t _PYPI_SAFE_PARTS < <(python3 - "${PYPI_URL}" <<'PY'
import sys
from urllib.parse import urlsplit, urlunsplit

parsed = urlsplit(sys.argv[1])
host = parsed.hostname or "pypi.example.com"
netloc = f"[{host}]" if ":" in host else host
if parsed.port is not None:
    netloc = f"{netloc}:{parsed.port}"
print(host)
print(urlunsplit((parsed.scheme or "https", netloc, parsed.path, parsed.query, parsed.fragment)))
PY
)
PYPI_TRUSTED_HOST="${_PYPI_SAFE_PARTS[0]}"
PYPI_SAFE_URL="${_PYPI_SAFE_PARTS[1]}"
echo "Package index host: ${PYPI_TRUSTED_HOST} (credentials redacted)."

# Generate pip.conf for index credentials (consumed by Dockerfile via secret mount).
# Both variants use a single index-url; no extra-index fallback is allowed.
if [[ "${VARIANT}" == "public" ]]; then
  if [[ -n "${PYPI_USERNAME}" ]] && [[ -n "${PYPI_PASSWORD}" ]]; then
    cat > "${PIP_CONF}" << EOF
[global]
index-url = https://${PYPI_USERNAME}:${PYPI_PASSWORD}@${PYPI_URL#https://}
EOF
    echo "pip.conf generated with authenticated single-index access (public variant)."
  else
    cat > "${PIP_CONF}" << EOF
[global]
index-url = ${PYPI_URL}
EOF
    echo "pip.conf generated with anonymous single-index access (public variant)."
  fi
elif [[ -n "${PYPI_USERNAME}" ]] && [[ -n "${PYPI_PASSWORD}" ]]; then
  cat > "${PIP_CONF}" << EOF
[global]
index-url = https://${PYPI_USERNAME}:${PYPI_PASSWORD}@${PYPI_URL#https://}
trusted-host = ${PYPI_TRUSTED_HOST}
EOF
  echo "pip.conf generated with authenticated single-index access (dev variant)."
else
  echo "NOTE: No PYPI credentials set — using anonymous access."
  cat > "${PIP_CONF}" << EOF
[global]
index-url = ${PYPI_URL}
trusted-host = ${PYPI_TRUSTED_HOST}
EOF
  echo "pip.conf generated with anonymous single-index access (dev variant)."
fi
chmod 600 "${PIP_CONF}"

# ── UI dist ──────────────────────────────────────────────────────
# The exported tree should already contain the UI dist under vendor/.
UI_VENDOR="./vendor/sql-agent-ui-dist"
if [[ ! -d "${UI_VENDOR}" ]] || [[ ! -f "${UI_VENDOR}/index.html" ]]; then
  echo "WARNING: sql-agent UI dist not found at ${UI_VENDOR}"
  echo "Web server may not have a frontend. Proceeding anyway."
  mkdir -p "${UI_VENDOR}"
else
  echo "UI dist already present at ${UI_VENDOR}."
fi

# ── CA Certificate ───────────────────────────────────────────────
rm -f "${CA_BUNDLE_FILE}"
touch "${CA_BUNDLE_FILE}"
for cert in "${CUSTOM_CA_CERT}" "${CORPORATE_CA_CERT}" "${ACME_CA_CERT}"; do
  if [[ -n "${cert}" && -f "${cert}" ]]; then
    cat "${cert}" >> "${CA_BUNDLE_FILE}"
    echo "" >> "${CA_BUNDLE_FILE}"
  fi
done
chmod 600 "${CA_BUNDLE_FILE}"

# ── Build ────────────────────────────────────────────────────────
if [[ -n "${PUBLICATION_DRY_RUN:-}" ]]; then
  echo "DRY-RUN: build tag = ${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
  if [[ -n "${REGISTRY}" && -z "${PUBLICATION_TAG_SUFFIX}" ]]; then
    echo "DRY-RUN: registry tag = ${REGISTRY}/${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
  elif [[ -n "${PUBLICATION_TAG_SUFFIX}" ]]; then
    echo "DRY-RUN: registry tag = (skipped — publication suffix '${PUBLICATION_TAG_SUFFIX}' set)"
  else
    echo "DRY-RUN: registry tag = (skipped; set REGISTRY to tag a registry image)"
  fi
  rm -f "${PIP_CONF}" "${CA_BUNDLE_FILE}" 2>/dev/null || true
  exit 0
fi

PUBLIC_INDEX_BUILD_ARG=()
if [[ "${VARIANT}" == "public" ]]; then
  PUBLIC_INDEX_BUILD_ARG=(--build-arg PUBLIC_PYPI_INDEX_URL="${PYPI_SAFE_URL}")
else
  # Dev/internal Dockerfile takes its index host via ARGs (no internal literal in source).
  PUBLIC_INDEX_BUILD_ARG=(--build-arg PYPI_URL="${PYPI_SAFE_URL}" --build-arg PYPI_TRUSTED_HOST="${PYPI_TRUSTED_HOST}")
fi

# ── W28C-1719 publish-before-pin guard + build-provenance revision label (fail-closed) ──
_PBP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" && pwd)"
"${_PBP_DIR}/scripts/publish-before-pin-guard.sh" "${_PBP_DIR}" || exit $?
_PBP_REV="$(git -C "${_PBP_DIR}" rev-parse HEAD 2>/dev/null || echo unknown)"
# W28E-1863 fix-wave-d (WSC-014): propagate build identity to the image so the
# Dockerfile can stamp OCI labels + runtime ENV for _build_identity() / /version.
SOURCE_COMMIT="${_PBP_REV}"
SOURCE_BRANCH="$(git -C "${_PBP_DIR}" rev-parse --abbrev-ref HEAD 2>/dev/null || echo unknown)"
BUILD_DATE="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

# W28R-3021 Cloud-Dog-only boundary hardening: when an internal REGISTRY is set,
# tag the buildx output with the fully-qualified internal registry name directly so
# BuildKit never expands an unqualified name to the public `docker.io/...` default in
# the build log. The short local alias is created afterwards from the internal image.
if [[ -n "${REGISTRY}" && -z "${PUBLICATION_TAG_SUFFIX}" ]]; then
  BUILDX_PRIMARY_TAG="${REGISTRY}/${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
else
  BUILDX_PRIMARY_TAG="${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
fi

DOCKER_BUILDKIT=1 docker buildx build \
  --label "org.opencontainers.image.revision=${_PBP_REV}" \
  --progress=plain \
  --network=host \
  --load \
  -f "${DOCKERFILE}" \
  --secret id=pip_conf,src="${PIP_CONF}" \
  --secret id=ca_bundle,src="${CA_BUNDLE_FILE}" \
  "${PUBLIC_INDEX_BUILD_ARG[@]}" \
  --build-arg HTTP_PROXY="${HTTP_PROXY:-}" \
  --build-arg HTTPS_PROXY="${HTTPS_PROXY:-}" \
  --build-arg NO_PROXY="${NO_PROXY:-}" \
  --build-arg http_proxy="${http_proxy:-}" \
  --build-arg https_proxy="${https_proxy:-}" \
  --build-arg no_proxy="${no_proxy:-}" \
  --build-arg SOURCE_COMMIT="${SOURCE_COMMIT}" \
  --build-arg SOURCE_BRANCH="${SOURCE_BRANCH}" \
  --build-arg BUILD_DATE="${BUILD_DATE}" \
  -t "${BUILDX_PRIMARY_TAG}" \
  . 2>&1 | tee docker-build.log

BUILD_STATUS=${PIPESTATUS[0]}

if [[ ${BUILD_STATUS} -eq 0 ]]; then
  echo "Build OK: ${BUILDX_PRIMARY_TAG}"
  if [[ -n "${REGISTRY}" && -z "${PUBLICATION_TAG_SUFFIX}" ]]; then
    # Create the short local alias from the internal registry image (local metadata only).
    docker tag "${BUILDX_PRIMARY_TAG}" \
      "${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
    echo "Tagged: ${REGISTRY}/${FOLDER}/${CONTAINER}:${EFFECTIVE_TAG}"
  elif [[ -n "${PUBLICATION_TAG_SUFFIX}" ]]; then
    echo "Publication test image (suffix=${PUBLICATION_TAG_SUFFIX}); internal registry tag skipped (W28A-831 isolation)."
  else
    echo "Registry tag skipped; set REGISTRY to tag a registry image."
  fi
else
  echo "Build FAILED — see docker-build.log"
fi

# ── Cleanup secrets ──────────────────────────────────────────────
exit ${BUILD_STATUS}
