"""Talks to any model server that speaks the usual OpenAI style."""
import heapq
import http.client
import ipaddress
import json
import os
import re
import shutil
import socket
import ssl
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

USUAL = ["http://127.0.0.1:11434/v1", "http://127.0.0.1:1234/v1", "http://127.0.0.1:9931/v1", "http://127.0.0.1:8080/v1",
         "http://127.0.0.1:8000/v1"]
AT_ONCE = 4


class NoModel(Exception):
    """No answer from the model server. The run waits, nothing is lost."""


class BadAnswer(Exception):
    """The model answered, but not in a form that can be used."""


class Stopped(Exception):
    pass


def tidy_address(address: str) -> str:
    address = address.strip().rstrip("/")
    if not address:
        return ""
    if "://" not in address:
        address = "http://" + address
    address = address.removesuffix("/chat/completions")
    return address if urlsplit(address).path.strip("/") else address + "/v1"


def where(address: str) -> str:
    """'here' for this computer, 'network' for a private address, 'outside' for anything else."""
    host = urlsplit(address).hostname or ""
    try:
        ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in socket.getaddrinfo(host, None)]
    except (OSError, UnicodeError):
        return "outside"
    if ips and all(i.is_loopback for i in ips):
        return "here"
    return "network" if ips and all(i.is_private for i in ips) else "outside"


def _open(address: str, path: str, body: dict | None, timeout: float):
    p = urlsplit(address)
    if p.scheme == "https":
        conn = http.client.HTTPSConnection(p.hostname, p.port, timeout=timeout, context=ssl.create_default_context())
    else:
        conn = http.client.HTTPConnection(p.hostname, p.port, timeout=timeout)
    headers = {"Content-Type": "application/json"}
    if key := os.environ.get("DEEP_RESEARCHER_API_KEY"):
        headers["Authorization"] = f"Bearer {key}"
    try:
        conn.request("POST" if body else "GET", p.path + path, json.dumps(body) if body else None, headers)
        return conn, conn.getresponse()
    except (OSError, http.client.HTTPException):
        conn.close()
        raise NoModel(f"The model at {address} does not answer.") from None


def names(address: str, timeout: float = 1.5) -> list[str]:
    conn, r = _open(address, "/models", None, timeout)
    try:
        if r.status == 401:
            raise NoModel("This server wants a key. Start the program with DEEP_RESEARCHER_API_KEY set.")
        found = [m["id"] for m in json.loads(r.read())["data"]] if r.status == 200 else []
    except (OSError, ValueError, KeyError, TypeError):
        found = []
    finally:
        conn.close()
    if not found:
        raise NoModel(f"There is no model ready at {address}.")
    return [n for n in found if "embed" not in n.lower()] or found


def discover() -> tuple[str, list[str]] | None:
    """Look for a model server on this computer, at the usual places."""
    for address in USUAL:
        try:
            return address, names(address, 0.4)
        except NoModel:
            pass
    return None


def download_size(command: str) -> float:
    """In GB, as the two download servers say it on 24 December 2026."""
    return 3.3 if "ollama" in command else 3.0


def one_command() -> str:
    """The shortest way from no model to a model, for this computer. The model is one download."""
    serve = "llama-server -hf ggml-org/Qwen3.5-4B-GGUF:Q4_K_M --no-mmproj -np 4 -c 32768"
    if shutil.which("ollama"):
        return "ollama pull qwen3.5:4b"
    if shutil.which("llama-server"):
        return serve
    if shutil.which("brew"):
        return "brew install llama.cpp && " + serve
    if sys.platform == "win32":
        return "irm https://ollama.com/install.ps1 | iex; ollama pull qwen3.5:4b"
    return "curl -fsSL https://ollama.com/install.sh | sh && ollama pull qwen3.5:4b"


def arriving() -> dict | None:
    """The model that is being downloaded now by llama.cpp or Ollama: how much is here, and if it still grows.

    Only the size of their unfinished files is looked at."""
    home, env = Path.home(), os.environ.get
    places = [env("OLLAMA_MODELS") and Path(env("OLLAMA_MODELS")) / "blobs", home / ".ollama/models/blobs", env("LLAMA_CACHE"), home / "Library/Caches/llama.cpp", home / ".cache/llama.cpp",
              env("HF_HUB_CACHE"), env("HF_HOME") and Path(env("HF_HOME")) / "hub", home / ".cache/huggingface/hub"]
    found = {}
    for place in {Path(p) for p in places if p}:
        for name in ("*-partial", "*.downloadInProgress", "*/blobs/*.downloadInProgress", "*/blobs/*.incomplete"):
            for f in place.glob(name):
                try:
                    s = f.stat()
                except OSError:  # it was finished in this moment
                    continue
                size = s.st_blocks * 512 if hasattr(s, "st_blocks") else s.st_size  # Ollama makes the file full size at the start
                if time.time() - s.st_mtime < 3600 and size > 1_000_000:
                    found[f] = (size, s.st_mtime)
    if not found:
        return None
    size, moved = max(found.values(), key=lambda x: x[1])
    return {"gb": round(size / 1e9, 2), "moving": time.time() - moved < 20}


