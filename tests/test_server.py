import json
import re
import threading
import time
import urllib.error
import urllib.request

import pytest
from conftest import finish

from deep_researcher import model
from deep_researcher.server import App, make_server
from deep_researcher.store import Store


@pytest.fixture
def site(store, monkeypatch):
    monkeypatch.setattr(model, "USUAL", [])
    app = App(store, pace=0)
    server = make_server(app, 0)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"

    def call(path, data=None, headers=None):
        body = data if isinstance(data, bytes) or data is None else json.dumps(data).encode()
        r = urllib.request.Request(base + path, body, ({"X-Deep-Researcher": "1"} if body is not None else {}) | (headers or {}))
        try:
            with urllib.request.urlopen(r, timeout=10) as f:
                raw, status, head = f.read(), f.status, f.headers
        except urllib.error.HTTPError as e:
            raw, status, head = e.read(), e.code, e.headers
        return status, json.loads(raw) if "json" in head["Content-Type"] else raw.decode(), head
    call.base, call.app = base, app
    yield call
    app.closing = True
    server.shutdown()


@pytest.fixture
def done(site, store):
    run = site("/api/example", {})[1]["id"]
    finish(store, run)
    return run


def test_other_sites_cannot_use_this_server(site):
    assert site("/api/state", headers={"Host": "evil.example"})[0] == 403
    assert site("/api/example", {}, {"X-Deep-Researcher": ""})[0] == 403
    assert site("/api/state")[0] == 200


@pytest.mark.parametrize("path", ["/ui/../server.py", "/ui/%2e%2e/server.py", "/ui/..%2f..%2fpyproject.toml", "/ui/", "/nothing", "/api/runs/none", "/api/pages/none"])
def test_only_the_page_files_are_served(site, path):
    assert site(path)[0] == 404


def test_a_dead_end_says_why(site):
    status, got, _ = site("/api/runs", {"question": "How high is the tower?", "web": False})
    assert status == 400 and "Add a file, or turn on the web" in got["reason"]
    assert "Write a question" in site("/api/runs", {"question": " "})[1]["reason"]
    assert "own question" in site(f"/api/runs/{site('/api/example', {})[1]['id']}/ask", {"text": "And then?"})[1]["reason"]


def test_a_run_without_a_model_stops_with_a_reason(site, store):
    site("/api/files?name=a.txt", b"The tower is 90 metres high. That is all we know.")
    run = site("/api/runs", {"question": "How high is the tower?"})[1]["id"]
    info = finish(store, run)
    assert info["state"] == "stopped" and "No model" in info["reason"]


def test_files_on_the_shelf(site):
    assert [f["name"] for f in site("/api/files?name=..%2Fnotes.txt", b"Some long enough notes about the tower.")[1]] == ["notes.txt"]
    status, got, _ = site("/api/files?name=x.png", b"\x89PNG\0\0\0\0")
    assert status == 400 and "PDF, Word" in got["reason"]
    id = site("/api/state")[1]["shelf"][0]["id"]
    assert site(f"/api/shelf/{id}/remove", {})[1] == []
    assert len(site(f"/api/shelf/{id}/restore", {})[1]) == 1


def test_changes_arrive_live_and_a_lost_page_gets_only_what_it_missed(site, store):
    run = site("/api/example", {})[1]["id"]
    seen, last = {}, 0
    with urllib.request.urlopen(f"{site.base}/api/runs/{run}/live?after=0", timeout=10) as f:
        for raw in f:
            if raw.startswith(b"data:"):
                for i in json.loads(raw[5:]):
                    assert i["seq"] > last
                    last = i["seq"]
                    seen[i["kind"], i["id"]] = i["data"]
                if seen["run", "run"]["state"] == "done":
                    break
    assert seen == {(i["kind"], i["id"]): i["data"] for i in site(f"/api/runs/{run}")[1]}
    store.put(run, "run", "run", state="stopped")
    r = urllib.request.Request(f"{site.base}/api/runs/{run}/live?after=0", headers={"Last-Event-ID": str(last)})
    with urllib.request.urlopen(r, timeout=10) as f:
        f.readline()
        assert [i["kind"] for i in json.loads(f.readline()[5:])] == ["run"]


