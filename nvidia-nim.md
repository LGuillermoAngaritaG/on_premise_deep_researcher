# NVIDIA NIM as the model

You need an NVIDIA GPU with its driver, Docker with the NVIDIA Container Toolkit, and an NGC API key to download the model once.

```bash
echo "$NGC_API_KEY" | docker login nvcr.io --username '$oauthtoken' --password-stdin

docker run -d --name nim --gpus all --shm-size 16g -p 127.0.0.1:8000:8000 \
  -e NGC_API_KEY -v "$HOME/.cache/nim:/opt/nim/.cache" -u "$(id -u)" \
  nvcr.io/nim/meta/llama3-8b-instruct:latest
```

Check that it answers:

```bash
curl -s http://localhost:8000/v1/models
```

Then start `uv run deep-researcher`. Port 8000 is one of the places where it looks for a model. On another computer, give
`http://that-computer:8000` in Settings.

- The container cannot see the GPU: check the NVIDIA Container Toolkit and start Docker again.
- Permission errors in the cache: keep the `-u "$(id -u)"` part.
