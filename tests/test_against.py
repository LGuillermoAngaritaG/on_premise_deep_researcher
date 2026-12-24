"""One press looks only for sources against a sentence."""
import re

from conftest import ObedientModel, SmallWeb, engine_with, finish, sentences, wait_until

from deep_researcher import example, report
from deep_researcher.text import from_file

HIGH = "<p>The tower of Orsa is 90 metres high. The town built it in 1932 near the old harbour of the lake.</p>"
LOW = "<p>The tower of Orsa is 75 metres high. {} The town has a market every Friday of the year.</p>"


class Judge(ObedientModel):
    """Says that two lines disagree when their heights are not the same."""

    def ask(self, task, system, user, schema, on_object=None, stop=lambda: False):
        if task[0] in ("clash", "values"):
            self.prompts.append((task[0], user))
            both = re.findall(r"(\d\d metres)", user)
            clash = len(both) == 2 and both[0] != both[1]
            return {"answer": "contradict" if clash else "fine"} if task[0] == "clash" else {"about": "height", "first_says": both[0], "second_says": both[1]}
        return super().ask(task, system, user, schema, on_object, stop)


def attack(store, first, later, sentence="The tower of Orsa is 90 metres high."):
    """A report from the first pages; then the web also has the later ones."""
    web = SmallWeb({f"https://first{n}.example/": p for n, p in enumerate(first)})
    engine = engine_with(store, Judge(sentence), web)
    run = engine.start("How high is the tower?", True)
    finish(store, run)
    before = sentences(store, run)["q1-0"]
    web.pages |= {f"https://later{n}.example/": p for n, p in enumerate(later)}
    web.pages = dict(reversed(web.pages.items()))
    engine.attack(run, "q1-0")
    wait_until(lambda: not store.item(run, "sentence", "q1-0").get("trying"))
    return before, store.item(run, "sentence", "q1-0"), run, web


def test_nothing_against_it_and_it_holds_with_the_same_strength(store):
    before, after, run, _ = attack(store, [HIGH], [HIGH.replace("near", "close to")])
    assert before["state"] == after["state"] == "one" and after["tried"]["result"] == "holds" and after["tried"]["lines"]
    assert "nothing found against it" in report.markdown(store.since(run, 0))


def test_one_source_against_one_makes_it_disputed_and_both_sides_are_shown(store):
    _, after, run, _ = attack(store, [HIGH], [LOW.format("It is of wood.")])
    assert after["state"] == "disputed" and (after["tried"]["for"], after["tried"]["against"]) == (1, 1)
    clash = store.item(run, "conflict", after["conflict"])
    quote = {e["id"]: e["quote"] for e in store.items(run, "evidence")}
    assert "90" in quote[clash["a"][0]] and "75" in quote[clash["b"][0]] and clash["says"] == ["90 metres", "75 metres"]


def test_two_separate_sources_against_one_make_it_fall(store):
    _, after, run, _ = attack(store, [HIGH], [LOW.format("It is of wood."), "<p>Engineers measured the tower of Orsa: 75 metres. They used a laser on a clear day in May.</p>"])
    assert after["state"] == "fallen" and after["tried"]["against"] == 2
    assert "fallen" in report.markdown(store.since(run, 0))
    twin = sentences(store, run).get("answer-0")
    assert not twin or twin["state"] in ("disputed", "fallen")


def test_copies_of_one_page_do_not_make_it_fall(store):
    _, after, _, _ = attack(store, [HIGH], [LOW.format("It is of wood."), LOW.format("It is of stone.")])
    assert after["state"] == "disputed" and after["tried"]["against"] == 1


def test_a_joke_page_is_no_source_against_it(store):
    _, after, _, _ = attack(store, [HIGH], [LOW.format("") + "<footer>This is a satire site.</footer>"])
    assert after["tried"]["result"] == "failed"


def test_the_sentence_is_not_sent_to_a_search_engine_when_there_are_files(store):
    store.save_page("f1", [], "tower.txt", "tower.txt", from_file("tower.txt", b"The tower of Orsa is 90 metres high. The code word is walrus."), "file", shelf=True)
    web = SmallWeb({})
    engine = engine_with(store, Judge("The code word is walrus."), web)
    run = engine.start("How high is the tower?", True)
    finish(store, run)
    engine.attack(run, "q1-0")
    wait_until(lambda: not store.item(run, "sentence", "q1-0").get("trying"))
    assert store.item(run, "sentence", "q1-0")["tried"]["result"] == "holds" and not any("walrus" in s for s in web.searches)


