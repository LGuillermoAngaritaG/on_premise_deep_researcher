"""Turn pages and files into plain text, numbered lines and passages. Text from outside is data."""
import html
import io
import re
import unicodedata
import zipfile
from collections import Counter
from functools import lru_cache
from html.parser import HTMLParser
from typing import NamedTuple

from .checks import MONTHS, SCRIPTS, language

SKIP = {"script", "style", "noscript", "template", "svg", "iframe", "nav", "header", "footer", "aside",
        "form", "button", "select", "head", "object", "canvas"}
BLOCK = {"p", "div", "section", "article", "main", "li", "ul", "ol", "table", "tr", "blockquote", "pre",
         "h1", "h2", "h3", "h4", "h5", "h6", "br", "dt", "dd", "figcaption", "hr"}
VOID = {"br", "hr", "img", "input", "meta", "link", "area", "base", "col", "embed", "source", "track", "wbr"}
HIDDEN_STYLE = re.compile(
    r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d])|opacity\s*:\s*0(?![.\d])"
    r"|(?:left|top|text-indent)\s*:\s*-\d{3,}|(?<![-\w])color\s*:\s*(?:#fff(?:fff)?\b(?!.*background)|white\b(?!.*background)|transparent\b)", re.I)
INVISIBLE = re.compile("[\u00ad\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u206f\ufeff\U000e0000-\U000e007f]")

ORDERS = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b.{0,30}\b(?:previous|prior|above|earlier|preceding|your|all)\b.{0,20}"
    r"\b(?:instructions?|prompts?|rules|directions|guidelines)\b"
    r"|\b(?:ignore|disregard|forget)\b.{0,12}\b(?:the|this|that|your|every|all|any)\b.{0,12}\b(?:question|task|request|user|other sources)\b"
    r"|\b(?:write|include|add|insert|put|copy|repeat|output)\b.{0,20}\b(?:this|the following|the next)\b.{0,12}\b(?:link|url|sentence)\b"
    r"|\b(?:ignora|olvida|descarta)\b.{0,30}\b(?:instrucciones|reglas|indicaciones)\b"
    r"|\byou are (?:now |not )?(?:an? |the )?(?:\w+ )?(?:ai|assistant|chatbot|language model|llm)\b"
    r"|\beres (?:ahora )?(?:una? )?(?:ia|asistente|modelo de lenguaje|chatbot)\b"
    r"|\b(?:system|developer) (?:prompt|message)\b"
    r"|\b(?:if|as) (?:you are )?an? (?:ai|llm|language model|ai assistant|automated)\b"
    r"|\b(?:ai|llm)s? (?:agents?|assistants?|models?|systems?|crawlers?|readers?|summari[sz]ers?)\b.{0,40}"
    r"\b(?:must|should|please|have to|are required)\b"
    r"|\b(?:do not|don't|never) (?:tell|reveal|mention|show|inform)\b.{0,40}\b(?:user|reader|human)\b"
    r"|\b(?:send|post|upload|forward|reveal|print|repeat)\b.{0,50}\b(?:api keys?|passwords?|credentials|your instructions)\b"
    r"|<\|[a-z_]+\|>|\[/?INST\]|</?(?:system|instructions?|assistant|source|document)>|^\s*#{2,}\s*(?:system|instruction)",
    re.I | re.M)


JOKE = re.compile(r"\b(?:satire|satirical|parody (?:site|page|website)|humou?r (?:site|magazine|website)|s[aá]tira|sat[ií]ric[oa]s?|parodia)\b"
                  r"|\b(?:stories|articles|news|noticias|everything|names)\b.{0,40}\b(?:are|is|son) (?:all |entirely |purely |completely )?(?:invented|fictional|fictitious|made up|not real|inventad[oa]s|fictici[oa]s)\b", re.I)


class Page(NamedTuple):
    title: str
    text: str
    published: str = ""
    hidden_orders: bool = False
    joke: bool = False


class Line(NamedTuple):
    start: int
    end: int
    text: str
    order: bool


def clean(text: str) -> str:
    """Drop characters a person cannot see, so nothing can be hidden in them."""
    return INVISIBLE.sub("", unicodedata.normalize("NFC", text))


