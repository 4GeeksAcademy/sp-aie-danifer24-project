# Nexova — Proyecto de Ingeniería de IA

[English](./README.md)

Este monorepo contiene una solución desarrollada para **Nexova**, una consultora de recursos humanos y adquisición de talento, como parte de un caso de empresa del **programa de Ingeniería de IA de 4Geeks Academy**. Reúne una web pública y herramientas internas para apoyar la selección, los proveedores, las incidencias, el inventario y las consultas comerciales.

El proyecto también explora flujos asistidos por IA: un agente conversacional responde preguntas comerciales mediante una base de conocimiento RAG y accede a información operativa mediante herramientas MCP. La telemetría y el reporting apoyan el análisis de la actividad del negocio.

## Arquitectura

```text
Website / Backoffice
        │
        ▼
  Backend FastAPI ───────────────► PostgreSQL / TinyDB
        │
        ├── Agente LangGraph ────► Servidor MCP ──► herramientas operativas
        │          │
        │          └── RAG ──────► Qdrant + modelos de embeddings y generación
        │
        └── Telemetría / reporting ─► Prefect, Celery y Redis
```

- **Interfaces:** `uis/website/` es la web pública; `uis/backoffice/` reúne operaciones y herramientas internas. `apps/talent-pipeline-tracker/` es una aplicación independiente de candidaturas.
- **API:** `services/api/` expone autenticación y endpoints de negocio, incluidos proveedores, incidencias, inventario, conocimiento y agente.
- **IA:** el agente LangGraph utiliza herramientas MCP y RAG. La base de conocimiento parte de cuatro documentos: líneas de servicio, tarifas, SLA de contratación y manejo de objeciones. Los documentos se dividen en fragmentos y se indexan en Qdrant; el modelo genera respuestas a partir de la evidencia recuperada.
- **Datos:** PostgreSQL almacena inventario y otros datos de la aplicación; TinyDB guarda proveedores y otros registros operativos. El proyecto incluye pipelines de telemetría y reporting, con Prefect para orquestación y Celery/Redis para tareas en segundo plano.
- **Código compartido y documentación:** `packages/shared/`, `data/` y `docs/` contienen utilidades compartidas, pipelines y documentación técnica.

## Stack

| Área | Tecnologías |
| --- | --- |
| Frontend | Next.js, React, TypeScript |
| Backend | Python, FastAPI, Pydantic, SQLModel |
| Datos y búsqueda | PostgreSQL, TinyDB, Qdrant |
| IA e integraciones | LangGraph, MCP, API de modelos compatible con OpenAI |
| Flujos y operaciones | Prefect, Celery, Redis, Flower, Docker Compose |

## Ejecución local

### Requisitos

- Docker con Compose.
- Una base de datos PostgreSQL accesible desde los contenedores. Compose no inicia PostgreSQL.
- Un archivo `.env` en la raíz configurado para el entorno. Como mínimo, Compose requiere `DATABASE_URL`, `JWT_SECRET_KEY`, `ACCESS_TOKEN_EXPIRE_MINUTES`, `PASSWORD_RESET_URL`, `API_PORT`, `WEBSITE_PORT`, `BACKOFFICE_PORT`, `NODE_ENV`, `NEXTJS_MODE`, `NEXT_PUBLIC_INVENTORY_API_URL` y `DOCKER_NETWORK_NAME`. Usa puertos coherentes con las URL públicas de la API y las interfaces. Nunca subas credenciales al repositorio.
- Para el RAG y las funcionalidades que usan modelos, configura `LLM_API_KEY`, `LLM_BASE_URL`, `EMBEDDING_MODEL` y `GENERATION_MODEL` con un proveedor compatible. La recuperación de contraseña requiere los ajustes de Resend descritos en la [documentación de la API](./services/api/README.md).

### Iniciar los servicios

Desde la raíz del repositorio, después de configurar `.env`:

```bash
docker compose up -d --build
docker compose ps
```

Compose inicia la web, el backoffice, la API, el servidor MCP, Qdrant, Redis, el worker de Celery y Flower. Abre la web y el backoffice en los puertos definidos por `WEBSITE_PORT` y `BACKOFFICE_PORT`; la documentación de la API está en `http://localhost:<API_PORT>/docs`. Los puertos locales habituales son 3000, 3001 y 8000, respectivamente.

```bash
docker compose logs -f api uis
docker compose down
```

Al detener Compose no se eliminan sus volúmenes con nombre. El Talent Pipeline Tracker independiente no se inicia con esta configuración de Compose.

### Preparar la base de conocimiento RAG

Iniciar Qdrant no indexa los documentos automáticamente. Con Python 3.11+, [uv](https://docs.astral.sh/uv/), una instancia Qdrant accesible y las credenciales del modelo configuradas, ejecuta desde la raíz:

```bash
uv run --env-file .env --group rag python -c "from data.process.rag import setup; print(setup())"
```

Para un comando ejecutado en el host, `QDRANT_URL` debe ser accesible desde el host, no solo desde la red de Docker. La indexación usa el servicio de embeddings configurado y puede generar costes del proveedor. Consulta el [diseño RAG](./docs/rag/rag-design.md) para los detalles de indexación, recuperación y evaluación.

Algunas funcionalidades requieren configuración adicional: las migraciones SQL deben aplicarse explícitamente a la base prevista y el reporting necesita permisos de base de datos y un deployment de Prefect. No ejecutes migraciones ni scripts de carga de datos contra una base sin autorización. Consulta la [documentación de la API](./services/api/README.md) y el [contexto técnico](./memory-bank/techContext.md); este último puede describir otra rama o un estado anterior del proyecto.

## Más información

- [Diseño RAG](./docs/rag/rag-design.md)
- [Documentación de la API](./services/api/README.md)
- [Aplicaciones frontend](./uis/README.es.md)
- [Contexto de negocio](./memory-bank/projectbrief.md)

Basado en la plantilla de proyectos de empresa de Ingeniería de IA de 4Geeks Academy.
