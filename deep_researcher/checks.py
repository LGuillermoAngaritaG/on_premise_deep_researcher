"""Plain checks on a report sentence. No model is asked here, so the result is the same every time."""
import math
import re
from collections import Counter
from datetime import date
from typing import NamedTuple

SMALL = {w: n for n, ws in enumerate(
    ["two dos deux zwei dois", "three tres trois drei três", "four cuatro quatre vier quatro", "five cinco cinq fünf", "six seis sechs",
     "seven siete sept sieben sete", "eight ocho huit acht oito", "nine nueve neun nove", "ten diez dix zehn dez", "eleven once onze elf",
     "twelve doce douze zwölf", "thirteen trece", "fourteen catorce", "fifteen quince", "sixteen dieciséis", "seventeen diecisiete",
     "eighteen dieciocho", "nineteen diecinueve", "twenty veinte"], 2) for w in ws.split()}
SMALL.pop("once")  # an English word too
SMALL |= {"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
MONTHS = {w: n for n, ws in enumerate(
    ["january enero janvier januar janeiro gennaio", "february febrero février februar fevereiro febbraio", "march marzo mars märz março",
     "april abril avril aprile", "may mayo mai maio maggio", "june junio juin juni junho giugno", "july julio juillet juli julho luglio",
     "august agosto août", "september septiembre septembre setembro settembre", "october octubre octobre oktober outubro ottobre",
     "november noviembre novembre novembro", "december diciembre décembre dezember dezembro dicembre"], 1) for w in ws.split()}
SCALE = {"thousand": 1e3, "mil": 1e3, "k": 1e3, "million": 1e6, "millions": 1e6, "millones": 1e6, "millón": 1e6,
         "m": 1e6, "billion": 1e9, "billions": 1e9, "bn": 1e9}
STOP = {
    "en": "the of and to in is are was that for with on as by it from be this would which not has have",
    "es": "el la los las de y que en un una es por con para del se al como más fue su sus son no",
    "fr": "le la les des et est une dans pour que qui par sur avec au du ce sont pas",
    "de": "der die das und ist ein eine nicht mit für von zu den im auf dem sich des wird",
    "pt": "o os as de e que em um uma é por com para do da não no na ao são",
    "it": "il lo gli di e che un una è per con del della non sono nel al dei",
}
STOP = {k: set(v.split()) for k, v in STOP.items()}
ALL_STOP = set().union(*STOP.values())


def words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+", text.lower())


SCRIPTS = {"cjk": "\u3040-\u30ff\u3400-\u9fff", "hangul": "\uac00-\ud7af", "cyrillic": "\u0400-\u04ff", "arabic": "\u0600-\u06ff",
           "greek": "\u0370-\u03ff", "hebrew": "\u0590-\u05ff", "devanagari": "\u0900-\u097f", "thai": "\u0e00-\u0e7f"}


def language(text: str) -> str:
    """The language, or the script for writing that is not Latin, or nothing when it is not clear."""
    letters = len(re.findall(r"[^\W\d_]", text)) or 1
    for name, chars in SCRIPTS.items():
        if len(re.findall(f"[{chars}]", text)) / letters > 0.4:
            return name
    found = words(text)
    score = {k: sum(w in v for w in found) for k, v in STOP.items()}
    best = max(score, key=score.get)
    return best if score[best] >= 2 else ""


def _readings(token: str) -> set[float]:
    """1,200 can be 1200 or 1.2: people write numbers in both ways."""
    out = set()
    if re.fullmatch(r"\d{1,3}([.,]\d{3})+", token):
        out.add(float(re.sub(r"[.,]", "", token)))
    if len(re.findall(r"[.,]", token)) <= 1:
        out.add(float(token.replace(",", ".")))
    if not out:
        head, _, tail = token.rpartition("," if token.rfind(",") > token.rfind(".") else ".")
        out.add(float(re.sub(r"[.,]", "", head) + "." + tail))
    return out


def numbers(text: str) -> dict[str, set[float]]:
    out = {}
    for m in re.finditer(r"\d+(?:[.,\u00a0\u202f]\d+)*", text):
        readings = _readings(re.sub(r"[\u00a0\u202f]", ",", m[0]))
        after = re.match(r"\s*([^\W\d_]+)", text[m.end():])
        scale = SCALE.get(after[1].lower()) if after else None
        if scale:
            readings |= {round(r * scale, 6) for r in readings}
        out.setdefault(m[0], set()).update(readings)
    for w in words(text):
        if w in SMALL:
            out.setdefault(w, set()).add(float(SMALL[w]))
    return out


def months(text: str) -> dict[str, str]:
    """Names of months, in any of the languages. `may` and `march` count only with a capital letter."""
    found = {w: f"month {MONTHS[w.lower()]}" for w in re.findall(r"[^\W\d_]+", text)
             if w.lower() in MONTHS and not (w in ("may", "march", "mars"))}
    return found | {m[0]: f"month {int(m[1])}" for m in re.finditer(r"\b\d{4}-(\d\d)\b", text)}


def facts(text: str) -> set:
    """Everything in a text that can be right or wrong by itself: numbers and months."""
    return set().union(*numbers(text).values(), months(text).values())


def missing_numbers(sentence: str, quotes: list[str]) -> list[str]:
    have = facts("\n".join(quotes))
    return ([n for n, readings in numbers(sentence).items() if not readings & have]
            + [w for w, month in months(sentence).items() if month not in have])


def missing_names(sentence: str, known: str) -> list[str]:
    """Names in the sentence that are nowhere in the known text. German writes every noun like a name, so it is left out."""
    if language(sentence) == "de":
        return []
    have = {w[:5].replace("y", "i") for w in words(known)}  # Tokio is Tokyo
    names = re.findall(r"(?<=[\w,;:] )[\"'“‘(]?([A-ZÀ-Þ][^\W\d_]{2,})", sentence)
    return [n for n in dict.fromkeys(names) if n.lower()[:5].replace("y", "i") not in have and n.lower() not in MONTHS]


def _stems(text: str) -> set[str]:
    pairs_of = {run[i:i + 2] for run in re.findall(f"[{SCRIPTS['cjk']}]{{2,}}", text) for i in range(len(run) - 1)}  # no spaces there
    return pairs_of | {(w[:-1] if w.endswith("s") and len(w) > 3 else w)[:5] for w in words(text) if len(w) > 2 and w not in ALL_STOP}


def overlap(sentence: str, quotes: list[str]) -> float:
    want = _stems(sentence)
    return len(want & _stems(" ".join(quotes))) / len(want) if want else 1.0


def shared(a: str, b: str) -> int:
    return len(_stems(a) & _stems(b))


def _weights(stems: list[set[str]]) -> dict[str, float]:
    """A word that is in every line says little, a rare one says much."""
    n = Counter(w for ws in stems for w in ws)
    return {w: math.log(1 + len(stems) / k) for w, k in n.items()}


MONEY = re.compile(r"\b(?:cost|price|pay|paid|cheap|expensive|fee|budget|euro|dollar|pound|worth|precio|coste|cuesta|costar|pagar|barat|car[oa]\b|prix|coût|preis|kosten)|[$€£]", re.I)


def rank(want: str, texts: dict[int, str]) -> dict[int, float]:
    """How well each line fits the wanted words. Its neighbours get a little of it: they often explain it."""
    stems = {i: _stems(t) for i, t in texts.items()}
    weight, wanted, money = _weights(list(stems.values())), _stems(want), bool(MONEY.search(want))
    own = {i: sum(weight[w] for w in ws & wanted) + (1.5 if money and MONEY.search(texts[i]) else 0) for i, ws in stems.items()}
    fit = {i: (v + 0.35 * own.get(i - 1, 0) + 0.2 * own.get(i + 1, 0)) * (1.2 if facts(texts[i]) else 1) for i, v in own.items()}
    least = 0.05 if len(texts) <= 12 and any(own.values()) else 0  # a short page that fits is given whole when there is room
    return {i: v + least for i, v in fit.items() if v + least > 0}


def measures(text: str) -> dict[str, set]:
    """What is counted or measured in a text, with its values: "14.2 million euros" gives euro: 14.2 million."""
    out: dict[str, set] = {}
    small = "|".join(sorted(SMALL, key=len, reverse=True))
    for m in re.finditer(rf"(?P<n>\d+(?:[.,\u00a0\u202f]\d+)*|\b(?:{small})\b)\s*(?P<unit>%|(?:[^\W\d_]+\s+)?[^\W\d_]+)?", text, re.I):
        unit = [w for w in words(m["unit"] or "") if w not in SCALE and w not in ALL_STOP]
        value = frozenset(facts(m[0]))
        if re.fullmatch(r"(?:19|20)\d\d", m["n"]):
            out.setdefault("a year", set()).add(value)
        elif m["unit"] == "%":
            out.setdefault("perce", set()).add(value)
        for w in unit:
            out.setdefault((w[:-1] if w.endswith("s") else w)[:5], set()).add(value)
    for month in months(text).values():
        out.setdefault("a month", set()).add(frozenset([month]))
    return out


NOT = re.compile(r"\b(?:not|no|never|none|without|nobody|cannot|nunca|sin|ningún|ninguna|nicht|kein|keine|pas|jamais|não|non)\b|n't\b", re.I)


def pairs(pool: list[tuple[str, str]], want: str) -> list[tuple[int, int]]:
    """Pairs of lines from two pages, given as (page, text), that share their subject but may not say the same. Best first."""
    stems = [_stems(t) for _, t in pool]
    weight, wanted = _weights(stems), _stems(want)
    size = [math.sqrt(sum(weight[w] ** 2 for w in ws)) or 1 for ws in stems]
    told, negative = [measures(t) for _, t in pool], [bool(NOT.search(t)) for _, t in pool]
    found = []
    for a in range(len(pool)):
        for b in range(a + 1, len(pool)):
            shared = stems[a] & stems[b]
            if pool[a][0] == pool[b][0] or len(shared) < 2 or pool[a][1] == pool[b][1]:
                continue
            alike = sum(weight[w] ** 2 for w in shared) / (size[a] * size[b])
            other = any(not told[a][u] & told[b][u] for u in told[a].keys() & told[b].keys())  # same thing measured, other value
            score = alike * (1 if other else 0.7 if negative[a] != negative[b] else 0.35) * (1.2 if shared & wanted else 1)
            if score > 0.08:
                found.append((score, a, b))
    out, used = [], Counter()
    for _, a, b in sorted(found, reverse=True):
        if used[a] < 3 and used[b] < 3:
            used.update((a, b))
            out.append((a, b))
    return out


def _values(says: tuple[str, str] | list[str]) -> tuple[set, set]:
    a, b = facts(says[0]), facts(says[1])
    return a - b, b - a


REASON = re.compile(r"\b(?:because|therefore|due to|thanks to|so that|which means|porque|debido|por eso|gracias a|weil|deshalb|parce que|donc|perché|portanto)\b", re.I)


AS = r"|, (?:as|since) (?:the|a|an|its?|they|their|there|this|these|no)\b|\bya que\b|\bpuesto que\b"  # "as" gives a reason only after a comma
GIVES_REASON = re.compile(r"\b(?:because(?! of\b)|therefore|so that|which means|porque|por eso|weil|deshalb|parce que|perché|porque)\b" + AS, re.I)
ONLY = re.compile(r"\bonly (?:if|when)\b|\bunless\b|\b(?:solo|sólo|solamente) (?:si|cuando)\b|\bnur wenn\b|\bseulement si\b", re.I)
SPEAKER = re.compile(r"^(?:[^\W\d_]+, )?(?P<who>[^,.;:]{3,60}?)\s+(?:also |further |even )?(?:says?|said|states?|stated|reports?|reported|claims?|claimed|argues?|argued|notes?|noted|"
                     r"thinks?|believes?|warns?|warned|confirms?|confirmed|dicen?|afirman?|señalan?|sostienen?|creen?|advierten?)\b", re.I)
CAUSE = re.compile(REASON.pattern + r"|\b(?:reason|factor|motivo|raz[oó]n)|\b(?:depend|caus|influ|result|provoc)\w*|\blead" + AS + r"|\bsince\b|, so\b", re.I)  # other ways to give one
ANYBODY = set("source other anothe one some many several most study report article evidence document text author evaluation survey fuente otro otra algun vario informe estudio documento texto autor".split())


def wrong_speaker(sentence: str, known: str) -> str:
    """Who says it, when the sentence names somebody that is nowhere in the sources."""
    m = SPEAKER.match(sentence)
    if not m or _stems(m["who"]) <= _stems(known) | {w[:5] for w in ANYBODY}:
        return ""
    return m["who"]


def fitting(sentence: str, evidence: list[dict]) -> list[dict]:
    """The model sometimes points at one line too many. A line that shares no word and no number with the sentence is left out."""
    ours = language(sentence)
    keep = [e for e in evidence if not ours or language(e["quote"]) not in ("", ours) or _stems(sentence) & _stems(e["quote"]) or facts(sentence) & facts(e["quote"])]
    return keep or evidence


def accused(sentence: str, known: str) -> str:
    """The model says that a part of the sentence is not in the source. When every word of it is there, the model is wrong."""
    said, there = ([w[:5] for w in re.findall(r"\d+(?:[.,]\d+)*|[^\W\d_]+", x.lower()) if w not in ALL_STOP] for x in (sentence, known))
    rest = iter(there)
    if not all(w in rest for w in said):  # the same words in another order can say another thing
        return "partly"
    if missing_numbers(sentence, [known]) or _stems(sentence) - _stems(known) or bool(NOT.search(sentence)) != bool(NOT.search(known)) \
            or REASON.search(sentence) and not REASON.search(known):
        return "partly"
    return "yes"


def said(says: str, line: str, about: str = "") -> str:
    """The value in the words of the line: "1,200" becomes "1,200 books per hour"."""
    says = says.strip(" .\"'“”")
    if re.fullmatch(r"[\d.,]+", says):
        full = re.search(rf"(?<![\d.,]){re.escape(says)}(?!\d)(?:\s*%|(?:\s+(?:{'|'.join(SCALE)})\b)?(?:\s+(?:de\s+)?[^\W\d_]+)?(?:\s+(?:per|a|por|al|pro|par)\s+[^\W\d_]+)?)?", line)
        if full:
            end = re.sub(r"\s+(?:" + "|".join(sorted(ALL_STOP, key=len, reverse=True)) + r")$", "", full[0])
            more = re.match(r"\s+[^\W\d_]+", line[line.index(end) + len(end):])  # "4,600 bee" needs its "colonies"
            return end + more[0] if more and _stems(more[0]) and _stems(more[0]) <= _stems(about) else end
    return says


YEAR = re.compile(r"\s*(?:19|20)\d\d\s*")
WITHOUT = re.compile(r"\b(?:without|excluding|except|original(?:ly)?|sin|excluyendo|ohne|sans)\b", re.I)  # another thing is measured


KIND = {u: k for k, us in {"length": "metres kilometres centimetres feet miles inches", "weight": "kilograms grams tonnes", "money": "euros dollars pounds", "share": "percent points",
                            "time": "seconds minutes hours days weeks months years", "volume": "litres gallons", "power": "kilowatts megawatts gigawatts"}.items() for u in us.split()}


def _measured(says: str, line: str) -> tuple[set, bool]:
    """The kind of a value where it stands in its line, and if it is "each year" or "per month"."""
    value = facts(says)
    for c in _clauses(line):
        if value & facts(c):
            return {KIND[a.unit] for a in amounts(c) if a.unit and a.values & value}, any(each for each, _ in RATE.findall(c))  # "daily" can be about something else
    return set(), False


def really(x: str, y: str, c: dict) -> bool:
    """The model says that two lines disagree. Plain code looks if its own words fit that."""
    first, second = str(c.get("first_says", "")), str(c.get("second_says", ""))
    if bool(re.search(r"\d:\d\d", first)) != bool(re.search(r"\d:\d\d", second)):  # a time of the day and something else
        return False
    if bool(YEAR.fullmatch(first)) != bool(YEAR.fullmatch(second)) or facts(first) and facts(second) and bool(WITHOUT.search(x)) != bool(WITHOUT.search(y)):
        return False
    if words(first) == words(second) and facts(first) == facts(second):
        return False
    a, b = facts(first), facts(second)
    if a or b:
        if not a <= facts(x) or not b <= facts(y):  # it copied a number that is not there
            return False
        if a and b and not (a - b and b - a):
            return False
        (unit, rate), (other, other_rate) = _measured(first, x), _measured(second, y)
        if a and b and (unit and other and not unit & other or rate != other_rate):  # 2 million euros and 280,000 euros each year
            return False
        if a and b and bool(unit) != bool(other) and unit | other != {"money"}:  # visitors and kilometres
            return False
        if a and a <= facts(y) or b and b <= facts(x):  # the other line has this number too
            return False
    return overlap(first, [x]) > 0.5 and overlap(second, [y]) > 0.5


def merge(found: list[tuple[str, str, dict]]) -> list[dict]:
    """One disagreement for all the lines that take the same two sides."""
    out = []
    for a, b, c in found:
        says = [str(c["first_says"]), str(c["second_says"])]
        va, vb = _values(says)
        for o in out:
            oa, ob = _values(o["says"])
            if va and vb and (va & oa and vb & ob):
                break
            if va and vb and (va & ob and vb & oa):
                a, b = b, a
                break
            if not (va and vb) and not (oa and ob) and (a in o["a"] or b in o["b"]):
                break
            if not (va and vb) and not (oa and ob) and (a in o["b"] or b in o["a"]):
                a, b = b, a
                break
        else:
            out.append({"about": str(c.get("about", "")), "says": says, "a": [a], "b": [b]})
            continue
        for side, id in (("a", a), ("b", b)):
            if id not in o[side] and id not in o["a" if side == "b" else "b"]:
                o[side].append(id)
    return out[:6]


def _plain(text: str) -> set:
    """The numbers of a text as most people read them: "14,000" is not 14."""
    return {max(readings) for readings in numbers(text).values()}.union(*months(text).values())


def touches(text: str, evidence: list[str], clash: dict) -> bool:
    """Does this sentence speak about something that the sources disagree about?"""
    a, b = _values(clash["says"])
    near = set(evidence) & set(clash["a"] + clash["b"])
    if a and b:
        return bool(_plain(text) & (_plain(clash["says"][0]) ^ _plain(clash["says"][1]))) and bool(near or _stems(text) & _stems(clash["about"]))
    return bool(near) and bool(_stems(text) & _stems(" ".join([clash["about"], *clash["says"]])))


# The checks below look for one wrong word that turns a true line into a false sentence. They are careful on purpose:
# a true sentence marked weak costs a press, a false one marked good costs the trust.
UNITS = {w: k for k, ws in {
    "metres": "m metre metres meter meters metro metros mètre mètres", "kilometres": "km kilometre kilometres kilometer kilometers kilómetro kilómetros kilomètres",
    "centimetres": "cm centimetre centimetres centimeter centimeters centímetros", "feet": "ft foot feet pie pies", "miles": "mile miles milla millas", "inches": "inch inches pulgadas",
    "kilograms": "kg kilo kilos kilogram kilograms kilogramme kilogrammes kilogramos", "grams": "gram grams gramos", "tonnes": "ton tons tonne tonnes tonelada toneladas",
    "pounds": "£ gbp pound pounds libra libras", "euros": "€ eur euro euros", "dollars": "$ usd dollar dollars dólar dólares", "percent": "% percent pct prozent", "points": "point points punto puntos",
    "seconds": "second seconds segundo segundos", "minutes": "minute minutes minuto minutos", "hours": "hour hours hora horas", "days": "day days día días", "weeks": "week weeks semana semanas",
    "months": "month months mes meses", "years": "year years año años", "litres": "litre litres liter liters litro litros", "gallons": "gallon gallons",
    "kilowatts": "kw kilowatt kilowatts", "megawatts": "mw megawatt megawatts", "gigawatts": "gw gigawatt gigawatts"}.items() for w in ws.split()}
AMOUNT = re.compile(rf"(?P<minus>\b(?:minus|menos)\s|(?<![\w.,])[-−](?=\d))?(?P<sign>[$€£])?\s?(?<![\w.,])(?P<n>\d+(?:[.,\u00a0\u202f]\d+)*|(?:{'|'.join(sorted(SMALL, key=len, reverse=True))})\b)[\s-]?"
                    rf"(?:(?P<scale>{'|'.join(sorted(SCALE, key=len, reverse=True))})\b)?\s?(?:(?:de|of)\s)?(?P<unit>%|[$€£]|(?:per cent|por ciento)\b|[^\W\d_]+)?", re.I)
CLAUSE = re.compile(r"[;:]|,(?!\d)|\b(?:and|but|while|whereas|y|pero|mientras|und|aber|während|et|mais|e|mas)\b", re.I)
BIG_YEAR = re.compile(r"\b(?:19|20)\d\d\b(?!\s*(?:%|[$€£]|percent|euros?|dollars?))")


class Amount(NamedTuple):
    word: str
    values: set
    plain: set
    unit: str


def amounts(text: str) -> list[Amount]:
    """Every number with its size and its unit: "$5 million" is 5,000,000 dollars."""
    out = []
    for m in AMOUNT.finditer(text):
        plain = {float(SMALL[m["n"].lower()])} if m["n"].lower() in SMALL else _readings(re.sub(r"[\u00a0\u202f]", ",", m["n"]))
        if m["minus"]:
            plain = {-r for r in plain}
        scale, unit = (m["scale"] or "").lower(), (m["sign"] or m["unit"] or "").lower()
        if scale == "m" and not m["sign"] and not m["unit"]:
            scale, unit = "", "m"
        unit = "percent" if unit in ("per cent", "por ciento") else UNITS.get(unit, "")
        out.append(Amount(m["n"], {round(r * SCALE.get(scale, 1), 6) for r in plain}, plain if scale else set(), unit))
    return out


def wrong_amounts(sentence: str, quotes: list[str]) -> str:
    """The number is in the source, but with another size or another unit."""
    there = [a for q in quotes for a in amounts(q)]
    for a in amounts(sentence):
        same = [b for b in there if a.values & b.values or a.plain and not b.plain and a.plain & b.values]  # a table can be "in millions"
        if not same and any((a.plain or a.values) & (b.plain or b.values) for b in there):
            return f"The source gives {a.word} with another size (thousand, million, billion)."
        if not same and any({-v for v in a.values} & b.values for b in there):
            return f"The source gives {a.word} with another sign (minus)."
        if a.unit and same and all(b.unit and b.unit != a.unit for b in same):
            return f"The source gives {a.word} in {same[0].unit}, not in {a.unit}."
    return ""


def _names(text: str) -> set[str]:
    return {w for w in re.findall(r"\b[A-ZÀ-Þ][^\W\d_]{2,}", text) if w.lower() not in ALL_STOP and w.lower() not in MONTHS}


def _clauses(text: str) -> list[str]:
    return [c for c in CLAUSE.split(text) if c and c.strip()]


def wrong_place(sentence: str, quotes: list[str]) -> str:
    """The number is in the source, but it belongs to another year or another name."""
    names = _names(sentence)
    for part, a in [(c, a) for c in _clauses(sentence) for a in amounts(BIG_YEAR.sub(" ", c))]:
        years = set(BIG_YEAR.findall(part))
        when, who, other = [], [], False
        for q in quotes:
            clauses = _clauses(q)
            holds = [any(a.values & b.values for b in amounts(BIG_YEAR.sub(" ", c))) for c in clauses]
            if not any(holds):
                continue
            when += [set(BIG_YEAR.findall(c)) or set(BIG_YEAR.findall(q)) for c, h in zip(clauses, holds) if h]
            who += [_names(c) for c, h in zip(clauses, holds) if h]
            other = other or any(names & _names(c) and amounts(BIG_YEAR.sub(" ", c)) for c, h in zip(clauses, holds) if not h)
        if years and when and all(w and not w & years for w in when):
            return f"In the source, {a.word} belongs to {min(when[0])}."
        if names and other and all(w and not w & names for w in who):
            return f"In the source, {a.word} belongs to {min(who[0])}."
    return ""


OPPOSITES = [tuple(re.compile(rf"\b(?:{side})\b", re.I) for side in pair) for pair in [
    (r"ros[et]|ris(?:e|es|en|ing)|increas\w*|gr[eo]w\w*|higher|climb\w*|sub(?:e|en|i[oó]|ieron|ida)|aument\w*|creci\w*",
     r"f[ae]ll\w*|drop\w*|declin\w*|decreas\w*|lower\w*|shr[aiu]nk\w*|reduc\w*|baj(?:a|an|ó|aron|ada)|ca(?:e|en|y[oó]|yeron|ída)|dismin\w*|redu[cj]\w*"),
    (r"at least|more than|over|al menos|m[aá]s de|mindestens|au moins", r"at most|less than|fewer than|under|up to|como m[aá]ximo|menos de|hasta|h[oö]chstens|au plus"),
    (r"safe|segur[oa]s?|sicher", r"unsafe|dangerous|peligros[oa]s?|gef[aä]hrlich"),
    (r"open(?:s|ed|ing)?|abr(?:e|en|i[oó])", r"clos(?:e|es|ed|ing)|shut|cierran?|cerr\w+"), (r"won|wins?|gan[oó]|ganaron", r"lost|loses?|perdi\w+"),
    (r"allow(?:s|ed)?|legal|permit(?:s|ted)?|permite\w*", r"bann?(?:s|ed)?|forbid\w*|forbade|illegal|proh[ií]b\w*"),
    (r"best|better|mejor(?:es)?", r"worst|worse|peor(?:es)?"), (r"accept(?:s|ed)?|approv\w+|acept\w+|aprob\w+", r"reject\w*|refus\w+|rechaz\w+"),
    (r"bigger|larger|greater", r"smaller"), (r"older", r"younger|newer"), (r"longer|taller", r"shorter"), (r"faster|quicker|sooner|earlier", r"slower|later"),
    (r"cheap(?:er|est)?|barat[oa]s?", r"expensive|dear(?:er)?|car[oa]s?"), (r"supports?|supported|in favou?r|a favor", r"against|oppos\w+|en contra")]]
DENIES = re.compile(NOT.pattern + r"|\b(?:neither|nor|ni|tampoco|fail\w*|refus\w*|unable|lack\w*|left (?:it |them |both |this )?out|impossible|imposible|few|hardly|outside|exclud\w*|missing)\b", re.I)
CONTRAST = re.compile(r"\bsin embargo\b|\bnot only\b|\bno s[oó]lo\b|, (?:not|no|nicht|pas|y no|and not)\b", re.I)
MAYBE = re.compile(r"\b(?:may|might|could|perhaps|maybe|possibly|probably|likely|hop(?:es?|ed)|expect(?:s|ed)?|plan(?:s|ned) to|alleged(?:ly)?|reportedly|rumou?r\w*|podr[ií]an?|quiz[aá]s?|tal vez|probablemente|esperan?"
                   r"|k[oö]nnten?|vielleicht|wahrscheinlich|pourraient|pourrait|peut-être)\b")  # small letters only: May is a month
OPEN = re.compile(MAYBE.pattern[:-3] + r"|can|would|should|possib\w*|estimat\w*|propos\w*|claim\w*|sa(?:ys?|id)|according|belie\w+|thinks?|wants?|forecast\w*|if|aims?|prop\w+|seg[uú]n|dicen?|promis\w*|allow\w*|permit\w*|suggest\w*|think)\b", re.I)
ADVICE = re.compile(r"\b(?:should|must|ought|deber[ií]an?|deben?|hay que|conviene|sollten?|devraient|devrait|doit)\b", re.I)
ADVISED = re.compile(ADVICE.pattern + r"|\b(?:advi[sc]\w*|recommend\w*|need\w*|requir\w*|ha(?:s|ve|d) to|necess\w*|urge\w*|asks?|asked|wants?|calls? for|demand\w*|obligat\w*|mandatory|recom\w+|necesit\w*|exig\w*|pid\w+|proh\w+|rules?)\b", re.I)
PER = {w: k for k, ws in {"hour": "hour hora", "day": "day daily día diario", "week": "week weekly semana", "month": "month monthly mes mensual", "year": "year yearly annually annual año anual"}.items() for w in ws.split()}
RATE = re.compile(rf"\b(?:a|an|per|each|every|al|por|cada)\s+({'|'.join(PER)})\b|\b(daily|weekly|monthly|yearly|annual(?:ly)?|diario|mensual|anual)", re.I)
PARTS = {w: k for k, ws in {"a half": "half halved mitad", "a third": "third tercio", "a quarter": "quarter cuarto", "a fifth": "fifth quinto", "twice": "twice double doubled doble", "three times": "triple tripled"}.items() for w in ws.split()}
ALL = re.compile(r"(?<!at )(?<!after )(?<!above )\b(?:all|everyone|everybody|always|todos los|todas las|siempre|alle|immer|tous les|toutes les|every(?! (?:year|day|week|month|winter|summer|night|morning|time)))\b", re.I)
WHOLE = re.compile(r"\b(?:all|every\w*|always|each|entire|whole|any|no|none|nobody|never|only|100|both|across|tod[oa]s?|siempre|cada|alle\w*|immer|jede\w*|tous|toutes|toujours)\b", re.I)
MOST = re.compile(r"\b(?:most (?!\w+(?:ed|ing)\b)|majority|mayor[ií]a|mehrheit|plupart|majorité)", re.I)
MANY = re.compile(MOST.pattern + r"|\bmost\b|\bmore than half|m[aá]s de la mitad|\b(?:5[1-9]|[6-9]\d)(?:[.,]\d+)?\s?(?:%|per ?cent)|\bthree quarters|\btwo thirds|\b\d+ (?:out )?of (?:the )?\d+\b", re.I)
DENIED_NEAR = re.compile(r"\b(?:myths?|hoax\w*|rumou?rs?|false|fake|untrue|not true|incorrect|debunk\w*|retract\w*|disproved?|mitos?|bulos?|fals[oa]s?|mentiras?|no es (?:verdad|cierto)|falsch|faux)\b", re.I)


# Two things that go together, or one after the other, are no cause. Only the words can be compared, so a doubt makes the sentence weak.
MAKES = re.compile(r"\b(?:ma(?:kes?|de) (?!of\b|in\b|by\b|from\b|up\b|sense\b|an?\b|clear\b|sure\b|it (?:clear|easier|harder|possible)\b)|forc(?:e|es|ed) |caus(?:e|es|ed)\b|le(?:d|ads?) to\b|result(?:s|ed)? in\b|trigger(?:s|ed)?\b"
                   r"|thanks to\b|due to\b|because of\b|responsible for\b|hac(?:e|en) que\b|hizo que\b|caus(?:a|an|[oó]|aron)\b|debido a\b|gracias a\b|a causa de\b|wegen\b|verursach\w*|à cause de\b|grâce à\b)", re.I)
TOGETHER = re.compile(r"\b(?:linked (?:to|with)|associated with|correlat\w*|go(?:es)? together|(?:people|those|adults|children|men|women|patients|students|workers|countries|towns|schools|families)(?: [^\W\d_]+){0,3} (?:who|that|with)\b|relacionad[oa]s? con|asociad[oa]s? con|quienes|personas que)", re.I)
EFFECT = re.compile(r"\b(?:makes?|made|caus|extend|length|lower|reduc|cut|rais|increas|improv|prevent|protect|help|boost|shorten|cure|kill|harm|worsen|aument|mejor|previen|proteg|alarg)[a-záéíóú]*", re.I)


def wrong_cause(sentence: str, quotes: list[str]) -> str:
    everything = " ".join(quotes)
    if CAUSE.search(everything) or MAKES.search(everything):
        return ""
    if MAKES.search(sentence) and re.search(r"\b(?:after|when|since|después de|cuando|nachdem|après)\b", everything, re.I):
        return "The sentence gives a cause. The source only says that one thing came after the other."
    acts = {w.lower() for w in EFFECT.findall(everything)} - {"lower"}  # "have a lower risk" does nothing, "cut the price" does
    if (EFFECT.search(sentence) or MAKES.search(sentence)) and not acts and TOGETHER.search(everything) and not TOGETHER.search(sentence):
        return "The sentence gives a cause. The source only says that two things go together."
    # "The belt stopped because of thin books" is fair for "Thin books stopped the belt", so these words alone are no doubt
    return "The sentence gives a cause. The source has no word that says so." if MAKES.search(re.sub(r"\b(?:due to|because of|thanks to)\b", "", sentence, flags=re.I)) else ""


ORDER = re.compile(r"\b(?:than|before|after)\b", re.I)
BOTH_WAYS = re.compile(r"\b(?:by|from|near|with|and|between|met|meets?|married|borders?|next|equals?|or|than|before|after)\b", re.I)


def _changed_places(a: str, b: str) -> bool:
    """What stands before the word in the middle of one text stands after it in the other."""
    for x in re.split(r"(?<=[.!?;])\s", a):
        for y in re.split(r"(?<=[.!?;])\s", b):
            m, n = ORDER.search(x), ORDER.search(y)
            if m and n and m[0].lower() == n[0].lower():
                (l, r), (left, right) = ((_stems(t[:k.start()]), _stems(t[k.end():])) for t, k in ((x, m), (y, n)))
                l, r, left, right = l - r, r - l, left - right, right - left
                if l & right and r & left and not r & right:
                    return True
    return False


def turned_around(sentence: str, quotes: list[str]) -> str:
    """"The lake of Orsa is bigger than the lake of Malung" told the other way round, or who gave and who got."""
    for q in quotes:
        if _changed_places(sentence, q) and not any(a.search(x) and b.search(y) for one, two in OPPOSITES for a, b in ((one, two), (two, one)) for x, y in ((sentence, q),)):
            return "The source says this the other way round."
        ours, theirs = ([(m[1], m[2], m[3]) for m in re.finditer(r"(?=\b([A-ZÀ-Þ][^\W\d_]{2,})\b([^.;,A-ZÀ-Þ]+)\b([A-ZÀ-Þ][^\W\d_]{2,})\b)", t)] for t in (sentence, q))
        for a, how, b in ours:
            for c, other, d in theirs:
                if (a, b) == (d, c) and a != b and _stems(how) & _stems(other) and not BOTH_WAYS.search(how + " " + other):
                    return "The source says this the other way round."
    return ""


CONDITION = re.compile(r"\b(?:only (?:if|when|for|on|in)|if|unless|except(?: for)?|provided|for (?:children|students|members|residents|women|men|people|adults|families|visitors|those) (?:under|over|who|with|from|in)|who (?:answered|replied|took part)"
                       r"|s[oó]lo (?:si|para|en)|a menos que|excepto|para (?:niños|menores|mayores|socios|estudiantes))\b[^.;,]*", re.I)


def lost_condition(sentence: str, quotes: list[str]) -> str:
    """The words "free for children under 12" are not "free"."""
    lost = []
    for q in quotes:
        m = CONDITION.search(q)
        if not m or re.search(r"\b(?:as|even|what) if\b", q, re.I) or (_stems(m[0]) | facts(m[0])) & (_stems(sentence) | facts(sentence)) or not _stems(m[0]) or overlap(sentence, [q[:m.start()] + " " + q[m.end():]]) < 0.6:
            return ""
        lost.append(m[0].strip())
    return f"The source sets a condition that the sentence leaves out: \"{lost[0][:80]}\"." if lost else ""


def doubts(sentence: str, quotes: list[str]) -> list[str]:
    """What the sentence says in another way than the words it points at. Only for one language."""
    out = [w for w in (find(sentence, quotes) for find in (wrong_amounts, wrong_place, wrong_cause, turned_around, lost_condition)) if w]
    everything = " ".join(quotes)
    fit = [overlap(sentence, [q]) for q in quotes]
    near = [q for v, q in zip(fit, quotes) if v and v >= max(fit) * 0.8]  # the lines that are most like the sentence

    def denied(q):  # without the parts that have a "not", too little is left of what the sentence says
        plain = [c for c in _clauses(CONTRAST.sub(" ", q)) if not NOT.search(c)]
        return overlap(sentence, [" ".join(plain)]) < overlap(sentence, [q]) * 0.8
    for find, what in ((lambda x: {PER[(a or b).lower()] for a, b in RATE.findall(x)}, "for each"), (lambda x: {PARTS[w] for w in words(x) if w in PARTS}, "as")):
        mine, theirs = find(sentence), find(everything)
        if mine and theirs and not mine & theirs:
            out.append(f"The source gives this {what} {min(theirs)}, not {what} {min(mine)}.")
    ours = CONTRAST.sub(" ", sentence)
    if re.search(NOT.pattern + r"|\b(?:neither|nor|ni|tampoco)\b", ours, re.I) and not DENIES.search(everything) or not DENIES.search(ours) and near and all(denied(q) for q in near):
        out.append("The sentence and the source do not agree about a \"not\".")
    for one, two in OPPOSITES:
        for a, b in ((one, two), (two, one)):
            if (m := a.search(sentence)) and not b.search(sentence) and (n := b.search(everything)) and not a.search(everything) and not _changed_places(sentence, everything):
                out.append(f"The sentence says \"{m[0]}\", the source says \"{n[0]}\".")
    if not OPEN.search(sentence):
        like = [q for q in quotes if overlap(sentence, [q]) >= 0.6] or quotes
        if all(MAYBE.search(q) for q in like):
            out.append("The source says this only as a possibility or a hope.")
    orders = {w[0].lower() for q in quotes if (w := re.findall(r"[^\W\d_]+", q))} - ALL_STOP  # "Feed the bees in May" is advice too
    if ADVICE.search(sentence) and not ADVISED.search(everything) and not orders & set(words(sentence)):
        out.append("The source does not give this advice.")
    if ALL.search(sentence) and not WHOLE.search(everything) or MOST.search(sentence) and not MANY.search(everything):
        out.append("The source does not say it about so many.")
    return out


def denied_near(sentence: str, evidence: list[dict]) -> str:
    """A quote can be exact and still be cut out of "This is a myth:"."""
    if DENIED_NEAR.search(sentence):
        return ""
    found = []
    for e in evidence:
        after = re.split(r"(?<=[.!?])\s", e.get("after", "").strip())[0]
        m = None if DENIED_NEAR.search(e["quote"]) else DENIED_NEAR.search(e.get("before", "")[-200:]) or DENIED_NEAR.search(after)
        if not m:
            return ""
        found.append(m[0])
    return f"Next to these words the page says \"{found[0]}\". Read the whole place." if found else ""


FIXED = re.compile(r"(?:correct(?:ion|ed)|update[ds]?|editor.s note|retract\w+|errat\w+|correcci[oó]n|actualizaci[oó]n|rectificaci[oó]n|fe de erratas|korrektur|correctif)\b", re.I)


def fixed_later(sentence: str, evidence: list[dict]) -> str:
    """A page can take a line back in another place: "Correction: the price is 7 million"."""
    for e in evidence:
        for fix in e.get("fixes") or []:
            if fix not in e["quote"] and len(_stems(sentence) & _stems(fix)) >= 2 and not facts(sentence) & facts(fix):
                return f"The same page has a correction: \"{fix[:160]}\""
    return ""


CITES = re.compile(r"\b(?:according to|as reported by|reported by|citing|cited by|told|quoted by|seg[uú]n|laut|selon|d'apr[eè]s)\s+(?P<who>[^,.;:()\"]{3,50})", re.I)


def cited(quote: str) -> set[str]:
    """Who said it first, when a source only passes it on."""
    m = CITES.search(quote) or SPEAKER.match(quote)
    return _stems(m["who"]) - {w[:5] for w in ANYBODY} if m else set()


def _passed_on(e: dict, o: dict) -> bool:
    """One of the two only repeats the other, or both repeat the same third one."""
    a, b = cited(e["quote"]), cited(o["quote"])
    return bool(a and b and (a <= b or b <= a) or a and a <= _stems(f"{o.get('title', '')} {o['site']}") or b and b <= _stems(f"{e.get('title', '')} {e['site']}"))


def _same_words(a: str, b: str) -> bool:
    """Copied text. Two sites that print the same words are one source."""
    x, y = ({tuple(w[i:i + 4]) for i in range(len(w) - 3)} for w in (words(a), words(b)))
    return bool(x and y) and len(x & y) / min(len(x), len(y)) > 0.6


def independent(evidence: list[dict]) -> tuple[list[list[dict]], bool]:
    """The evidence in groups, one for each separate source, and if a copy was found."""
    groups: list[list[dict]] = []
    copied = False
    for e in evidence:
        for g in groups:
            if any(e["site"] == o["site"] for o in g):
                g.append(e)
                break
            if any(_same_words(e["quote"], o["quote"]) and facts(e["quote"]) == facts(o["quote"]) or _passed_on(e, o) for o in g):
                copied = True
                g.append(e)
                break
        else:
            groups.append([e])
    return groups, copied


def _title_facts(titles: str) -> str:
    """Titles with only the numbers that a sentence can use: the 14 of a date or of a site name says nothing."""
    names = {n: w for w, n in reversed(MONTHS.items())}
    titles = re.sub(r"\b(\d{4})-(\d\d)(?:-\d\d)?\b", lambda m: f"{m[1]} {names.get(int(m[2]), '').capitalize()}", titles)
    return re.sub(r"\S*[^\W_]\.[^\W\d_]\S*", lambda m: " ".join(re.findall(r"(?:19|20)\d\d", m[0])), titles)


OLD = 4  # years


def judge(sentence: str, evidence: list[dict], verdict: str, disputed: bool, question: str = "", titles: str = "") -> dict:
    """Say how well a sentence stands. `evidence` holds quote and site, `verdict` is the model's second look.

    `titles` are the titles and dates of the sources: a sentence can use their names and dates."""
    if not evidence:
        return {"state": "none", "legs": 0, "why": ["The model wrote this without pointing at any source. Read it as an opinion."]}
    jokes = [e for e in evidence if e.get("joke")]
    evidence = [e for e in evidence if not e.get("joke")] or evidence
    quotes = [e["quote"] for e in evidence]
    groups, copied = independent(evidence)
    legs, parts, names_of = len(groups), False, titles
    titles = _title_facts(titles)
    ours, theirs = language(sentence), language(" ".join(quotes))
    if legs > 1 and (not ours or not theirs or ours == theirs):  # a source counts only when it says the whole sentence by itself
        want = _stems(sentence) & _stems(" ".join(quotes))
        need = 0.35 if missing_numbers(sentence, [titles]) else 0.6  # the same number says much
        whole = [g for g in groups if len(want & _stems(" ".join(e["quote"] for e in g))) >= len(want) * need
                 and not missing_numbers(sentence, [*(e["quote"] for e in g), titles]) and not doubts(sentence, [e["quote"] for e in g])]
        parts, legs = 2 - min(2, len(whole)), max(1, len(whole))  # how many are missing for two
    why = []
    gone = missing_numbers(sentence, [*quotes, titles])
    if gone:
        why.append(f"{'This number is' if len(gone) == 1 else 'These numbers are'} not in the source words: "
                   + ", ".join(gone) + ".")
    names = missing_names(sentence, " ".join([*quotes, names_of, question]))
    if names:
        why.append(f"{'This name is' if len(names) == 1 else 'These names are'} not in the source words: " + ", ".join(names) + ".")
    if GIVES_REASON.search(sentence) and theirs in ("", ours) and not CAUSE.search(" ".join(quotes)):
        why.append("The source words do not give this reason.")
    if ONLY.search(sentence) and theirs in ("", ours) and not re.search(ONLY.pattern + r"|\b(?:only|s[oó]lo|nur|seulement)\b(?! \d)", " ".join(quotes), re.I):
        why.append("The source words do not set this condition.")
    who = wrong_speaker(sentence, " ".join([*quotes, names_of])) if theirs in ("", ours) else ""
    if who:
        why.append(f"The source words do not come from: {who}.")
    if (not ours or not theirs or ours == theirs) and overlap(sentence, quotes) < 0.25:
        why.append("The source words are about something else.")
    if theirs in ("", ours) or not ours:
        why += doubts(sentence, quotes)
    if near := denied_near(sentence, evidence):
        why.append(near)
    if fix := fixed_later(sentence, evidence):
        why.append(fix)
    if jokes and len(jokes) == len(evidence):
        why.append("This page says about itself that its stories are invented or a joke.")
    if verdict == "no":
        why.append("On a second look, the source words do not say this.")
    elif verdict == "partly":
        why.append("On a second look, the source words say only part of this.")
    elif verdict == "unknown":
        why.append("The second look gave no answer.")
    state = "weak" if why else "disputed" if disputed else "backed" if legs > 1 else "one"
    if parts and state == "one":
        why.append("Each source says a part of this sentence, so each part stands on one source." if parts == 2 else "Only one of these sources says the whole sentence.")
    if copied:
        why.append("Pages that repeat each other, or the same third source, are counted as one source.")
    days = [e.get("published") or "" for e in evidence]
    if all(days) and int(max(days)[:4]) <= date.today().year - OLD:
        why.append(f"The newest of these words is from {max(days)[:4]}. It may have changed since then.")
    return {"state": state, "legs": legs, "why": why}
