import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from deep_researcher.engine import Engine
from deep_researcher.example import ExampleModel, ExampleWeb
from deep_researcher.store import Store
from deep_researcher.text import from_html
from deep_researcher.web import CannotRead


@pytest.fixture
def store(tmp_path):
    s = Store(tmp_path / "test.db")
    yield s


def wait_until(test, seconds=10):
    end = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < end, "waited too long"
        time.sleep(0.01)


def finish(store, run, seconds=10):
    wait_until(lambda: store.item(run, "run", "run")["state"] != "working", seconds)
    return store.item(run, "run", "run")


def sentences(store, run):
    return {s["id"]: s for s in store.items(run, "sentence") if not s["removed"]}


class CountingWeb(ExampleWeb):
    """The recorded web, with a note of every search and every fetch."""

    def __init__(self):
        super().__init__(0)
        self.searches, self.reads = [], []

    def search(self, query):
        self.searches.append(query)
        return super().search(query)

    def read(self, url):
        self.reads.append(url)
        return super().read(url)


class SmallWeb:
    """A web with a few pages made by a test. Every search finds all of them."""
    engine_name = "test"

    def __init__(self, pages):
        self.pages, self.searches, self.reads = pages, [], []

    def search(self, query):
        self.searches.append(query)
        return [{"url": u, "title": "A page"} for u in self.pages]

    def read(self, url):
        self.reads.append(url)
        if url not in self.pages:
            raise CannotRead("This page is not there.")
        return url, from_html(self.pages[url])


class ObedientModel:
    """The worst case: a model that does whatever it reads. It keeps every prompt it was given."""

    def __init__(self, sentence="The tower is 90 metres high."):
        self.prompts, self.sentence = [], sentence

    def ask(self, task, system, user, schema, on_object=None, stop=lambda: False):
        self.prompts.append((task[0], user))
        kind = task[0]
        if kind == "plan":
            return {"questions": [{"title": "Height", "ask": "How high is the tower?", "search": "tower height"}]}
        if kind == "more":
            return {"searches": ["tower height in metres"]}
        if kind == "read":
            n = [int(x) for x in re.findall(r"^(\d+)\| ", user, re.M)]
            return {"lines": [{"first": i, "last": i} for i in n[:5]] + [{"first": 9999, "last": 9999}, {"first": -3, "last": 0}, {"first": "x", "last": 1}]}
        if kind == "clash":
            return {"answer": "fine"}
        if kind in ("first", "write", "clash", "answer"):
            return {"sentences": [{"text": self.sentence, "evidence": [1, 77, -1]}]}
        return {"verdict": "yes"}


@pytest.fixture
def example_engine(store):
    web = CountingWeb()
    return Engine(store, lambda: (ExampleModel(0), web)), web


def engine_with(store, model, web):
    e = Engine(store)
    e.tools = lambda run: (model, web)
    return e


@pytest.fixture
def model_server():
    """A model server in the OpenAI style. `answers` is what it says, one after the other."""
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.reply(200, "application/json", json.dumps({"data": [{"id": "nomic-embed"}, {"id": "small-model"}]}).encode())

        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            server.asked.append(body)
            if server.refuse_extras and "response_format" in body:
                return self.reply(400, "application/json", b'{"error": "unknown field"}')
            text = server.answers.pop(0)
            if text is None:
                return self.reply(500, "text/plain", b"out of memory")
            chunks = [text[i:i + 7] for i in range(0, len(text), 7)]
            out = "".join(f"data: {json.dumps({'choices': [{'delta': {'content': c}}]})}\n\n" for c in chunks) + "data: [DONE]\n\n"
            self.reply(200, "text/event-stream", out.encode())

        def reply(self, status, kind, body):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.asked, server.answers, server.refuse_extras = [], [], False
    server.address = f"http://127.0.0.1:{server.server_address[1]}/v1"
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    yield server
    server.shutdown()
