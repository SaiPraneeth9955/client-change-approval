# Client Change Approval

Get client approval before extra work begins. Client Change Approval is a synthetic demo for fixed-fee web agencies that already use Claude and invoice separately.

Claude reads the active project scope and creates a draft through MCP. The agency edits the draft, shares a locked revision and sees the client's decision in the audit history. PostgreSQL retains the work after the chat ends. The agency dashboard reports approved-to-bill value. The application has no model, inference API, embeddings, billing integration or AI credentials.

## Run locally

Use Python 3.12 and PostgreSQL 17. Create a database for local development and set `DATABASE_URL` to its PostgreSQL connection string. Supply distinct, randomly generated values of at least 20 characters for `WORKSPACE_PASSWORD` and `MCP_TOKEN` in the shell or hosting environment. Keep secrets out of Git.

```sh
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
export PUBLIC_BASE_URL=http://127.0.0.1:3000
.venv/bin/python -m uvicorn app:app --host 127.0.0.1 --port 3000 --no-access-log
```

Open `/workspace` to sign in. `/health` checks the database connection. MCP Streamable HTTP uses `/mcp`.

- [Deployment, reviewer connection, and demo prompt](docs/deployment.md)
- [Project configuration, migration and verification](docs/projects.md)
- [Architecture, state transitions, and security limits](docs/architecture.md)
- [Acceptance evidence and founder pitch](docs/acceptance.md)

## Acceptance checks

Use a **local** PostgreSQL role that can create databases. The suite creates and drops an isolated database. It starts and restarts Uvicorn itself.

```sh
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m playwright install chromium
TEST_DATABASE_URL='postgresql:///postgres' .venv/bin/python -m unittest discover -s tests -v
```

Set `CHROMIUM_PATH` to a compatible installed Chromium to skip the Playwright browser download. Set `SCREENSHOT_DIR` to save browser captures with the review token masked.
