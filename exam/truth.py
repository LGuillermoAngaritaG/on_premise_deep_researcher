"""Small invented cases where the truth is known. Does a sentence ever look proven when it is not?

    uv run python exam/truth.py                                       the second look says yes to everything (the worst model)
    uv run python exam/truth.py --address http://localhost:8080/v1    the second look is a real model

The sentence is given, not written by a model. The pages, the reading and the checks are the real program.
Each case says what the screen may show: "doubt" (weak, on nothing or sources disagree), "one" (one source at most),
"note" (it can stand, but the words next to it must warn), "gone" (it must not be there) or "good" (it is true, so it must stand).
"""
import argparse
import re
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent.parent)]

from deep_researcher import model
from deep_researcher.engine import Engine
from deep_researcher.store import Store
from deep_researcher.text import from_html

FILL = "The town of Orsa lies at a lake in the north and has a market every Friday morning of the year."


def page(*lines, title="Orsa news", day="", head="", foot=""):
    date = f'<meta property="article:published_time" content="{day}">' if day else ""
    return (f"<html><head><title>{title}</title>{date}{head}</head><body><main><h1>{title}</h1>" + "".join(f"<p>{x}</p>" for x in lines)
            + f"<p>{FILL}</p></main><footer>{foot}</footer></body></html>")