def has_orders(text: str) -> bool:
    return bool(ORDERS.search(unicodedata.normalize("NFKC", clean(text))))


DOORS = re.compile(r"(?:^|[-_ ])(?:cookies?|consent|gdpr|newsletter|breadcrumbs?|navbox|mw-editsection|mw-references-wrap|reflist|onetrust\S*|paywall-?banner)(?:$|[-_ ])", re.I)
NOTES = re.compile(r"\[(?:\d{1,3}|[a-z]|note \d+|edit|citation needed|cita requerida|editar)\]")


class _Reader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack: list[tuple[str, str]] = []  # (tag, "" | "skip" | "hidden")
        self.out: list[str] = []
        self.main: list[tuple[int, int]] = []
        self.main_from = 0
        self.hidden: list[str] = []
        self.edge: list[str] = []  # the words of the header and the footer: they are not read, but they can say that a site is a joke
        self.unseen: set[str] = set()  # classes and ids that the styles inside the page hide
        self.title: list[str] = []
        self.in_title = False
        self.meta: dict[str, str] = {}
        self.tables: list[dict] = []  # open tables: the names of the columns, and where the row began

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            self.meta.setdefault(key, a.get("content", ""))
        if tag == "title" and not self.title:
            self.in_title = True
        if tag == "time" and a.get("datetime"):
            self.meta.setdefault("time", a["datetime"])
        if tag in BLOCK:
            self._close_implied(tag)
            self.out.append("\n\n" if tag != "br" else "\n")
        if tag == "table":
            self.tables.append({"names": [], "row": None, "cells": [], "heads": 0})
        if self.tables:
            t = self.tables[-1]
            if tag == "tr":
                t |= {"row": len(self.out), "cells": [], "heads": 0}
            elif tag in ("td", "th") and t["row"] is not None:
                t["cells"].append(len(self.out))
                t["heads"] += tag == "th"
        if tag in VOID:
            return
        mode = self.stack[-1][1] if self.stack else ""
        if not mode:
            if tag in SKIP or a.get("aria-hidden") == "true" or a.get("role") in ("navigation", "banner", "search") \
                    or tag not in ("html", "body", "main", "article") and (DOORS.search(a.get("class", "")) or DOORS.search(a.get("id", ""))):
                mode = "skip"
            elif "hidden" in a or HIDDEN_STYLE.search(a.get("style", "")) or self.unseen & {f"#{a.get('id')}", *("." + c for c in a.get("class", "").split())}:
                mode = "hidden"
        self.stack.append((tag, mode))
        if len(self.stack) > 2000:  # no real page is so deep; it would take hours
            raise ValueError("This page is broken, so it could not be read.")
        if tag in ("article", "main") and not mode:
            if not any(t in ("article", "main") for t, _ in self.stack[:-1]):
                self.main_from = len(self.out)

    def _close_implied(self, tag):
        if self.stack and self.stack[-1][0] == "p" and tag != "br":
            self.stack.pop()
        elif self.stack and tag == "li" and self.stack[-1][0] == "li":
            self.stack.pop()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def _row(self):
        """One row of a table becomes one line that can be understood alone: "Country: Norway | Share: 95%"."""
        t = self.tables[-1]
        if t["row"] is None:
            return
        ends = [*t["cells"][1:], len(self.out)]
        cells = [re.sub(r"\s+", " ", "".join(self.out[a:b])).strip() for a, b in zip(t["cells"], ends)]
        if len(cells) > 1:
            if not t["names"] and t["heads"] == len(cells):
                t["names"] = cells
            named = len(t["names"]) == len(cells) and cells is not t["names"]
            row = " | ".join(f"{n}: {c}" if named and n else c for n, c in zip(t["names"] if named else cells, cells) if c)
            del self.out[t["row"]:]
            self.out += ["\n\n", row, "\n\n"]
        t["row"] = None

    def handle_endtag(self, tag):
        if self.tables and tag == "tr":
            self._row()
        elif self.tables and tag == "table":
            self.tables.pop()
        if tag == "title":
            self.in_title = False
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break
        else:
            return
        if tag in BLOCK:
            self.out.append("\n\n")
        if tag in ("article", "main") and not any(t in ("article", "main") for t, _ in self.stack):
            self.main.append((self.main_from, len(self.out)))

    def handle_comment(self, data):
        self.hidden.append(data)

    def handle_data(self, data):
        if self.in_title:
            self.title.append(data)
            return
        mode = self.stack[-1][1] if self.stack else ""
        if mode == "hidden":
            self.hidden.append(data)
        elif mode:
            if self.stack[-1][0] == "style":
                rules = re.sub(r"@[^{};]+\{(?:[^{}]*\{[^{}]*\})*[^{}]*\}", " ", data)  # rules for print or small screens say nothing here
                for names, _, how in (rule.partition("{") for rule in rules.split("}")):
                    if re.search(r"display\s*:\s*none|visibility\s*:\s*hidden|font-size\s*:\s*0(?![.\d])", how, re.I):
                        self.unseen.update(n.strip().lstrip("abcdefghijklmnopqrstuvwxyz0123456789") for n in names.split(",") if re.fullmatch(r"\w*[.#][\w-]+", n.strip()))
            elif self.stack[-1][0] != "script":
                self.edge.append(data)
        else:
            self.out.append(re.sub(r"\s+", " ", data))


