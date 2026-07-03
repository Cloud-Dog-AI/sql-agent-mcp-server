# Build Instructions

## Project
`sql-agent-mcp-server` - natural-language SQL and data access service.

## Prerequisites
- Python 3.12+
- Docker with BuildKit support
- Node.js 20+ and npm 10+ if you rebuild the bundled UI

## Development Setup
```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e ".[dev]"
```

Install against a single package index (public PyPI by default; override as needed):
```bash
PUBLIC_PYPI_INDEX_URL=https://pypi.org/simple/
pip install --index-url "$PUBLIC_PYPI_INDEX_URL" -e ".[dev]"
```

## Local Configuration
```bash
cat > .env.local <<'ENV'
CLOUD_DOG__API_SERVER__PORT=8083
CLOUD_DOG__WEB_SERVER__PORT=8080
CLOUD_DOG__MCP_SERVER__PORT=8081
CLOUD_DOG__A2A_SERVER__PORT=8082
CLOUD_DOG__DB__URI=sqlite:///./data/sql-agent.db
ENV
```

## Run Locally
```bash
./server_control.sh --env ./.env.local start-all
./server_control.sh --env ./.env.local status-all
./server_control.sh --env ./.env.local stop-all
```

## Run Tests
```bash
python -m pytest tests/quality --env ./.env.test -v
python -m pytest tests/unit --env ./.env.test -v
python -m pytest tests/system --env ./.env.test -v
python -m pytest tests/integration --env ./.env.test -v
python -m pytest tests/application --env ./.env.test -v
```

If you maintain separate fast or tiered env overlays, point `--env` at the file that matches your target dataset and latency budget.

## Build
### Python Package
```bash
python -m pip install build
python -m build
```

### UI Bundle
The exported tree includes the UI files used by the Docker build. Rebuild the UI only if you maintain a separate UI source tree.

### Docker Container
```bash
# Public/external image (default index = public PyPI):
./docker-build.sh latest --variant public
# Isolated publication-test image:
PUBLICATION_TAG_SUFFIX=github-test ./docker-build.sh latest --variant public
```

Build with explicit package index, proxy, and CA inputs:
```bash
PUBLIC_PYPI_INDEX_URL=https://pypi.org/simple/ \
PYPI_USERNAME=build-user \
PYPI_PASSWORD=build-password \
HTTP_PROXY=http://proxy.example.com:3128 \
HTTPS_PROXY=http://proxy.example.com:3128 \
CUSTOM_CA_CERT=./certs/ca.pem \
PUBLICATION_TAG_SUFFIX=github-test ./docker-build.sh latest --variant public
```

See [EXTERNAL-BUILD.md](EXTERNAL-BUILD.md) for the full external-builder workflow.

## Docker Push
```bash
docker tag cloud-dog/sql-agent-mcp-server:latest registry.example.com/team/sql-agent-mcp-server:latest
docker push registry.example.com/team/sql-agent-mcp-server:latest
```

## Configuration
This service reads standard `CLOUD_DOG__...` overrides from the shell, then from the env file, then from `defaults.yaml`.

## Local Secrets
Put local-only values in the env file passed to `server_control.sh` or mounted into Docker. Do not commit real credentials.

## Publication test tag isolation (W28A-831)

`docker-build.sh` honours `PUBLICATION_TAG_SUFFIX` for building isolated
publication **test** images that never collide with reserved runtime/release tags
(default unset ⇒ behaviour unchanged):

```bash
PUBLICATION_TAG_SUFFIX=public-test ./docker-build.sh <version>
# builds <image>:<version>-public-test; registry tag is skipped
```

- Preview only: `PUBLICATION_DRY_RUN=1 PUBLICATION_TAG_SUFFIX=public-test ./docker-build.sh <version>`
