# NVIDIA NIM + pydantic-ai (Quick Start)

Serve a local LLM with **NVIDIA NIM** in Docker, then call it from **pydantic-ai** using the OpenAI-compatible API.

## 0) Prerequisites

* NVIDIA GPU + driver on the host
* Docker & NVIDIA Container Toolkit (`nvidia-ctk`) configured
* An NGC API key (to pull images & download model assets on first run)

```bash
# one-time: login to nvcr.io using your NGC API key
export NGC_API_KEY=YOUR_NGC_KEY
echo "$NGC_API_KEY" | docker login nvcr.io --username '$oauthtoken' --password-stdin
```

---

## 1) Choose a NIM image

Pick the model image you want (example below uses **Llama 3 8B Instruct**):

```
IMAGE=nvcr.io/nim/meta/llama3-8b-instruct:latest
MODEL_ID=meta/llama3-8b-instruct   # used by the API
```

> You don’t *need* a Dockerfile to run NIM—Compose can use the image directly.
> If you want a wrapper image to set defaults, see **Optional: Dockerfile** below.

---

## 2) docker-compose.yml

Create `docker-compose.yml` at your project root:

```yaml
version: "3.8"
services:
  nim:
    image: ${IMAGE}
    container_name: nim
    ports:
      - "8000:8000"
    environment:
      NGC_API_KEY: ${NGC_API_KEY}
    shm_size: "16g"
    gpus: all                # requires recent Docker Compose
    user: "${UID:-1000}"
    volumes:
      - ${HOME}/.cache/nim:/opt/nim/.cache
```

Create a `.env` next to it:

```
NGC_API_KEY=YOUR_NGC_KEY
IMAGE=nvcr.io/nim/meta/llama3-8b-instruct:latest
UID=1000
```

Bring it up:

```bash
docker compose up -d
```

Sanity check:

```bash
curl -s http://localhost:8000/v1/models | jq
# should list: "id": "meta/llama3-8b-instruct"
```

---

## 3) pydantic-ai client (Python)

Create a minimal client that talks to the local NIM using the OpenAI protocol.

### 3.1 Install

```bash
python -m venv .venv && source .venv/bin/activate
pip install "pydantic-ai-slim[openai]" openai
```

### 3.2 `app.py`

```python
from pydantic_ai import Agent
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from openai import OpenAI

# NIM exposes an OpenAI-compatible API at /v1
client = OpenAI(
    api_key="dummy",                      # local NIM doesn't enforce this
    base_url="http://localhost:8000/v1",  # NIM endpoint from docker-compose
)

model = OpenAIChatModel(
    "meta/llama3-8b-instruct",            # must match what /v1/models returns
    provider=OpenAIProvider(openai_client=client),
)

agent = Agent(model=model, system_prompt="Be concise and helpful.")
res = agent.run_sync("Give me 3 quick facts about Bogotá.")
print(res.output)
```

Run it:

```bash
python app.py
```

---

## 4) Optional: Dockerfile (wrapper around the NIM image)

If you want to bake defaults (labels, env, non-root user), add **Dockerfile.nim**:

```dockerfile
# Dockerfile.nim
FROM nvcr.io/nim/meta/llama3-8b-instruct:latest
# Example: set default envs (override-able at runtime)
ENV NIM_LOG_LEVEL=INFO
# no CMD change; base image already starts the server
```

Then in `docker-compose.yml`, swap to:

```yaml
  nim:
    build:
      context: .
      dockerfile: Dockerfile.nim
    # ... (keep the rest identical)
```

---

## 5) Notes & tips

* **GPU access:** if the container can’t see your GPU, recheck NVIDIA Container Toolkit install & restart Docker.
* **Cache permissions:** mounting `~/.cache/nim` and setting `user: ${UID}` prevents permission issues when models download.
* **Params:** pass OpenAI-style params (e.g., `max_tokens`, `temperature`) in pydantic-ai via `OpenAIChatModelSettings` or by configuring your `Agent`.

Example with generation settings:

```python
from pydantic_ai.models.openai import OpenAIChatModelSettings
settings = OpenAIChatModelSettings(temperature=0.2, max_tokens=256)
agent = Agent(model=model, model_settings=settings)
```

---

## 6) Quick API smoke tests

```bash
# list models
curl -s http://localhost:8000/v1/models | jq

# chat completion
curl -s -X POST http://localhost:8000/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{
    "model":"meta/llama3-8b-instruct",
    "messages":[{"role":"user","content":"Say hi in one sentence."}],
    "max_tokens":32
  }' | jq
```

---

## 7) Repo layout (suggested)

```
.
├─ docker-compose.yml
├─ .env
├─ Dockerfile.nim        # optional wrapper
├─ app.py                # pydantic-ai client
└─ README.md
```

That’s it—spin up NIM with Compose, point pydantic-ai’s OpenAI provider at `http://localhost:8000/v1`, and you’re good to go.
