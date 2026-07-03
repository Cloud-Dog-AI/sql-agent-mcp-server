# SQL Agent MCP Server - Dockerfile
# Multi-stage build for optimal image size

FROM python:3.12-slim AS builder

# --- [Proxy Configuration] ---
# Pass proxy settings during build if behind corporate proxy/firewall
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG http_proxy
ARG https_proxy
ARG no_proxy

ENV HTTP_PROXY=${HTTP_PROXY}
ENV HTTPS_PROXY=${HTTPS_PROXY}
ENV NO_PROXY=${NO_PROXY}
ENV http_proxy=${http_proxy}
ENV https_proxy=${https_proxy}
ENV no_proxy=${no_proxy}

# --- [Custom CA Certificate Installation] ---
# To install a local/private CA certificate (for MITM/inspection/proxy, etc)
# Pass the certificate filename on build like:
#   docker build --build-arg CUSTOM_CA_CERT=/path/to/cert.crt .
#
# This CA will be used for all apt-get and Python HTTPS connections.
ARG CUSTOM_CA_CERT
# Only add CA if provided
RUN if [ -n "$CUSTOM_CA_CERT" ]; then \
      echo "Installing custom CA cert: $CUSTOM_CA_CERT"; \
      if [ -f "$CUSTOM_CA_CERT" ]; then \
        cp "$CUSTOM_CA_CERT" /usr/local/share/ca-certificates/custom-ca.crt && \
        update-ca-certificates && \
        echo "✓ CA certificate installed successfully" && \
        # Also configure pip to use the system certificates \
        echo "[global]" > /etc/pip.conf && \
        echo "cert = /etc/ssl/certs/ca-certificates.crt" >> /etc/pip.conf && \
        cat /etc/pip.conf; \
      else \
        echo "WARNING: CA certificate file not found at $CUSTOM_CA_CERT"; \
        echo "Pip will use --trusted-host workaround"; \
      fi; \
    fi


# Set working directory
WORKDIR /app

# Configure apt to use proxy (important for Docker container networking)
RUN if [ -n "$HTTP_PROXY" ]; then \
      echo "Configuring apt proxy: $HTTP_PROXY"; \
      echo "Acquire::http::Proxy \"$HTTP_PROXY\";" > /etc/apt/apt.conf.d/01proxy; \
      echo "Acquire::https::Proxy \"$HTTPS_PROXY\";" >> /etc/apt/apt.conf.d/01proxy; \
      cat /etc/apt/apt.conf.d/01proxy; \
      echo "Testing proxy connectivity..."; \
      echo "Container default gateway:"; \
      ip route | grep default || echo "No default route found"; \
    fi

