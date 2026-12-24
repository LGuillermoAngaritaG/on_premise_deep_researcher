import argparse
import hashlib
import logging
import os
import sys
import tempfile
import threading
import webbrowser
from pathlib import Path

from .old import bring
from .server import App, make_server
from .store import Store

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None

PORT = 4870


def only_me(path: Path):
    """Two programs on one file would do the same run twice."""
    name = hashlib.sha1(str(path.resolve()).encode()).hexdigest()[:16]
    file = os.open(Path(tempfile.gettempdir()) / f"deep-researcher-{name}.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        if fcntl:
            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit(f"Deep Researcher is already open with {path}. Close it first, or use another --file.")
    return file


def main():
    p = argparse.ArgumentParser(prog="deep-researcher", description="Ask a hard question, get a report where every sentence can be checked.")
    p.add_argument("what", nargs="?", choices=["example", "import"], help="example: start with a complete example run, with no key, no model and no network. "
                   "import: bring in the reports of the first version (see the README)")
    p.add_argument("reports", nargs="?", help="only for import: the file with the old reports")
    p.add_argument("--file", default=os.environ.get("DEEP_RESEARCHER_FILE", "~/deep-researcher.db"), help="the one file that keeps everything (default: %(default)s)")
    p.add_argument("--port", type=int, default=PORT, help="default: %(default)s")
    p.add_argument("--no-open", action="store_true", help="do not open the browser")
    a = p.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    path = Path(a.file).expanduser()
    lock = only_me(path)  # noqa: F841  held until the program ends
    if a.what == "import":
        if not a.reports:
            sys.exit("Give the file with the old reports: deep-researcher import old-reports.jsonl")
        try:
            new, known = bring(Store(path), Path(a.reports).expanduser())
        except (OSError, ValueError) as e:
            sys.exit(str(e))
        print(f"Old reports brought in: {new}. They are in {path}." + (f" {known} were already there." if known else ""))
        return
    app = App(Store(path), float(os.environ.get("DEEP_RESEARCHER_PACE", "1")))
    try:
        server = make_server(app, a.port)
    except OSError:
        sys.exit(f"Port {a.port} is in use. Is Deep Researcher already open? Look at http://localhost:{a.port} or use --port.")
    app.store.empty_bin()
    app.engine.resume_all()
    url = f"http://localhost:{server.server_address[1]}/"
    if a.what == "example":
        url += "r/" + app.post(["example"], {})["id"]
    print(f"Deep Researcher is open at {url}\nEverything is kept in {path}\nPress Ctrl+C to close it. A run that is not finished goes on next time.", flush=True)
    if not a.no_open:
        threading.Timer(0.3, webbrowser.open, (url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    app.closing = True


if __name__ == "__main__":
    main()