def test_markdown_has_the_exact_words(site, done):
    text = site(f"/api/runs/{done}/report.md")[1]
    assert "We put the full price of the project at 21.5 million euros." in text and "(sources disagree)" in text and "(no source)" in text
    used, given = set(re.findall(r"\[\^(\d+)\](?!:)", text)), set(re.findall(r"^\[\^(\d+)\]:", text, re.M))
    assert used == given and len(used) > 20


def test_the_saved_page_stands_alone_and_cannot_be_broken_by_text(site, done, store):
    store.put(done, "sentence", "q1-0", text="</script><script>alert(1)</script>")
    page = site(f"/api/runs/{done}/report.html")[1]
    assert "We put the full price of the project" in page and "<script>alert(1)" not in page
    assert "/ui/" not in page and "default-src 'none'" in page
    assert page.count("<script") == 2 and '"kind": "sent"' not in page


def test_opened_report_is_fast(site, done):
    times = []
    for _ in range(20):
        t = time.perf_counter()
        site(f"/api/runs/{done}")
        times.append(time.perf_counter() - t)
    assert sorted(times)[10] < 0.05


def test_the_page_never_puts_text_in_as_html():
    from pathlib import Path
    js = (Path(__file__).parent.parent / "deep_researcher/ui/app.js").read_text()
    assert not re.search(r"innerHTML|outerHTML|insertAdjacentHTML|document\.write|\beval\(", js)


def test_the_first_page_carries_its_data_safely(site, done, store):
    store.put(done, "run", "run", question="</script><script>alert(1)</script>")
    page = site(f"/r/{done}")[1]
    assert "alert(1)" in page and "<script>alert(1)" not in page
    assert json.loads(re.search(r'id="boot">(.*?)</script>', page)[1])
    assert 'id="boot">null<' in site("/r/none")[1]


def test_reports_of_the_first_version_come_in_once_and_stand_on_nothing(tmp_path):
    import subprocess
    import sys
    old = {"created": "2025-09-30T10:00:00", "question": "How high is the tower?",
           "report": "# The tower\n\nThe tower is **90 metres** high. It is old [1].\n\n## Details\n- Built in 1932\n\n## References\n1. https://a.example/tower"}
    file, db = tmp_path / "old.jsonl", tmp_path / "new.db"
    file.write_text(json.dumps(old) + "\n")
    cmd = [sys.executable, "-m", "deep_researcher", "import", str(file), "--file", str(db)]
    assert "brought in: 1." in subprocess.run(cmd, capture_output=True, text=True).stdout
    assert "brought in: 0." in subprocess.run(cmd, capture_output=True, text=True).stdout
    store = Store(db)
    [run] = store.runs()
    assert run["question"] == old["question"] and run["old_sources"] == ["https://a.example/tower"]
    got = store.items(run["id"], "sentence")
    assert [s["text"] for s in got] == ["The tower is 90 metres high.", "It is old.", "Built in 1932"] and {s["state"] for s in got} == {"none"}
    file.write_text("not a report")
    assert "Line 1" in subprocess.run(cmd, capture_output=True, text=True).stderr


def test_one_press_puts_a_fallen_sentence_back_and_one_lets_it_fall_again(site, done, store):
    store.put(done, "sentence", "q1-0", state="fallen", tried={"result": "fallen", "against": 2, "for": 1, "sure": True})
    for what, state in (("back", "disputed"), ("fall", "fallen")):
        assert site(f"/api/runs/{done}/sentences/q1-0/{what}", {})[0] == 200
        assert store.item(done, "sentence", "q1-0")["state"] == state
    assert site(f"/api/runs/{done}/sentences/none/back", {})[0] == 404
