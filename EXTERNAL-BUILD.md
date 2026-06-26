# External Build Guide — sql-agent-mcp-server

This guide lets an **external builder** rebuild and smoke-test `sql-agent-mcp-server`
from this published source alone, using only public package indexes. It assumes no
access to Cloud-Dog internal infrastructure (no internal PyPI, no internal registry,
no Vault, no preprod hosts).

The public build path uses:

- `Dockerfile.public` — public/external image (single public package index via a build ARG)
- `docker-env.public.example` — example environment with public-safe placeholders
- `docker-build.sh --variant public` — builds `Dockerfile.public`
- `PUBLICATION-SMOKE.md` — local Docker smoke probes
- `requirements.lock` — pinned, hash-free dependency lock (reproducible installs)

## 1. Prerequisites

| Platform | Requirements |
|----------|--------------|
| Linux    | Docker 24+ with BuildKit; or Python 3.12 for the pure-source path |
| macOS    | Docker Desktop 4.x (BuildKit on by default); or Python 3.12 (`brew install python@3.12`) |
| Windows  | Docker Desktop with WSL2 backend; run the shell snippets from a WSL2 / Git-Bash shell |

The cloud-dog platform packages (`cloud-dog-config`, `cloud-dog-logging`,
`cloud-dog-api-kit`, `cloud-dog-idam`, `cloud-dog-db`, `cloud-dog-cache`,
`cloud-dog-jobs`, `cloud-dog-llm`, `cloud-dog-storage`) must be resolvable from your
chosen public index. The default index is public PyPI (`https://pypi.org/simple/`).
If a platform package is not yet on your index, install it from its public
GitHub-mirrored source (`pip install -e .` against `github.com/cloud-dog-ai/<pkg>`)
before building — do NOT add a second index (`--extra-index-url` is forbidden by the
isolation standard).

## 2. Docker path (recommended)

```bash
# 1. Build the public image (uses Dockerfile.public; default index = public PyPI)
./docker-build.sh latest --variant public

# To point at a different public index (e.g. GitHub Packages or a mirror):
PUBLIC_PYPI_INDEX_URL=https://pypi.org/simple/ ./docker-build.sh latest --variant public
```

The build ARG `PUBLIC_PYPI_INDEX_URL` is the ONLY package-index input. The default
is public PyPI; nothing points at an internal index, registry, or hostname.

```bash
# 2. Smoke-test the built image locally (see PUBLICATION-SMOKE.md for the full block)
TAG=latest bash -c "$(sed -n '/^```bash/,/^```/p' PUBLICATION-SMOKE.md | sed '1d;$d')"
```

The smoke run starts the container with `docker-env.public.example` and probes the
API (8083), Web (8080), MCP (8081), and A2A (8082) surfaces. Auth-gated `401/403`
and redirects count as PASS — they prove the surface is up and routing.

## 3. Pure-source / package path (no Docker)

```bash
python3.12 -m venv .venv
. .venv/bin/activate            # Windows: .venv\Scripts\activate
python -m pip install --upgrade pip
# Reproducible install from the lock (single public index)
python -m pip install --index-url https://pypi.org/simple/ -r requirements.lock
# Editable install of the service itself
python -m pip install --index-url https://pypi.org/simple/ -e .

# Configure and run
cp docker-env.public.example .env
# edit .env: set CLOUD_DOG__DB__URI, CLOUD_DOG__LLM__*, credentials
./server_control.sh --env .env start all
./server_control.sh --env .env status all
```

## 4. Where evidence goes / how to return results

Write all build/smoke evidence under `./external-build-evidence/` (create it):

```bash
mkdir -p external-build-evidence
./docker-build.sh latest --variant public 2>&1 | tee external-build-evidence/build.log
# run the smoke block, capturing output:
#   ... | tee external-build-evidence/smoke.log
docker inspect --format '{{.Id}}' cloud-dog/sql-agent-mcp-server:latest \
  > external-build-evidence/image-digest.txt
```

Return a tarball + checksum to the requester:

```bash
tar -czf sql-agent-external-build-evidence.tar.gz external-build-evidence/
sha256sum sql-agent-external-build-evidence.tar.gz > sql-agent-external-build-evidence.tar.gz.sha256
```

Include in the tarball: `build.log`, `smoke.log`, `image-digest.txt`, and the host
OS / Docker / Python versions (`docker --version`, `python3 --version`).

## 5. Troubleshooting

- **A platform package fails to resolve from the public index** — STOP. Do not add
  `--extra-index-url`. Publish the missing package to your index, or `pip install -e .`
  it from its public GitHub-mirrored source, then re-run.
- **TLS / CA errors behind a corporate proxy** — set `HTTP_PROXY` / `HTTPS_PROXY` and
  mount your CA bundle (`REQUESTS_CA_BUNDLE` / `SSL_CERT_FILE`), per
  `docker-env.public.example`.
- **Smoke probe returns 000** — the service is still starting; the smoke script
  retries for up to `SMOKE_ATTEMPTS` (default 120) seconds. Check `docker logs`.
