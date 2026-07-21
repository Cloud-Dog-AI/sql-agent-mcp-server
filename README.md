---
template-id: T-RME
template-version: 1.0
applies-to: README.md
---

# SQL Agent MCP Server

`sql-agent-mcp-server` exposes natural-language SQL tooling over REST, Web UI, MCP, and A2A-compatible endpoints.

## Publication Quick Start

Prerequisites:

- Docker 24 or newer with BuildKit enabled
- Python 3.13 if you run the package locally (project runtime contract, W28R-3021)
- Public package source: `https://pypi.org/simple/` (override with `PUBLIC_PYPI_INDEX_URL`)

Build the public image (see [EXTERNAL-BUILD.md](EXTERNAL-BUILD.md) for full guidance):

```bash
./docker-build.sh latest --variant public
```

Run the local smoke by executing the shell block in [PUBLICATION-SMOKE.md](PUBLICATION-SMOKE.md) with `TAG=latest-gitea-test`.

The smoke run uses [env-example](env-example) and probes:

- API: `8083`
- Web: `8080`
- MCP: `8081`
- A2A: `8082`

## Local Development

```bash
python3.13 -m venv .venv
. .venv/bin/activate
pip install --upgrade pip
pip install --index-url https://pypi.org/simple/ -r requirements.lock
pip install --index-url https://pypi.org/simple/ -e ".[dev]"
```

The cloud-dog platform packages must be available on the active index. See
[EXTERNAL-BUILD.md](EXTERNAL-BUILD.md) if they are not yet on your public index.

Runtime configuration is loaded from the env file passed to `server_control.sh`, then from shell environment variables, then from `defaults.yaml`.

## Documentation

- [BUILD.md](BUILD.md)
- [PUBLICATION-SMOKE.md](PUBLICATION-SMOKE.md)
- [env-example](env-example)

## Licence

Apache-2.0 - Copyright (c) 2026 Cloud-Dog, Viewdeck Engineering Limited

## Security & Publication Notes

Authentication and authorisation use the platform IDAM credential/cert model; do not commit secrets.
This public source mirror excludes internal operations material; build artefacts (e.g. the UI bundle) are regenerated at build time.