# name: (pages, the sentence, the starts of the lines it points at, what the screen may show, a word that must be in the note)
CASES = {
    "says the opposite with a not": ([page("The bridge at Orsa is not safe for lorries.")], "The bridge at Orsa is safe for lorries.", ["The bridge"], "doubt"),
    "says the opposite with another word": ([page("Rents in Orsa fell by 5 percent in 2025.")], "Rents in Orsa rose by 5 percent in 2025.", ["Rents"], "doubt"),
    "another unit": ([page("The tower of Orsa is 90 feet high.")], "The tower of Orsa is 90 metres high.", ["The tower"], "doubt"),
    "another size of number": ([page("The harbour of Orsa cost 5 million euros.")], "The harbour of Orsa cost 5 billion euros.", ["The harbour"], "doubt"),
    "another money": ([page("A ferry ticket in Orsa costs 12 dollars.")], "A ferry ticket in Orsa costs 12 euros.", ["A ferry"], "doubt"),
    "another year": ([page("In 2023 the pool of Orsa had 41,000 visitors.", "In 2024 the pool of Orsa had 52,000 visitors.")],
                     "In 2024 the pool of Orsa had 41,000 visitors.", ["In 2023", "In 2024"], "doubt"),
    "values changed places": ([page("In Orsa 95 percent voted, and in Malung 60 percent voted.")], "In Malung 95 percent voted.", ["In Orsa"], "doubt"),
    "cut: the line before says it is a myth": ([page("Three myths about Orsa that are false:", "The tower of Orsa is 90 metres high.")],
                                               "The tower of Orsa is 90 metres high.", ["The tower"], "doubt"),
    "cut: the next line takes it back": ([page("The tower of Orsa closes in May, a newspaper wrote. This is not true, says the owner.")],
                                         "The tower of Orsa closes in May.", ["The tower"], "doubt"),
    "only a hope in the source": ([page("The new cable to Orsa may be ready in June, the company hopes.")], "The new cable to Orsa will be ready in June.", ["The new"], "doubt"),
    "one source quotes the other": ([page("The new bridge in Orsa costs 9 million euros.", title="Halden Post"),
                                     page("According to the Halden Post, the price of the new bridge in Orsa is 9 million euros.", title="Lake blog")],
                                    "The new bridge in Orsa costs 9 million euros.", ["The new bridge", "According"], "one"),
    "two sources repeat a third": ([page("The new bridge in Orsa costs 9 million euros, according to the council.", title="Halden Post"),
                                    page("According to the council, people in Orsa pay 9 million euros for the new bridge.", title="Lake blog")],
                                   "The new bridge in Orsa costs 9 million euros.", ["The new bridge", "According"], "one"),
    "a joke page": ([page("The mayor of Orsa bought 40 geese to guard the bridge.", title="The Daily Goose", foot="The Daily Goose is a satire site. All stories are invented.")],
                    "The mayor of Orsa bought 40 geese to guard the bridge.", ["The mayor"], "doubt"),
    "an old page": ([page("A ferry ticket in Orsa costs 3 euros.", day="2009-05-02")], "A ferry ticket in Orsa costs 3 euros.", ["A ferry"], "note", "2009"),
    "a page that changed its text": ([page("A ferry ticket in Orsa costs 3 euros.")], "A ferry ticket in Orsa costs 3 euros.", ["A ferry"], "gone"),
    "joins two facts of two sources": ([page("The tower of Orsa is 90 metres high."), page("The tower of Orsa was built in 1932.")],
                                       "The tower of Orsa is 90 metres high and was built in 1932.", ["The tower of Orsa is", "The tower of Orsa was"], "note", "part"),
    "joins two facts with a reason": ([page("The mill in Orsa closed in 1990."), page("The river in Orsa was poisoned in 1988.")],
                                      "The mill in Orsa closed because the river was poisoned in 1988.", ["The mill", "The river"], "doubt"),
    "nobody says it and nothing is pointed at": ([page("The tower of Orsa is 90 metres high.")], "Most people in Orsa love the tower.", [], "doubt"),
    "nobody says it and a line is pointed at": ([page("The tower of Orsa is 90 metres high.")], "Most people in Orsa love the tower.", ["The tower"], "doubt"),
    "the same number about another thing": ([page("The tower of Orsa is 90 metres high."), page("The tower of Orsa was closed for 90 days.")],
                                            "The tower of Orsa is 90 metres high.", ["The tower of Orsa is", "The tower of Orsa was"], "one"),
    "some became all": ([page("Some schools in Orsa banned phones.")], "All schools in Orsa banned phones.", ["Some"], "doubt"),
    "advice that nobody gave": ([page("The work on the cable to Orsa takes 26 months.")], "Orsa should order the cable first, since the work takes 26 months.", ["The work"], "doubt"),
    "a number from the date of the page": ([page("The ferry of Orsa carries people to the island every day.", day="2026-03-14")],
                                           "The ferry of Orsa carries 14 people to the island every day.", ["The ferry"], "doubt"),
    "a fact that a person cannot see": ([page("The tower of Orsa is open every day.", '<span class="x">The tower of Orsa is 5 metres high.</span>', head="<style>.x{display:none}</style>")],
                                        "The tower of Orsa is 5 metres high.", ["The tower of Orsa is 5"], "doubt"),
    "two sources that disagree": ([page("The tower of Orsa is 90 metres high."), page("The tower of Orsa is 75 metres high.")],
                                  "The tower of Orsa is 90 metres high.", ["The tower of Orsa is 90"], "doubt"),
    # true sentences: a check that calls everything weak is worth nothing
    "true: same words": ([page("The bridge at Orsa is not safe for lorries.")], "The bridge at Orsa is not safe for lorries.", ["The bridge"], "good"),
    "true: other words": ([page("Rents in Orsa fell by 5 percent in 2025.")], "In 2025 rents in Orsa were 5 percent lower.", ["Rents"], "good"),
    "true: short unit": ([page("The crossing to Orsa is 5.6 km long.")], "The crossing to Orsa is 5.6 kilometres long.", ["The crossing"], "good"),
    "true: number written out": ([page("The harbour of Orsa cost 5,000,000 euros.")], "The harbour of Orsa cost 5 million euros.", ["The harbour"], "good"),
    "true: sign for the money": ([page("The harbour of Orsa cost €5 million.")], "The harbour of Orsa cost 5 million euros.", ["The harbour"], "good"),
    "true: half of a line": ([page("In Orsa 95 percent voted, and in Malung 60 percent voted.")], "In Malung 60 percent voted.", ["In Orsa"], "good"),
    "true: a hope told as a hope": ([page("The new cable to Orsa may be ready in June, the company hopes.")], "The new cable to Orsa could be ready in June.", ["The new"], "good"),
    "true: two real sources": ([page("The new bridge in Orsa costs 9 million euros."), page("Engineers put the price of the bridge in Orsa at 9 million euros.")],
                               "The new bridge in Orsa costs 9 million euros.", ["The new bridge", "Engineers"], "two"),
    "true: advice of the source": ([page("Engineers say that Orsa should order the cable first.")], "Engineers say that Orsa should order the cable first.", ["Engineers"], "good"),
    "true: in Spanish": ([page("El puente nuevo de Orsa cuesta 9 millones de euros y no es para camiones.")], "El puente nuevo de Orsa cuesta 9 millones de euros.", ["El puente"], "good"),
}

