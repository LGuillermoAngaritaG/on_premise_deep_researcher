"""The report as a file: Markdown with the exact words as notes, or one web page that still works offline."""
import base64
import json
import re
from pathlib import Path
from urllib.parse import quote

URL = "/%:@!$&'()*+,;=~-._?#[]"  # everything else could end the link and begin something new
UI = Path(__file__).parent / "ui"
STATE = {"backed": "", "one": "one source", "weak": "weak", "disputed": "sources disagree", "fallen": "fallen: more sources speak against it than for it", "none": "no source",
         "checking": "not checked"}


def parts(items: list[dict]):
    by = {}
    for i in items:
        by.setdefault(i["kind"], {})[i["id"]] = i["data"] | {"id": i["id"]}
    run = by["run"]["run"]
    sentences = [s for s in by.get("sentence", {}).values() if not s.get("removed")]
    short = "answer" if any(s["part"] == "answer" for s in sentences) else "first"
    sections = [(short, "Short answer")] + [
        (q["id"], q["title"]) for q in sorted(by.get("question", {}).values(), key=lambda q: q["order"]) if not q.get("dropped")]
    sections.append(("clash", "Where the sources disagree"))
    out = [(title, sorted((s for s in sentences if s["part"] == id), key=lambda s: s["order"])) for id, title in sections]
    return run, [(t, ss) for t, ss in out if ss], by


def _md(text: str) -> str:
    text = re.sub(r"([\\`*_\[\]<>#|])", r"\\\1", text)
    return re.sub(r"(?i)(https?|ftp)(:)(?=//)|\b(www)(\.)", lambda m: f"{m[1] or m[3]}\\{m[2] or m[4]}", text)  # words of a page never become a link


def markdown(items: list[dict]) -> str:
    run, sections, by = parts(items)
    out, notes = [f"# {_md(run['question'])}", ""], []
    if run.get("example"):
        out += ["This is an example. The town, the sources and the answers are invented.", ""]
    for title, sentences in sections:
        out += [f"## {_md(title)}", ""]
        line = []
        for s in sentences:
            marks = ""
            for e in s["evidence"]:
                notes.append(e)
                marks += f"[^{len(notes)}]"
            word = STATE[s["state"]]
            if (s.get("tried") or {}).get("result") == "holds":
                word = f"{word}, " * bool(word) + "nothing found against it"
            if (s.get("tried") or {}).get("back"):
                word += ", it fell and the reader put it back"
            line.append(_md(s["text"]) + marks + (f" ({word})" if word else ""))
        out += [" ".join(line), ""]
    out += ["## Sources", ""]
    for n, e in enumerate(notes, 1):
        ev, src = by["evidence"][e], by["source"][by["evidence"][e]["source"]]
        leaf = f", page {ev['leaf']}" if ev.get("leaf") else ""
        link = f" <{quote(src['url'], safe=URL)}>" if src["url"] else ""
        said = re.sub(r"\s+", " ", ev["quote"])
        out.append(f"[^{n}]: {_md(src['title'])}, {_md(src['site'])}{leaf}: \"{_md(said)}\"{link}")
    return "\n".join(out) + "\n"


def standalone(items: list[dict]) -> str:
    """One file with the report, the source words and the same press-to-check. It asks for nothing from outside."""
    run, _, _ = parts(items)
    kept = [i for i in items if i["kind"] != "sent"]
    page = (UI / "index.html").read_text()
    css = (UI / "app.css").read_text()
    for name in ("archivo.woff2", "source-serif.woff2"):
        font = base64.b64encode((UI / "fonts" / name).read_bytes()).decode()
        css = css.replace(f"/ui/fonts/{name}", f"data:font/woff2;base64,{font}")
    data = json.dumps(kept, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    title = run["question"].replace("&", "&amp;").replace("<", "&lt;")
    page = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title}</title>", page)
    page = re.sub(r'<link rel="(?:stylesheet|preload|manifest)"[^>]*>\s*', "", page)
    page = page.replace("</head>", "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; script-src 'unsafe-inline'; "
                        "style-src 'unsafe-inline'; font-src data:; img-src data:\">\n<style>" + css + "</style></head>")
    return re.sub(r'<script [^>]*src="/ui/app.js"[^>]*></script>', lambda _: f"<script>window.REPORT={data}</script>\n<script type=\"module\">"
                  + (UI / "app.js").read_text() + "</script>", page)
