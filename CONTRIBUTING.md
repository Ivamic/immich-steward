# Contributing to Steward for Immich

Every kind of help is welcome:

- **Bugs**: open an [issue](https://github.com/Ivamic/immich-steward/issues) with the versions of Steward and Immich and the steps to
  reproduce.
- **Ideas and questions**: start a thread in [Discussions](https://github.com/Ivamic/immich-steward/discussions). Stories of how you use
  the app and which photos it fails on are welcome too.
- **Your language**: the interface is in English, German, French, Italian and Russian. If you would like
  another one, open an [issue](https://github.com/Ivamic/immich-steward/issues). Help with checking a translation is especially welcome,
  see [Translations](#translations).
- **Pull requests**: for anything bigger than a small fix, please discuss it in an issue or a discussion
  first, so that your work fits the project. Contributions are under the license of the project,
  [AGPL-3.0-or-later](LICENSE).
- **Security issues**: please report them privately, see [SECURITY.md](SECURITY.md).
- **Private matters**: for anything you'd rather not discuss in public, write to
  [ivamic@proton.me](mailto:ivamic@proton.me). Bugs and questions are better in issues and discussions:
  the answer helps others too.

## Architecture

- Backend: Python (FastAPI), PostgreSQL with pgvector.
- Runs with Docker Compose next to your Immich server.
- ML modules run in workers: separate processes that take jobs from the core over HTTP, on the
  server CPU or on another computer with a GPU. Workers never see an Immich API key: the core
  gives them the photos.
- Web UI: timeline gallery with filters, photo view with a map, keyboard-driven review.
- UI in English, German, French, Italian and Russian.

## Development

Repository layout:

| Path | Contents |
|---|---|
| `core/` | Core service: Python package `steward` (FastAPI), Alembic migrations, tests |
| `worker/` | Worker: Python package `steward_worker` that runs ML location modules (GeoCLIP, similar photos) |
| `frontend/` | Web UI: SvelteKit single-page app; translations in `frontend/messages/` |
| `docker/` | Dockerfiles of the core image (with the built web UI) and of the worker image (CPU); `.github/workflows/release.yml` publishes them for every version tag |
| `compose.yaml` | Core service, PostgreSQL with pgvector, optional worker (profile `worker`); attached to every release |
| `compose.build.yaml` | Builds the images from this source instead of pulling them |
| `docs/` | User documentation, starting at [docs/README.md](docs/README.md) |

Requirements: Python 3.12 with [uv](https://docs.astral.sh/uv/), Node.js 24 with pnpm, Docker.
Run all commands from the repository root unless stated otherwise.

```sh
cp .env.example .env            # then set DB_PASSWORD and STEWARD_DATABASE_URL

# Database only, exposed on localhost
docker compose -f compose.yaml -f compose.dev.yaml up -d db

# Core service on http://127.0.0.1:8080
uv sync
uv run alembic -c core/alembic.ini upgrade head
uv run python -m steward --reload

# Web UI dev server on http://localhost:5173 (proxies /api to the core)
cd frontend && pnpm install && pnpm dev

# Optional: a worker with GeoCLIP and similar photos (PyTorch for the CPU; --extra cuda for an
# NVIDIA GPU). The core needs the same STEWARD_WORKER_TOKEN in .env.
uv sync --all-packages --extra geoclip --extra similar --extra details --extra orientation --extra street --extra cpu
STEWARD_WORKER_TOKEN=... uv run python -m steward_worker --core http://127.0.0.1:8080 --modules similar,geoclip
```

Checks (the same as in CI):

```sh
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
cd frontend && pnpm check && pnpm lint && pnpm test && pnpm check:licenses

# The built web UI in a browser, with a made-up core (the first time: the browser itself)
pnpm exec playwright install chromium
pnpm test:e2e
```

Database integration tests run when `STEWARD_TEST_DATABASE_URL` is set.

Full stack in Docker (UI on http://localhost:8780 by default):

```sh
docker compose -f compose.yaml -f compose.build.yaml up -d --build
```

### Translations

UI strings live in `frontend/messages/<locale>.json`; English (`en.json`) is the source.
A new string must be added to every locale file at once — a test checks that all locales
have the same keys and placeholders.

The German, French and Italian translations were made with the help of AI and have not been
reviewed by native speakers yet. Corrections are very welcome: open a pull request against the
locale file or an issue with the wrong wording.

The README is translated too (`README.<locale>.md`). The English README is the reference: a translation is outdated when `README.md` was changed in a
later commit than the translation.