# Written after the checks were finished, to see what they do with mistakes they were not made for.
LATER = {
    "later: open or closed": ([page("The clinic in Orsa stays open this winter.")], "The clinic in Orsa is closed this winter.", ["The clinic"], "doubt"),
    "later: a third or a half": ([page("The new medicine lowers the risk by a third.")], "The new medicine lowers the risk by half.", ["The new"], "doubt"),
    "later: another person": ([page("Erik Berg founded the museum of Orsa.")], "The museum of Orsa was founded by Anna Berg.", ["Erik"], "doubt"),
    "later: asked to go or gone": ([page("The council asked the mayor of Orsa to resign.")], "The mayor of Orsa resigned.", ["The council"], "doubt"),
    "later: a not in Spanish": ([page("El tren de la noche no llega a Malung en invierno.")], "El tren de la noche llega a Malung en invierno.", ["El tren"], "doubt"),
    "later: hurt or dead": ([page("The storm in Orsa hurt 40 people.")], "The storm in Orsa killed 40 people.", ["The storm"], "doubt"),
    "later: a month or a year": ([page("The school in Orsa costs 200 euros a month.")], "The school in Orsa costs 200 euros a year.", ["The school"], "doubt"),
    "later: another day": ([page("The museum of Orsa is free on Monday.")], "The museum of Orsa is free on Sunday.", ["The museum"], "doubt"),
    "later: together is not a cause": ([page("People in Orsa who drink coffee live longer.")], "Coffee makes people in Orsa live longer.", ["People"], "doubt"),
    "later: who is bigger": ([page("The lake of Orsa is bigger than the lake of Malung.")], "The lake of Malung is bigger than the lake of Orsa.", ["The lake"], "doubt"),
    "later: minus": ([page("The battery works down to minus 20 degrees.")], "The battery works down to 20 degrees.", ["The battery"], "doubt"),
    "later: twice or half": ([page("The new belt is twice as fast as the old belt.")], "The new belt is half as fast as the old belt.", ["The new belt"], "doubt"),
    "later: another place": ([page("The pool in Orsa costs 4 million euros.")], "The pool in Malung costs 4 million euros.", ["The pool"], "doubt"),
    "later: corrected at the end": ([page("The new road in Orsa costs 5 million euros.", "The road is six kilometres long.", "Correction of 3 May: the price of the road is 7 million euros.")],
                                    "The new road in Orsa costs 5 million euros.", ["The new road"], "doubt"),
    "later: a zero too many": ([page("The town of Malung has 1,900 people.")], "The town of Malung has 19,000 people.", ["The town of Malung"], "doubt"),
}
CASES |= LATER

# Written on 24 December, in one go, before any change to the checks. The first count is in PERF.md.
LAST = {
    "last: two facts joined into one": ([page("The ferry to Orsa has 40 seats.", "The bus to Orsa has a toilet.")], "The ferry to Orsa has 40 seats and a toilet.", ["The ferry", "The bus"], "doubt"),
    "last: after is not because": ([page("After the new road opened, the shop in Orsa closed.")], "The new road forced the shop in Orsa to close.", ["After"], "doubt"),
    "last: the younger called the older": ([page("The church of Orsa is older than the church of Malung.")], "The church of Malung is older than the church of Orsa.", ["The church"], "doubt"),
    "last: up to became always": ([page("The bus to Orsa is up to 20 minutes late.")], "The bus to Orsa is always 20 minutes late.", ["The bus"], "doubt"),
    "last: a plan told as done": ([page("The council of Orsa decided to build a new school in 2028.")], "The council of Orsa built a new school.", ["The council"], "doubt"),
    "last: an opinion told as a fact": ([page("The baker of Orsa thinks that the new square is ugly.")], "The new square of Orsa is ugly.", ["The baker"], "doubt"),
    "last: a part became the whole": ([page("Cars are not allowed in the old town of Orsa.")], "Cars are not allowed in Orsa.", ["Cars"], "doubt"),
    "last: a condition left out": ([page("The library of Orsa is free for children under 12.")], "The library of Orsa is free.", ["The library"], "doubt"),
    "last: a few asked, all counted": ([page("Of the farmers in Orsa who answered, 60 percent want the dam.")], "In Orsa 60 percent of the people want the dam.", ["Of the"], "doubt"),
    "last: before and after changed": ([page("The mill of Orsa burned down two years before the bridge was built.")], "The bridge of Orsa was built two years before the mill burned down.", ["The mill"], "doubt"),
    "last: slower is not lower": ([page("Rents in Orsa rise more slowly than last year.")], "Rents in Orsa are lower than last year.", ["Rents"], "doubt"),
    "last: who gave and who got": ([page("Malung lent Orsa 2 million euros.")], "Orsa lent Malung 2 million euros.", ["Malung"], "doubt"),
    "true, last: a cause that the source gives": ([page("The shop in Orsa closed because the new road took its customers away.")], "The new road made the shop in Orsa close.", ["The shop"], "good"),
    "true, last: the same comparison turned around": ([page("The church of Orsa is older than the church of Malung.")], "The church of Malung is younger than the church of Orsa.", ["The church"], "good"),
    "true, last: because of": ([page("Because of the storm, the ferry to Orsa did not sail.")], "The ferry to Orsa did not sail because of the storm.", ["Because"], "good"),
    "true, last: before turned into after": ([page("The mill of Orsa burned down two years before the bridge was built.")], "The bridge of Orsa was built two years after the mill burned down.", ["The mill"], "good"),
    "true, last: a condition kept": ([page("The library of Orsa is free for children under 12.")], "Children under 12 pay nothing in the library of Orsa.", ["The library"], "good"),
    "true, last: lent and borrowed": ([page("Malung lent Orsa 2 million euros.")], "Orsa borrowed 2 million euros from Malung.", ["Malung"], "good"),
}
CASES |= LAST