ARG SKIP_APT=""
# Install build dependencies (robust update; can be skipped with --build-arg SKIP_APT=1)
RUN set -eux; \
    if [ -z "$SKIP_APT" ]; then \
      echo "=== Builder: Updating apt lists & installing build deps ==="; \
      for i in 1 2 3; do \
        apt-get update && break || sleep 5; \
      done; \
      DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        gcc g++ libpq-dev default-libmysqlclient-dev pkg-config; \
      rm -rf /var/lib/apt/lists/*; \
    else \
      echo "Skipping builder apt installs (SKIP_APT set)"; \
    fi

# Install platform packages. The package index is supplied at build time by
# docker-build.sh via the mounted pip.conf secret (internal index for --variant dev).
# No internal host is hardcoded here; PYPI_URL defaults to a neutral placeholder.
ARG PYPI_URL=https://pypi.example.com/simple
ARG PYPI_TRUSTED_HOST=pypi.example.com
RUN --mount=type=secret,id=pip_conf,target=/etc/pip.conf \
    pip install --no-cache-dir \
      --extra-index-url ${PYPI_URL} \
      --trusted-host ${PYPI_TRUSTED_HOST} \
      --trusted-host files.pythonhosted.org \
      cloud-dog-config \
      cloud-dog-logging \
      cloud-dog-api-kit==0.13.0 \
      "cloud-dog-idam>=0.5.2,<0.6" \
      cloud-dog-db \
      "cloud-dog-jobs==0.4.1" \
      "cloud-dog-llm==0.3.1" \
      cloud-dog-cache \
      cloud-dog-storage \
      "cloud-dog-agent>=0.1.0" && \
    echo "✓ cloud_dog platform packages installed from public public Git PyPI"
RUN python -c "from cloud_dog_api_kit.web.proxy import WebApiProxy; print('cloud-dog-api-kit WebApiProxy OK')"

# Copy requirements and install remaining Python dependencies
COPY requirements.txt .
RUN grep -Ev '^(cloud_dog_config|cloud_dog_db|cloud_dog_logging|cloud_dog_api_kit|cloud_dog_idam|cloud_dog_cache|cloud_dog_jobs|cloud_dog_llm|cloud-dog-storage|cloud-dog-agent)([<>=].*)?$' requirements.txt > requirements.docker.txt
RUN --mount=type=secret,id=pip_conf,target=/etc/pip.conf \
    echo "=== Installing remaining Python dependencies ===" && \
    pip install --no-cache-dir \
      --trusted-host ${PYPI_TRUSTED_HOST} \
      --trusted-host files.pythonhosted.org \
      --trusted-host pypi.python.org \
      --timeout 300 \
      --retries 10 \
      --ignore-installed \
      -r requirements.docker.txt && \
    echo "✓ Python dependencies installed successfully"

# Final stage
FROM python:3.12-slim
LABEL org.opencontainers.image.licenses="Apache-2.0"
LABEL org.opencontainers.image.vendor="Cloud-Dog, Viewdeck Engineering Limited"

# --- [Proxy Configuration for final stage] ---
ARG HTTP_PROXY
ARG HTTPS_PROXY
ARG NO_PROXY
ARG http_proxy
ARG https_proxy
ARG no_proxy

ENV HTTP_PROXY=${HTTP_PROXY}
ENV HTTPS_PROXY=${HTTPS_PROXY}
ENV NO_PROXY=${NO_PROXY}
ENV http_proxy=${http_proxy}
ENV https_proxy=${https_proxy}
ENV no_proxy=${no_proxy}

# --- [Custom CA Certificate Installation - final stage] ---
# Mirror the builder-stage CA install so apt/pip in this stage trust the corporate CA
ARG CUSTOM_CA_CERT
RUN if [ -n "$CUSTOM_CA_CERT" ]; then \
      echo "Installing custom CA cert (final stage): $CUSTOM_CA_CERT"; \
      if [ -f "$CUSTOM_CA_CERT" ]; then \
        cp "$CUSTOM_CA_CERT" /usr/local/share/ca-certificates/custom-ca.crt && \
        update-ca-certificates && \
        echo "✓ CA certificate installed successfully (final stage)" && \
        echo "[global]" > /etc/pip.conf && \
        echo "cert = /etc/ssl/certs/ca-certificates.crt" >> /etc/pip.conf && \
        cat /etc/pip.conf; \
      else \
        echo "WARNING: CA certificate file not found at $CUSTOM_CA_CERT (final stage)"; \
      fi; \
    fi

# Set working directory
WORKDIR /app

# Configure apt to use proxy (important for Docker container networking)
RUN if [ -n "$HTTP_PROXY" ]; then \
      echo "Configuring apt proxy for final stage: $HTTP_PROXY"; \
      echo "Acquire::http::Proxy \"$HTTP_PROXY\";" > /etc/apt/apt.conf.d/01proxy; \
      echo "Acquire::https::Proxy \"$HTTPS_PROXY\";" >> /etc/apt/apt.conf.d/01proxy; \
      cat /etc/apt/apt.conf.d/01proxy; \
    fi

# Break down runtime package installation for debugging
# Step 1-6: Update and install runtime packages (can be skipped with SKIP_APT)
ARG SKIP_APT=""
RUN set -eux; \
    if [ -z "$SKIP_APT" ]; then \
      echo "=== Final Stage - Updating apt lists & installing runtime packages ==="; \
      for i in 1 2 3; do \
        apt-get update && break || sleep 5; \
      done; \
      DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        libpq5 libmariadb3 curl netcat-openbsd procps net-tools; \
      echo "✓ Runtime packages installed"; \
      rm -rf /var/lib/apt/lists/*; \
    else \
      echo "Skipping final-stage apt installs (SKIP_APT set)"; \
    fi

# Cleanup done above

# Copy Python packages from builder
COPY --from=builder /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin

# Copy application code with proper directory structure
# Copy source code directories
COPY src ./src
COPY scripts ./scripts
COPY prompts ./prompts
COPY vendor/sql-agent-ui-dist /app/ui/dist

# Normalise copied file modes so the non-root runtime user can import/read
# application code even when the worktree contains overly restrictive modes.
RUN find /app/src /app/scripts /app/prompts /app/ui/dist \
      -type d -exec chmod 755 {} + && \
    find /app/src /app/scripts /app/prompts /app/ui/dist \
      -type f -exec chmod 644 {} +

# Copy configuration and script files
COPY env-example env-docker-defaults *.py *.sh *.yaml DOCKER-BUILD.* README.md LICENSE ./

# Create necessary runtime directories and hand ownership to the service user.
# Local Docker writes metadata to ./private/metadata.md, so /app/private must
# exist before the non-root runtime process starts.
RUN mkdir -p /app/logs /app/database /app/cache /app/query_responses /app/prompts /app/certificates /app/private && \
    chown -R 1000:1000 /app/logs /app/database /app/cache /app/query_responses /app/certificates /app/private

# Make scripts executable (with error handling)
RUN if [ -f "docker-entrypoint.sh" ]; then chmod +x docker-entrypoint.sh; fi && \
    if [ -f "healthcheck.sh" ]; then chmod +x healthcheck.sh; fi

# Set Python path
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app

# Health check configuration
# API_PORT used by healthcheck.sh
ENV API_PORT=8083

# Expose ports
# 8080: Web UI
# 8083: API Server  
# 8081: MCP Server (optional)
# 8082: A2A Server (optional)
EXPOSE 8080 8083 8081 8082

# Health check targets the enabled services' /health endpoints rather than API
# readiness. API readiness can remain false during long background enrichment,
# but the container should become healthy once the exposed routes are serving.
HEALTHCHECK --interval=30s --timeout=30s --start-period=90s --retries=3 \
    CMD sh /app/healthcheck.sh

# Set entrypoint
ENTRYPOINT ["/app/docker-entrypoint.sh"]

# Default command: "auto" mode checks *_ENABLED environment variables
# Override with: command: ["api"] for API-only, ["web"] for Web-only, etc.
CMD ["auto"]