def finished_objects(text: str) -> list[dict]:
    """The complete objects of the first list in a JSON text that may still be growing."""
    at = text.find("[")
    out = []
    while at >= 0:
        start = text.find("{", at + 1)
        if start < 0 or "]" in text[at + 1:start]:
            break
        try:
            obj, end = json.JSONDecoder().raw_decode(text, start)
        except ValueError:
            break
        out.append(obj)
        at = end - 1
    return out


def parse(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)
    for m in re.finditer(r"\{", text):
        try:
            found = json.JSONDecoder().raw_decode(text, m.start())[0]
        except ValueError:
            continue
        if isinstance(found, dict):
            return found
    raise BadAnswer("The model's answer was not in the form it was asked for.")


class Gate:
    """Lets a few requests through at once. When it is full, what the person waits for goes first."""

    def __init__(self, places: int):
        self.free, self.line, self.n = places, [], 0
        self.moved = threading.Condition()

    def __call__(self, rank: int):
        return _Place(self, rank)


class _Place:
    def __init__(self, gate: Gate, rank: int):
        self.gate, self.rank = gate, rank

    def __enter__(self):
        g = self.gate
        with g.moved:
            g.n += 1
            me = (self.rank, g.n)
            heapq.heappush(g.line, me)
            while not g.free or g.line[0] != me:
                g.moved.wait()
            heapq.heappop(g.line)
            g.free -= 1
            g.moved.notify_all()

    def __exit__(self, *_):
        with self.gate.moved:
            self.gate.free += 1
            self.gate.moved.notify_all()


FIRST = {"first": 0, "plan": 0, "write": 1, "answer": 1, "check": 2}  # comparing sources comes after these


class Model:
    def __init__(self, address: str, name: str, timeout: float = 600):
        self.address, self.name, self.timeout = address, name, timeout
        self.gate = Gate(AT_ONCE)
        self.extras = 2  # goes down when the server refuses the extra settings

    def ask(self, task: tuple, system: str, user: str, schema: dict, on_object=None, stop=lambda: False) -> dict:
        """One question, answered in the shape of `schema`. `task` is only for the recorded example."""
        for attempt in range(2):
            with self.gate(FIRST.get(task[0], 3)):
                if stop():
                    raise Stopped
                text = self._stream(system, user, schema, on_object, stop)
            try:
                return parse(text)
            except BadAnswer:
                if attempt:
                    raise

    def _stream(self, system, user, schema, on_object, stop) -> str:
        body = {"model": self.name, "stream": True, "temperature": 0.1, "max_tokens": 1500,
                "messages": [{"role": "system", "content": system + "\nAnswer with JSON only, in this shape: "
                              + json.dumps(schema)}, {"role": "user", "content": user}]}
        extras = self.extras
        if extras == 2:
            body |= {"reasoning_effort": "none"}  # Ollama wants it this way, llama.cpp and vLLM the way below
        if extras:
            body |= {"response_format": {"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": schema}},
                     "chat_template_kwargs": {"enable_thinking": False}}
        conn, r = _open(self.address, "/chat/completions", body, self.timeout)
        try:
            if r.status in (400, 422) and extras:
                self.extras = min(self.extras, extras - 1)
                conn.close()
                return self._stream(system, user, schema, on_object, stop)
            if r.status != 200:
                detail = r.read(300).decode("utf-8", "replace")
                raise NoModel(f"The model server answered {r.status}: {detail}")
            if "event-stream" not in r.headers.get("Content-Type", ""):
                return json.loads(r.read())["choices"][0]["message"]["content"] or ""
            text, seen = "", 0
            for raw in r:
                if stop():
                    raise Stopped
                if not raw.startswith(b"data:"):
                    continue
                data = raw[5:].strip()
                if data == b"[DONE]":
                    break
                event = json.loads(data)
                if "error" in event:
                    raise NoModel(f"The model server stopped: {event['error']}")
                piece = ((event.get("choices") or [{}])[0].get("delta") or {}).get("content") or ""
                text += piece
                if on_object and "}" in piece:
                    ready = finished_objects(re.sub(r"<think>.*?(</think>|$)", "", text, flags=re.S))
                    for i in range(seen, len(ready)):
                        on_object(i, ready[i])
                    seen = max(seen, len(ready))
            return text
        except (OSError, http.client.HTTPException, ValueError, KeyError, IndexError):
            raise NoModel(f"The model at {self.address} stopped in the middle of an answer.") from None
        finally:
            conn.close()
