"""A small web server for one person on one computer."""
import gzip
import hashlib
import json
import logging
import mimetypes
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

from . import example, model, report
from .engine import Engine
from .store import Store
from .text import from_file, lines

log = logging.getLogger("deep_researcher")
UI = Path(__file__).parent / "ui"
MAX_FILE = 100_000_000
UNDO_SECONDS = 30
POLICY = ("default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; "
          "connect-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class Refused(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status


class App:
    def __init__(self, store: Store, pace: float = 1.0):
        self.store = store
        self.engine = Engine(store, example.tools(pace))
        self.closing = False

    def connect_model(self):
        """The model, or what is missing and how far its download is."""
        found = self.find_model()
        return found if found["ready"] else found | {"gb": model.download_size(found["command"]), "arriving": model.arriving()}

    def find_model(self):
        """Find a model at the saved address, or at the usual places on this computer."""
        address = self.store.get("address", "")
        try:
            if address:
                names = model.names(address)
            else:
                found = model.discover()
                if not found:
                    return {"ready": False, "address": "", "names": [], "reason": "No model was found on this computer.", "command": model.one_command()}
                address, names = found
                self.store.set("address", address)
        except model.NoModel as e:
            return {"ready": False, "address": address, "names": [], "reason": str(e), "where": model.where(address), "command": model.one_command()}
        if self.store.get("model") not in names:
            self.store.set("model", names[0])
        return {"ready": True, "address": address, "names": names, "name": self.store.get("model"), "where": model.where(address)}

    def state(self):
        return {"runs": [{k: r.get(k) for k in ("id", "question", "state", "created", "example")} | {"deck": self.deck(r["id"])}
                         for r in self.store.runs()],
                "shelf": self.store.shelf(), "web": self.store.get("web", False), "engine": self.store.get("engine", ""),
                "file": str(self.store.path), "seen": self.store.get("example_seen", False)}

    def deck(self, run):
        """The shape of a report: for each part, how every sentence stands."""
        parts = {}
        for s in sorted(self.store.items(run, "sentence"), key=lambda s: s["order"]):
            if not s["removed"]:
                parts.setdefault(s["part"], []).append([s["state"], s["legs"], "", (s.get("tried") or {}).get("result") == "holds"])
        order = {"answer": 0, "first": 1, "q": 2, "a": 3, "clash": 4}
        return [parts[p] for p in sorted(parts, key=lambda p: (order.get(p, order.get(p[0], 5)), p))]

    # what the page can ask for
    def post(self, parts: list[str], data: dict):
        match parts:
            case ["runs"]:
                question = str(data.get("question", "")).strip()[:2000]
                if len(question) < 3:
                    raise Refused(400, "Write a question first.")
                web = bool(data.get("web"))
                if not web and re.search(r"https?://\S", question):
                    raise Refused(400, "Your question has a web address in it. Turn on the web to read it, or take it out.")
                self.store.set("web", web)
                if not web and not self.store.shelf():
                    raise Refused(400, "There is nothing to read yet. Add a file, or turn on the web.")
                return {"id": self.engine.start(question, web)}
            case ["example"]:
                self.store.set("example_seen", True)
                for r in self.store.runs():
                    if r.get("example"):
                        self.engine.stop(r["id"])
                        self.store.delete_run(r["id"])
                return {"id": self.engine.start(example.QUESTION, True, example=True)}
            case ["settings"]:
                if "address" in data:
                    self.store.set("address", model.tidy_address(str(data["address"])))
                for key in ("model", "engine"):
                    if key in data:
                        self.store.set(key, str(data[key]).strip())
                return self.connect_model()
            case ["shelf", page, "remove" | "restore" as what]:
                self.store.unshelf(page, undo=what == "restore")
                return self.store.shelf()
            case ["runs", run, "restore"]:
                self.store.delete_run(run, undo=True)
                return {}
            case ["runs", run, *rest] if self.store.exists(run):
                return self.change(run, rest, data)
        raise Refused(404, "This is not here.")

    def change(self, run, rest, data):
        match rest:
            case ["go"]:
                self.engine.go(run)
            case ["stop"]:
                self.engine.stop(run)
            case ["delete"]:
                self.engine.stop(run)
                self.store.delete_run(run)
                threading.Timer(UNDO_SECONDS + 1, self.empty_bin).start()
            case ["ask"]:
                text = str(data.get("text", "")).strip()[:500]
                if len(text) < 3:
                    raise Refused(400, "Write a question first.")
                if self.store.item(run, "run", "run").get("example"):
                    raise Refused(400, "The example only has recorded answers. Ask your own question on the first page.")
                self.engine.ask_more(run, text)
            case ["questions", q, "drop" | "restore" as what] if self.store.item(run, "question", q):
                self.engine.drop(run, q, undo=what == "restore")
            case ["sentences", s, "prove"] if self.store.item(run, "sentence", s):
                self.engine.prove(run, s)
            case ["sentences", s, "back" | "fall" as what] if self.store.item(run, "sentence", s):
                self.engine.put_back(run, s, undo=what == "fall")
            case ["sentences", s, "attack"] if self.store.item(run, "sentence", s):
                if not self.store.item(run, "sentence", s).get("trying"):
                    self.engine.attack(run, s)
            case _:
                raise Refused(404, "This is not here.")
        return {}

    def empty_bin(self):
        if not self.closing:
            self.store.empty_bin(UNDO_SECONDS)

    def add_file(self, name: str, data: bytes):
        if not data:
            raise Refused(400, "This file is empty.")
        try:
            page = from_file(name, data)
        except Exception as e:
            raise Refused(400, str(e) if type(e) is ValueError else "This file could not be opened.") from None
        if len(page.text) < 20:
            raise Refused(400, "There is no text in this file.")
        self.store.save_page("f" + hashlib.sha1(data).hexdigest()[:12], [], name, name, page, "file", shelf=True)
        return self.store.shelf()


def handler(app: App, hosts: set[str]):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        server_version = "deep-researcher"
        sys_version = ""

        def log_message(self, *args):
            pass

        def guard(self):
            # Other sites open in the same browser must not reach this server.
            if self.headers.get("Host", "").lower() not in hosts:
                raise Refused(403, "This server answers only on this computer.")
            if self.command == "POST" and self.headers.get("X-Deep-Researcher") != "1":
                raise Refused(403, "This request did not come from the app.")

        def reply(self, status, body: bytes, kind: str, **headers):
            self.send_response(status)
            self.send_header("Content-Type", kind)
            if len(body) > 1000 and kind.startswith(("text/", "application/json")) and "gzip" in self.headers.get("Accept-Encoding", ""):
                body = gzip.compress(body, 5)
                self.send_header("Content-Encoding", "gzip")
            self.send_header("Content-Length", str(len(body)))
            for k, v in ({"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
                          "Content-Security-Policy": POLICY} | {k.replace("_", "-"): v for k, v in headers.items()}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def json(self, data, status=200):
            self.reply(status, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def handle_any(self, work):
            try:
                self.guard()
                work()
            except Refused as e:
                self.close_connection = True
                self.json({"reason": str(e)}, e.status)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True
            except Exception:
                log.exception("%s %s broke", self.command, self.path)
                self.close_connection = True
                self.json({"reason": "Something broke in the program. The details are in the terminal."}, 500)

        def do_GET(self):
            self.handle_any(self.get)

        def do_POST(self):
            self.handle_any(self.post)

        def body(self, limit) -> bytes:
            try:
                size = int(self.headers.get("Content-Length", ""))
            except ValueError:
                raise Refused(411, "The size is missing.") from None
            if not 0 <= size <= limit:
                raise Refused(413, "This is too big. A file can have up to 100 MB.")
            return self.rfile.read(size)

        def post(self):
            url = urlsplit(self.path)
            parts = [unquote(p) for p in url.path.strip("/").split("/")]
            if parts == ["api", "files"]:
                name = Path(parse_qs(url.query).get("name", ["file.txt"])[0]).name[:200]
                return self.json(app.add_file(name, self.body(MAX_FILE)))
            if parts[0] != "api":
                raise Refused(404, "This is not here.")
            try:
                data = json.loads(self.body(100_000) or b"{}")
            except ValueError:
                data = None
            if not isinstance(data, dict):
                raise Refused(400, "This request could not be read.")
            self.json(app.post(parts[1:], data))

        def get(self):
            url = urlsplit(self.path)
            match [unquote(p) for p in url.path.strip("/").split("/")]:
                case [""]:
                    self.page(app.state())
                case ["r", run]:
                    self.page(app.store.since(run, 0) if app.store.exists(run) else None)
                case ["ui", *rest]:
                    file = (UI / "/".join(rest)).resolve()
                    if not file.is_relative_to(UI) or not file.is_file():
                        raise Refused(404, "This is not here.")
                    kind = {".woff2": "font/woff2", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}.get(
                        file.suffix) or mimetypes.guess_type(file.name)[0] or "application/octet-stream"
                    cache = {"Cache_Control": "max-age=31536000, immutable"} if file.suffix == ".woff2" or url.query.startswith("v=") else {}
                    self.reply(200, file.read_bytes(), kind, **cache)
                case ["api", "state"]:
                    self.json(app.state())
                case ["api", "model"]:
                    self.json(app.connect_model())
                case ["api", "pages", id]:
                    page = app.store.page(id)
                    if not page:
                        raise Refused(404, "This page is no longer saved.")
                    orders = [[a.start, a.end] for a in lines(page["text"]) if a.order]
                    self.json(page | {"orders": orders})
                case ["api", "runs", run, *rest] if app.store.exists(run):
                    self.get_run(run, rest, parse_qs(url.query))
                case ["api", "runs", *_]:
                    raise Refused(404, "This report is not here. It may be deleted.")
                case _:
                    raise Refused(404, "This is not here.")

        def page(self, data):
            """The page with its first data inside, so it is complete after one answer."""
            boot = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
            page = re.sub(r"/ui/app\.(css|js)", lambda m: f"{m[0]}?v={version(m[0][4:])}", (UI / "index.html").read_text())
            page = page.replace("</body>", f'<script type="application/json" id="boot">{boot}</script>\n</body>')
            self.reply(200, page.encode(), "text/html; charset=utf-8")

        def get_run(self, run, rest, query):
            items = app.store.since(run, 0)
            question = next(i for i in items if i["kind"] == "run")["data"]["question"]
            name = re.sub(r"\W+", "-", question.lower(), flags=re.A).strip("-")[:60].strip("-") or "report"
            match rest:
                case []:
                    self.json(items)
                case ["live"]:
                    self.live(run, int(query.get("after", ["0"])[0]))
                case ["report.md"]:
                    self.reply(200, report.markdown(items).encode(), "text/markdown; charset=utf-8",
                               Content_Disposition=f'attachment; filename="{name}.md"')
                case ["report.html"]:
                    self.reply(200, report.standalone(items).encode(), "text/html; charset=utf-8",
                               Content_Disposition=f'attachment; filename="{name}.html"')
                case _:
                    raise Refused(404, "This is not here.")

        def live(self, run, after):
            """Send each change as it happens. A page that lost the connection says what it saw last."""
            after = max(after, int(self.headers.get("Last-Event-ID") or 0))
            self.close_connection = True
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            beat = time.monotonic()
            while not app.closing:
                found = app.store.wait(run, after, 5)
                if found:
                    after = found[-1]["seq"]
                    self.wfile.write(f"id: {after}\ndata: {json.dumps(found, ensure_ascii=False)}\n\n".encode())
                    self.wfile.flush()
                elif time.monotonic() - beat > 4:
                    self.wfile.write(b": still here\n\n")
                    self.wfile.flush()
                    beat = time.monotonic()
                time.sleep(0.03)  # several changes in the same moment travel together

    return Handler


def version(name: str) -> str:
    """A new address for a changed file, so the browser can keep it for good."""
    return hashlib.sha1((UI / name).read_bytes()).hexdigest()[:10]


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 64

    def handle_error(self, request, client_address):
        if not isinstance(sys.exception(), ConnectionError):  # a browser that closes a tab is not a problem
            super().handle_error(request, client_address)


def make_server(app: App, port: int) -> Server:
    server = Server(("127.0.0.1", port), BaseHTTPRequestHandler)
    port = server.server_address[1]
    server.RequestHandlerClass = handler(app, {f"{h}:{port}" for h in ("127.0.0.1", "localhost")})
    return server
