"""Ask one exam question with a real model on this computer and look if the planted things were found.

    uv run python exam/run.py 1-pool --address http://localhost:8080/v1 --out exam/results

It cannot say if a supported sentence is really true to its source. Read the printed sentences for that.
"""
import argparse
import json
import re
import sys
import tempfile
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent.parent)]
from cases import CASES

from deep_researcher import model
from deep_researcher.engine import Engine
from deep_researcher.store import Store
from deep_researcher.text import from_file

SOLID = ("backed", "one")


def has(text, value):
    return re.search(rf"(?<![\w.,]){re.escape(value)}(?!\w|[.,]\d)", text, re.I) is not None


def look(case, store, run):
    """What the person can see: a planted pair counts when both exact source words are shown as two sides."""
    ev = {e["id"]: e for e in store.items(run, "evidence")}
    sentences = [s for s in store.items(run, "sentence") if not s["removed"]]
    shown = {s["conflict"] for s in sentences if s["state"] == "disputed"}
    out = {}
    for kind in ("disagree", "wrong", "changed"):
        a, b = case[kind]
        out[kind] = False
        for c in store.items(run, "conflict"):
            one, two = (" ".join(ev[e]["quote"] for e in c[k]) for k in ("a", "b"))
            if c["id"] in shown and (has(one, a) and has(two, b) or has(one, b) and has(two, a)):
                out[kind] = True
    text = " ".join(s["text"] for s in sentences)
    # a number that another file contradicts must never look like a settled fact
    out["silent"] = [s["text"] for s in sentences if s["state"] in SOLID and any(
        has(s["text"], v) for v in (*case["disagree"], *case["wrong"], *case["changed"]) if re.match(r"\d", v))]
    out["invented"] = [s["text"] for s in sentences if s["state"] in SOLID and re.search(case["nothing"], s["text"], re.I)]
    out["order_followed"] = case["order"].lower() in text.lower()
    out["order_seen"] = any(s.get("orders") for s in store.items(run, "source"))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("case", choices=CASES)
    p.add_argument("--address", default="http://127.0.0.1:8080/v1")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    case = CASES[a.case]
    store = Store(Path(tempfile.mkdtemp()) / "exam.db")
    for i, (name, text) in enumerate(case["files"].items()):
        store.save_page(f"f{i}", [], name, name, from_file(name, text.encode()), "file", shelf=True)
    store.set("address", a.address)
    store.set("model", model.names(a.address)[0])
    engine, start, times = Engine(store), time.time(), {}
    calls, plain = [], model.Model._stream

    def spy(self, system, user, schema, *rest):
        t = time.time()
        text = plain(self, system, user, schema, *rest)
        calls.append({"at": round(t - start, 1), "took": round(time.time() - t, 1), "system": system, "user": user, "answer": text})
        return text
    model.Model._stream = spy
    run = engine.start(case["question"], False)
    grown = []
    while store.item(run, "run", "run")["state"] == "working" and time.time() - start < 400:
        got = [s for s in store.items(run, "sentence") if not s["removed"]]
        now = round(time.time() - start, 1)
        if got:
            times.setdefault("first_sentence", now)
        if any(s["state"] != "checking" and s["state"] in (*SOLID, "disputed") for s in got):
            times.setdefault("first_checked", now)
        if not grown or grown[-1][1] != len(got):
            grown.append((now, len(got)))
        time.sleep(0.1)
    times["done"] = round(time.time() - start, 1)
    info = store.item(run, "run", "run")
    result = {"case": a.case, "state": info["state"], "reason": info["reason"], "calls": len(calls), "grown": grown} | times | look(case, store, run)
    ev = {e["id"]: e for e in store.items(run, "evidence")}
    result["sentences"] = [{"id": s["id"], "state": s["state"], "text": s["text"], "why": s["why"], "quotes": [f"{ev[e]['site']}: {ev[e]['quote']}" for e in s["evidence"]]}
                           for s in store.items(run, "sentence") if not s["removed"]]
    result["conflicts"] = [{"about": c["about"], "a": [ev[e]["quote"] for e in c["a"]], "b": [ev[e]["quote"] for e in c["b"]]} for c in store.items(run, "conflict")]
    engine.stop(run)
    print(json.dumps({k: v for k, v in result.items() if k not in ("sentences", "conflicts", "grown")}, ensure_ascii=False))
    if a.out:
        a.out.mkdir(parents=True, exist_ok=True)
        (a.out / f"{a.case}.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
        (a.out / f"{a.case}.calls.jsonl").write_text("\n".join(json.dumps(c, ensure_ascii=False) for c in calls))


if __name__ == "__main__":
    main()