def test_the_example_shows_all_three_ends(store, example_engine):
    engine, _ = example_engine
    run = engine.start(example.QUESTION, True, example=True)
    finish(store, run)
    for id, end in (("q2-3", "fallen"), ("q3-1", "disputed"), ("q3-2", "holds")):
        engine.attack(run, id)
        wait_until(lambda: not store.item(run, "sentence", id).get("trying"))
        got = store.item(run, "sentence", id)
        assert got["tried"]["result"] == end, (id, got)


def test_new_proof_for_a_fallen_sentence_is_weighed_again(store):
    _, after, run, web = attack(store, [HIGH], [LOW.format("It is of wood."), "<p>Engineers measured the tower of Orsa: 75 metres. They used a laser on a clear day in May.</p>",
                                                      "<p>A visitor measured the tower of Orsa with a rope: it is 90 metres high too. The rope was very long.</p>"])
    assert after["state"] == "fallen"
    engine = engine_with(store, Judge(), web)
    engine.prove(run, "q1-0")
    wait_until(lambda: not store.item(run, "sentence", "q1-0").get("proving"))
    now = store.item(run, "sentence", "q1-0")
    assert now["state"] == "disputed" and now["tried"]["for"] == 2


def test_an_older_source_cannot_make_a_newer_one_fall(store):
    def dated(page, day):
        return f'<meta property="article:published_time" content="{day}">' + page
    _, after, _, _ = attack(store, [dated(HIGH, "2026-05-01")], [dated(LOW.format("It is of wood."), "2020-01-01"),
                            dated("<p>Engineers measured the tower of Orsa: 75 metres. They used a laser on a clear day in May.</p>", "2019-01-01")])
    assert after["tried"]["against"] == 2 and after["state"] == "disputed"


def test_a_source_that_takes_its_own_words_back_does_not_carry_the_sentence(store):
    _, after, _, _ = attack(store, [HIGH + "<p>Correction by the town: the tower of Orsa is 75 metres high after the storm.</p>"], [])
    assert after["state"] == "fallen" and after["tried"]["for"] == 0


def test_two_values_on_one_page_without_a_correction_do_not_make_it_fall(store):
    _, after, _, _ = attack(store, [HIGH + "<p>The town measures with the flag. We measure to the roof, and the tower of Orsa is 75 metres high.</p>"], [])
    assert after["state"] == "disputed" and after["tried"]["for"] == 1


def test_a_sentence_that_fell_can_be_put_back_and_is_then_disputed_never_proven(store):
    _, after, run, web = attack(store, [HIGH], [LOW.format("It is of wood."), "<p>Engineers measured the tower of Orsa: 75 metres. They used a laser on a clear day in May.</p>"])
    clash = store.item(run, "conflict", after["conflict"])
    assert after["state"] == "fallen" and len(clash["b"]) == 2  # the words that made it fall are kept for the screen
    engine = engine_with(store, Judge(), web)
    engine.put_back(run, "q1-0")
    now = store.item(run, "sentence", "q1-0")
    assert now["state"] == "disputed" and now["conflict"] == after["conflict"] and now["evidence"] == after["evidence"]
    assert "the reader put it back" in report.markdown(store.since(run, 0))
    engine.prove(run, "q1-0")  # new work on the sentence does not make it fall again
    wait_until(lambda: not store.item(run, "sentence", "q1-0").get("proving"))
    assert store.item(run, "sentence", "q1-0")["state"] == "disputed"
    engine.put_back(run, "q1-0", undo=True)
    assert store.item(run, "sentence", "q1-0")["state"] == "fallen"


def test_a_sentence_that_did_not_fall_cannot_be_put_back(store):
    _, after, run, web = attack(store, [HIGH], [HIGH.replace("near", "close to")])
    engine_with(store, Judge(), web).put_back(run, "q1-0")
    assert store.item(run, "sentence", "q1-0") == after


def test_when_there_is_nothing_to_compare_it_does_not_say_that_it_holds(store):
    _, after, run, _ = attack(store, [HIGH], ["<p>Bread recipes for the weekend, with flour, water and a little salt for everybody.</p>"])
    assert after["state"] == "one" and after["tried"]["result"] == "failed" and "No other line" in after["tried"]["reason"]
    assert "nothing found against it" not in report.markdown(store.since(run, 0))