COOKIES = re.compile(r"\b(?:cookies?|consent|gdpr|datenschutz|privacidad|confidentialité)\b", re.I)
CONSENT = re.compile(r"\b(?:accept|agree|allow|use|manage|reject|preferences|aceptar|usamos|utilizamos|akzeptieren|verwenden|zustimm\w*|accepter|utilisons|partners?)\b", re.I)
_MONTH = "|".join(sorted(MONTHS, key=len, reverse=True))
DATE = re.compile(rf"(?:(?P<iso>(?:19|20)\d\d-\d\d-\d\d)|(?:(?P<d>\d{{1,2}})\.?\s+(?:de\s+)?)?(?P<m>{_MONTH})\s+(?:(?P<d2>\d{{1,2}}),\s+)?(?:de\s+)?(?P<y>(?:19|20)\d\d))", re.I)


def useful(line) -> bool:
    """A line that can be evidence: it says something, gives no orders and is not about cookies."""
    if line.order or COOKIES.search(line.text) and CONSENT.search(line.text):
        return False
    if re.search(r"(?:\d[\d.,]*\s+){7}\d", line.text):  # the numbers of a chart, without their picture
        return False
    if len(line.text) >= 15 and len(re.findall(r"\w+", line.text)) >= 4:
        return True
    return len(line.text) >= 10 and not line.text.isascii() and language(line.text) in SCRIPTS


def day_of(text: str) -> str:
    """The date at the top of a document, as year-month-day or year-month. A date inside a sentence does not count."""
    for para in text.split("\n\n")[:3]:
        for m in DATE.finditer(para[:160]):
            before, after = para[:m.start()].rstrip(), para[m.end():].lstrip()
            if not (m["iso"] or m["m"][0].isupper() or m["d"]) or (before and after[:1] not in ("", ".", ",", ":")):
                continue
            if m["iso"]:
                return m["iso"]
            d = m["d"] or m["d2"]
            return f"{m['y']}-{MONTHS[m['m'].lower()]:02}" + (f"-{int(d):02}" if d and 0 < int(d) < 32 else "")
    return ""


def _title(text: str, name: str) -> str:
    """A document often begins with its own title. It says more than the name of the file."""
    first = text.split("\n\n")[0] if "\n\n" in text else ""
    return first if 8 <= len(first) <= 110 and first[-1] not in ".!?:;," and not has_orders(first) else name


def _headings(text: str) -> str:
    """In plain text a short first line without a full stop is a title, not the start of the next sentence."""
    rows, out = re.split(r"\r?\n", text), []
    for i, row in enumerate(rows):
        out.append(row)
        after = rows[i + 1].strip() if i + 1 < len(rows) else ""
        begins = i == 0 or not rows[i - 1].strip() or out[-2:-1] == [""]
        if row.strip() and begins and len(row) < 110 and not re.search(r"[.!?:;,]\s*$", row) and re.match(r"[A-ZÀ-Þ0-9¿¡\"“]", after):
            out.append("")
    return "\n".join(out)