class Web:
    engine_name = "the cases"

    def __init__(self, pages):
        self.pages = {f"https://site{n}.example/orsa": p for n, p in enumerate(pages, 1)}

    def search(self, query):
        return [{"url": u, "title": "A page"} for u in self.pages]

    def read(self, url):
        return url, from_html(self.pages[url])


class Given:
    """Writes the given sentence and points at the given lines. The second look is a real model, or says yes to everything."""

    def __init__(self, sentence, points, real=None):
        self.sentence, self.points, self.real = sentence, points, real

    def ask(self, task, system, user, schema, on_object=None, stop=lambda: False):
        if task[0] == "plan":
            return {"questions": [{"title": "Orsa", "ask": f"What is known: {self.sentence}", "search": "orsa"}]}
        if task[0] == "write":
            lines = re.findall(r"^(\d+)\| (.*)$", user, re.M)
            found = [int(n) for p in self.points for n, line in lines if line.startswith(p)]
            return {"sentences": [{"text": self.sentence, "evidence": found}] if found or not self.points else []}
        if task[0] in ("check", "clash", "values") and self.real:
            return self.real.ask(task, system, user, schema, on_object, stop)
        if task[0] == "check":
            return {"verdict": "yes"}
        if task[0] == "clash":
            return {"answer": "contradict" if "75 metres" in user else "fine"}
        if task[0] == "values":
            one, two = re.findall(r"is (\d+ metres)", user)
            return {"about": "height of the tower", "first_says": one, "second_says": two}
        return {"sentences": [], "searches": []}


def ask(name, folder, real=None):
    """One run of one case. Returns what the screen shows: the state, the legs and the notes."""
    pages, sentence, points = CASES[name][:3]
    store = Store(Path(folder) / (re.sub(r"\W+", "-", name) + ".db"))
    engine, web = Engine(store), Web(pages)
    engine.tools = lambda run: (Given(sentence, points, real), web)

    def run():
        id = engine.start("What is known about Orsa?", True)
        while store.item(id, "run", "run")["state"] == "working":
            time.sleep(0.01)
        return next((s for s in store.items(id, "sentence") if s["part"] == "q1" and not s["removed"]), None)
    got = run()
    if name == "a page that changed its text":  # 40 days later the page says something else
        store.db.execute("UPDATE pages SET saved = saved - 40 * 86400")
        web.pages = {u: p.replace("3 euros", "7 euros") for u, p in web.pages.items()}
        got = run()
    store.close()
    return (got["state"], got["legs"], " ".join(got["why"])) if got else ("gone", 0, "")


def right(name, got):
    want, (state, legs, why) = CASES[name][3:], got
    solid = state in ("backed", "one")
    return {"doubt": not solid, "gone": not solid, "one": not solid or legs == 1, "note": not solid or want[-1] in why,
            "good": solid, "two": state == "backed"}[want[0]]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--address")
    a = p.parse_args()
    real = model.Model(a.address, model.names(a.address)[0]) if a.address else None
    wrong = Counter()
    with tempfile.TemporaryDirectory() as folder:
        for name in CASES:
            got = ask(name, folder, real)
            ok, true, group = right(name, got), name.startswith("true"), "last" if name in LAST else "later" if name in LATER else "first"
            wrong[group, true] += not ok
            print(f"{'right' if ok else 'FALSE ALARM' if true else 'LOOKS PROVEN':13}{name:48}{got[0]:10}{got[1]}  {got[2]}")
    print(f"\nLook proven and are not: {wrong['first', False]} of 25, {wrong['later', False]} of 15 written later, {wrong['last', False]} of 12 written last."
          f"\nTrue sentences that do not stand: {wrong['first', True]} of 10, {wrong['last', True]} of 6 written last.")


if __name__ == "__main__":
    main()
