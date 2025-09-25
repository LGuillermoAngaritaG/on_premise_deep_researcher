# On-Premise Deep Researcher

## Overview
Deep Researcher is an on-premises research assistant that orchestrates multiple LLM agents to plan, investigate, and write high quality reports. It ships with:

- A FastAPI backend that coordinates planner, researcher, and writer agents built on `pydantic-ai`
- A Chainlit front-end that streams agent activity for a collaborative UX
- A Model Context Protocol (MCP) server that exposes web search and content fetching tools
- PostgreSQL persistence for conversations, plans, agent state, and generated reports

## Architecture
- **Backend (`back_end/`)**: FastAPI app that provides `/sessions`, `/converse`, and `/health` endpoints, persists conversations via SQLAlchemy, and streams NDJSON agent updates. Agents load Jinja-powered prompts from `config/prompts` and can call MCP tools.
- **Frontend (`front_end/`)**: Chainlit UI that creates user sessions, streams responses from the backend, and renders agent steps (questions, tool calls, end nodes, final report).
- **MCP server (`mcp/`)**: FastMCP service exposing `search` and `fetch` tools with Google/DuckDuckGo aggregation and Markdown conversion for web pages.
- **Data layer**: PostgreSQL database managed through Alembic migrations (`back_end/db/migrations`). All conversations, tool calls, and agent state transitions are stored.

## Repository Layout
```text
back_end/        FastAPI service, agent logic, Alembic migrations, prompts
front_end/       Chainlit application, API client models, local config
mcp/             Model Context Protocol search/fetch server
research/        Jupyter notebooks exploring each agent stage
docker-compose.yml  Orchestrates Postgres, backend, frontend, MCP services
.env.example     Shared environment configuration template
```

## Environment Variables
Copy `.env.example` to `.env` and adjust values before running any service. Key variables:

| Variable | Service | Required | Description |
| --- | --- | --- | --- |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB`, `POSTGRES_PORT` | Postgres | Yes | Credentials and exposed port for the database container |
| `BACK_END_DATABASE_URL` | Backend | Yes (docker) | SQLAlchemy URL the backend uses inside Docker (`postgres_db` host) |
| `DATABASE_URL` | Backend | Yes (local) | SQLAlchemy URL when running the backend directly on the host |
| `GOOGLE_API_KEY` | Backend | Yes | API key for the selected `MODEL_NAME` (defaults to `google-gla:gemini-2.5-pro`) |
| `MODEL_NAME` | Backend | Yes | LLM identifier passed to `pydantic-ai` agents |
| `BACK_END_PORT` | Backend | Optional | Host port that maps to FastAPI's `8000` inside the container |
| `FRONTEND_BASE_URL`, `FRONTEND_CONVERSE_ENDPOINT`, `FRONTEND_CREATE_SESSION_ENDPOINT` | Frontend | Yes | Chainlit client routing to the backend API |
| `FRONTEND_WELCOME_MESSAGE` | Frontend | Optional | Optional greeting shown in the Chainlit UI |
| `FRONT_END_PORT` | Frontend | Optional | Host port that maps to Chainlit's `8000` inside the container |
| `MCP_PORT` | MCP | Optional | Host port for the MCP server (defaults to `8080`) |

> Tip: Keep `.env` files out of source control; only `.env.example` should be committed.

## Quick Start (Docker Compose)
1. Install Docker and Docker Compose.
2. Duplicate the template: `cp .env.example .env` and fill in required fields (especially `GOOGLE_API_KEY`).
3. Launch the stack:
   ```bash
   docker compose up --build
   ```
4. Open the services:
   - Chainlit UI: `http://localhost:${FRONT_END_PORT:-8001}`
   - Backend API docs (FastAPI auto docs disabled; use `GET /health` to verify): `http://localhost:${BACK_END_PORT:-8002}/health`
   - MCP server probe: `http://localhost:${MCP_PORT:-8080}/mcp`
5. Use the Chainlit UI to start a session, ask a research question, and watch the planner/researcher/writer steps stream in real time.

To shut everything down, press `Ctrl+C` in the Compose terminal and run `docker compose down` to remove containers (volumes are retained for Postgres data persistence).

## Manual Development Setup
All Python projects target 3.12 and use `uv` for dependency management. Install it once with `pip install uv`.