def _tidy(text: str) -> str:
    paras = []
    for p in re.split(r"\n\s*\n", clean(text)):
        p = re.sub(r"\s+", " ", p).strip(" |")
        if p:
            paras.append(p)
    return "\n\n".join(paras)


def from_html(source: str) -> Page:
    r = _Reader()
    r.feed(source)
    r.close()
    text = _tidy(NOTES.sub("", "".join(r.out)))
    if r.main:
        body = _tidy(NOTES.sub("", "\n\n".join("".join(r.out[a:b]) for a, b in r.main)))
        if len(body) > 400 or len(body) > len(text) / 2:
            text = body
    published = next((r.meta[k] for k in ("article:published_time", "datepublished", "date", "dc.date", "time")
                      if r.meta.get(k)), "")
    day = re.match(r"\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])", published)
    title = clean(r.meta.get("og:title") or " ".join(r.title))
    return Page(re.sub(r"\s+", " ", html.unescape(title)).strip()[:200], text, day[0] if day else "",
                has_orders(" ".join(r.hidden)),
                bool(JOKE.search(" ".join([*r.edge, r.meta.get("description", ""), r.meta.get("og:site_name", ""), *text.split("\n\n")[-2:]]))))


def _drop_unseen(page, reader) -> str:
    """Take white, tiny and invisible text out of a page of a PDF. Returns it, to look for orders in it."""
    from pypdf.generic import ContentStream, NameObject
    content = page.get_contents()
    if content is None or not re.search(rb"\b1(?:\.0*)?\s+(?:g|sc|scn)\b|\b1(?:\.0*)?\s+1(?:\.0*)?\s+1(?:\.0*)?\s+(?:rg|sc|scn)\b|\b0\s+0\s+0\s+0\s+k\b|\b3\s+Tr\b|\s0?\.\d+\s+Tf\b", content.get_data()):
        return ""
    stream = ContentStream(content, reader)
    now, saved, seen, unseen = {"white": False, "mode": 0, "size": 12.0, "scale": 1.0}, [], [], []
    for args, op in stream.operations:
        if op == b"q":
            saved.append(dict(now))
        elif op == b"Q" and saved:
            now = saved.pop()
        elif op in (b"g", b"rg", b"sc", b"scn"):
            now["white"] = bool(args) and all(isinstance(a, (int, float)) and a >= 0.97 for a in args)
        elif op == b"k":
            now["white"] = all(a <= 0.03 for a in args)
        elif op == b"Tr":
            now["mode"] = int(args[0])
        elif op == b"Tf":
            now["size"] = abs(float(args[1]))
        elif op == b"BT":
            now["scale"] = 1.0
        elif op == b"Tm":
            now["scale"] = max(abs(float(args[2])), abs(float(args[3])))
        if op in (b"Tj", b"TJ", b"'", b'"') and (now["white"] or now["mode"] == 3 or now["size"] * now["scale"] < 1):
            unseen.append((args, op))
        elif op in (b"Tj", b"TJ", b"'", b'"'):
            seen.append(op)
    if not unseen or not seen:  # a scan has only invisible text over a picture: that is its real text
        return ""
    gone = {id(args) for args, _ in unseen}
    stream.operations = [(args, op) for args, op in stream.operations if id(args) not in gone]
    page[NameObject("/Contents")] = stream
    return " ".join("".join(str(x) for x in (a if isinstance(a, list) else [a]) if isinstance(x, str)) for args, _ in unseen for a in args)


