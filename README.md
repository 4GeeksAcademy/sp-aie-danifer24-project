# Nexova — AI Engineering project

[Español](./README.es.md)

This monorepo contains a solution built for **Nexova**, a talent acquisition and HR consulting company, as part of a company case in the **4Geeks Academy AI Engineering program**. It brings together a public website and internal tools to support recruitment, suppliers, incidents, inventory and commercial enquiries.

The project also explores AI-assisted workflows: a conversational agent answers commercial questions using a RAG knowledge base and accesses operational information through MCP tools. Telemetry and reporting support the analysis of business activity.

## Architecture

```text
Website / Backoffice
        │
        ▼
  FastAPI backend ───────────────► PostgreSQL / TinyDB
        │
        ├── LangGraph agent ─────► MCP server ──► operational tools
        │          │
        │          └── RAG ──────► Qdrant + embedding and generation models
        │
        └── Telemetry / reporting ─► Prefect, Celery and Redis
```

- **Interfaces:** `uis/website/` is the public site; `uis/backoffice/` provides internal operations and team tools. `apps/talent-pipeline-tracker/` is a separate recruitment application.
- **API:** `services/api/` exposes authentication and business endpoints, including suppliers, incidents, inventory, knowledge and the agent.
- **AI:** the LangGraph agent uses MCP tools and RAG. The knowledge base draws from four documents: service lines, pricing, hiring-process SLA and objection handling. The documents are chunked and indexed in Qdrant; the model generates answers from retrieved evidence.
- **Data:** PostgreSQL stores inventory and other application data; TinyDB stores suppliers and other operational records. The project includes telemetry and reporting pipelines, with Prefect for orchestration and Celery/Redis for background tasks.
- **Shared code and documentation:** `packages/shared/`, `data/` and `docs/` contain shared utilities, pipelines and technical documentation.

## Stack

| Area | Technologies |
| --- | --- |
| Frontend | Next.js, React, TypeScript |
| Backend | Python, FastAPI, Pydantic, SQLModel |
| Data and search | PostgreSQL, TinyDB, Qdrant |
| AI and integrations | LangGraph, MCP, OpenAI-compatible model API |
| Workflows and operations | Prefect, Celery, Redis, Flower, Docker Compose |

## Run locally

### Prerequisites

- Docker with Compose.
- A PostgreSQL database accessible from the containers. Compose does not start PostgreSQL.
- A root `.env` configured for your environment. At minimum, Compose requires `DATABASE_URL`, `JWT_SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `PASSWORD_RESET_URL`, `API_PORT`, `WEBSITE_PORT`, `BACKOFFICE_PORT`, `NODE_ENV`, `NEXTJS_MODE`, `NEXT_PUBLIC_INVENTORY_API_URL` and `DOCKER_NETWORK_NAME`. Use ports consistent with the public API and frontend URLs. Never commit credentials.
- For RAG and model-backed features, configure `LLM_API_KEY`, `LLM_BASE_URL`, `EMBEDDING_MODEL` and `GENERATION_MODEL` for a compatible provider. Password recovery requires the Resend settings described in the [API documentation](./services/api/README.md).

### Start the services

From the repository root, after configuring `.env`:

```bash
docker compose up -d --build
docker compose ps
```

Compose starts the website, backoffice, API, MCP server, Qdrant, Redis, Celery worker and Flower. Open the website and backoffice at the ports set by `WEBSITE_PORT` and `BACKOFFICE_PORT`; the API documentation is at `http://localhost:<API_PORT>/docs`. Typical local ports are 3000, 3001 and 8000, respectively.

```bash
docker compose logs -f api uis
docker compose down
```

Stopping Compose does not remove its named volumes. The separate Talent Pipeline Tracker is not started by this Compose configuration.

### Prepare the RAG knowledge base

Starting Qdrant does not automatically index the documents. With Python 3.11+, [uv](https://docs.astral.sh/uv/), a reachable Qdrant instance and model credentials configured, run from the repository root:

```bash
uv run --env-file .env --group rag python -c "from data.process.rag import setup; print(setup())"
```

For a command run on the host, `QDRANT_URL` must be reachable from the host, not just from the Docker network. Indexing uses the configured embedding service and may incur provider costs. See the [RAG design](./docs/rag/rag-design.md) for indexing, retrieval and evaluation details.

Some features need additional setup: SQL migrations must be applied explicitly to the intended database, and reporting requires its own database permissions and Prefect deployment. Do not run migrations or seed scripts against a database without authorization. See the [API documentation](./services/api/README.md) and [technical context](./memory-bank/techContext.md); the latter may describe a different branch or earlier project state.

## Further reading

- [RAG design](./docs/rag/rag-design.md)
- [API documentation](./services/api/README.md)
- [Frontend applications](./uis/README.md)
- [Business context](./memory-bank/projectbrief.md)

Based on the 4Geeks Academy AI Engineering company-project template.