### Backend (FastAPI)
```bash
cd back_end
cp .env.example .env  # or point to the shared top-level .env
uv sync               # creates .venv and installs locked deps
uv run alembic upgrade head
uv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```
The backend streams newline-delimited JSON (`application/x-ndjson`) when calling `POST /converse`. Database state is persisted in Postgres; set `DATABASE_URL` to a reachable instance.

### Frontend (Chainlit)
```bash
cd front_end
cp .env.example .env
uv sync --group dev
uv run chainlit run app.py --host 0.0.0.0 --port 8000 --watch
```
Ensure the `.env` values point Chainlit to the running backend endpoints.

### MCP Search & Fetch Server
```bash
cd mcp
uv sync
uv run python main.py
```
By default the MCP server listens on `http://localhost:8080/mcp` and exposes two tools: `search(queries: List[str])` and `fetch(urls: List[str])`.

## Backend API Reference
| Method | Endpoint | Description |
| --- | --- | --- |
| `POST` | `/sessions` | Create or reuse a session; accepts optional `session_id` and returns the active identifier. |
| `POST` | `/converse` | Stream planner -> researcher -> writer progress for a message. Requires `session_id`, `message`, and optional `mcp` JSON describing available servers. |
| `GET` | `/health` | Lightweight health check returning `{ "status": "ok" }`. |

### Example Requests
Create a session:
```bash
curl -X POST http://localhost:8000/sessions \
  -H "Content-Type: application/json" \
  -d '{"session_id": null}'
```
Stream a conversation (notice `-N` for live updates):
```bash
curl -N -X POST http://localhost:8000/converse \
  -H "Content-Type: application/json" \
  -d '{
        "session_id": "<your-session>",
        "message": "Produce a market analysis of residential solar adoption in 2024",
        "mcp": "{\n  \"mcpServers\": {\n    \"Search and Fetch Server\": {\n      \"url\": \"http://localhost:8080/mcp\"\n    }\n  }\n}"
      }'
```
Each line in the response is a JSON object representing a `ChatMessage` emitted by one of the agents or the final report.

## Agent Prompts & Customisation
- Prompt templates live in `back_end/config/prompts/*.j2` and are Markdown files with YAML front matter. Update these to tweak planner questions, researcher tool usage, or writer tone.
- `PromptManager` renders Jinja placeholders before passing prompts to agents, so you can introduce new template variables when needed.
- The `utils/mcp_parser.py` helper lets you supply additional MCP servers by POSTing a JSON config in the `mcp` field of `/converse` requests.

## Persistence & Migrations
- ORM models are defined in `back_end/db/migrations/models.py`.
- Run `uv run alembic revision --autogenerate -m "<message>"` from `back_end/db/migrations` to create new migrations, then `uv run alembic upgrade head` to apply them.
- The backend automatically applies `alembic upgrade head` on container start (see `back_end/Dockerfile`).
- Conversations are stored as rows in `messages`; agent state (plan acceptance, sections, report) is stored in `states` to support resumable sessions.

## Research Notebooks
The `research/` directory contains Jupyter notebooks (`01_planner.ipynb`-`04_deep_researcher.ipynb`) that walk through each stage of the agent pipeline. Launch them with your preferred environment (e.g., `uv run jupyter lab`) to experiment with prompts, tool outputs, and database interactions interactively.

## Troubleshooting
- **Empty or stalled streams**: confirm the MCP server is reachable and that `GOOGLE_API_KEY` authorises the configured `MODEL_NAME`.
- **Database errors**: check that Postgres is running and that the URL matches your environment. Re-run migrations if schemas diverge.
- **Chainlit cannot connect**: verify `BASE_URL` and endpoints in `front_end/.env` point to the backend service (use container hostnames when running under Docker Compose).
- **Adding new MCP tools**: extend `mcp/modules/` with new FastMCP tools, rebuild the image, and include the server definition in the `mcp` JSON payload.

## Future Improvements
- Implement caching for repeated MCP queries to reduce search latency.
- Expand the MCP catalog with domain-specific tools (RAG, software engineering, database access, browser automation).
- Parallelise research steps so searches and extractions can run concurrently when plans branch.
- Add export formats beyond Markdown, such as PDFs, slide decks, or application scaffolds.
- Upgrade the UI with a richer JavaScript front end while retaining Chainlit for rapid prototyping.