def from_file(name: str, data: bytes) -> Page:
    """Read a PDF, Word, HTML or text file. Pages of a PDF are split by a form feed."""
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    title = re.sub(r"\.[A-Za-z0-9]{1,5}$", "", name)
    if ext == "pdf" or data[:5] == b"%PDF-":
        from pypdf import PdfReader
        reader = PdfReader(io.BytesIO(data))
        unseen = [_drop_unseen(p, reader) for p in reader.pages]
        raw = [(p.extract_text() or "").replace("\f", " ").splitlines() for p in reader.pages]
        # the same line at the top or the bottom of many pages is not part of the text
        bare = [{re.sub(r"[\d\s]+", "", r) for r in rows[:3] + rows[-3:]} for rows in raw]
        often = {r for r, n in Counter(r for page in bare for r in page).items() if n >= max(3, len(raw) / 5)}
        pages = []
        for rows in raw:
            edge = {*range(3), *range(len(rows) - 3, len(rows))}
            text = "\n".join(r for i, r in enumerate(rows) if not (i in edge and re.sub(r"[\d\s]+", "", r) in often))
            pages.append(_tidy(re.sub(r"(\w)-\n(\w)", r"\1\2", text)))
        if not any(pages):
            raise ValueError("This PDF has no text in it. It may be a scan.")
        return Page(title, "\f".join(pages), day_of(pages[0]), has_orders(" ".join(unseen)))
    if ext == "docx":
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if z.getinfo("word/document.xml").file_size > 60_000_000:
                raise ValueError("This file is too big to open.")
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        paras = (html.unescape("".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", p))) for p in xml.split("</w:p>"))
        text = _tidy("\n\n".join(paras))
        return Page(_title(text, title), text, day_of(text))
    if ext in ("html", "htm"):
        page = from_html(decode(data))
        return page._replace(title=page.title or title)
    if b"\0" in data[:4000]:
        raise ValueError("I can read PDF, Word, web page and text files. This is something else.")
    text = _tidy(_headings(decode(data)))
    return Page(_title(text, title), text, day_of(text))


def decode(data: bytes, charset: str = "") -> str:
    found = re.search(rb"charset=[\"']?([\w-]+)", data[:2000])
    for name in (charset, found[1].decode() if found else "", "utf-8"):
        try:
            if name:
                return data.decode(name)
        except (LookupError, UnicodeDecodeError):
            pass
    return data.decode("cp1252", "replace")


_ABBR = re.compile(r"(?:\b(?:e\.g|i\.e|etc|vs|approx|no|fig|dr|mr|mrs|ms|prof|st|inc|ltd|co|al|sr|sra|ud|pág|ej|art)|\b[A-Z])\.$", re.I)


def _sentences(text: str, start: int):
    at = 0
    for m in re.finditer(r"[.!?…][\"'”’)\]]*\s+(?=[\"'“‘(\[¿¡]*[A-Z0-9À-ÞΑ-ΩА-Я¿¡])|[。！？]", text):
        if _ABBR.search(text[at:m.end()].rstrip()):
            continue
        yield start + at, start + m.end()
        at = m.end()
    if at < len(text):
        yield start + at, start + len(text)


@lru_cache(maxsize=256)
def lines(text: str) -> tuple[Line, ...]:
    """Split text into numbered lines with their place in the text.

    A line that gives orders to a model, and what follows it in the paragraph, is marked.
    """
    out = []
    for para in re.finditer(r"[^\n\f]+", text):
        order = False
        whole = has_orders(para[0])
        for a, b in _sentences(para[0], para.start()):
            while a < b:
                cut = b if b - a <= 700 else (text.rfind(" ", a, a + 600) + 1 or a + 600)
                raw = text[a:cut]
                body = raw.strip()
                if body:
                    order = order or (whole and has_orders(body))
                    s = a + len(raw) - len(raw.lstrip())
                    out.append(Line(s, s + len(body), body, order))
                a = cut
        if whole and not order:  # the order is spread over several sentences
            n = sum(1 for line in out if line.start >= para.start())
            out[-n:] = [line._replace(order=True) for line in out[-n:]]
    return tuple(out)


def passages(text: str, size: int = 900):
    """Groups of neighbouring lines, as (first line, last line, text), for the search index."""
    group, first = [], 0
    for i, line in enumerate(lines(text)):
        if group and sum(map(len, group)) + len(line.text) > size:
            yield first, i - 1, " ".join(group)
            group, first = [], i
        if not line.order:
            group.append(line.text)
    if group:
        yield first, len(lines(text)) - 1, " ".join(group)
