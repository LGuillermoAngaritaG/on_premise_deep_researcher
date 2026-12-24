import pytest

from deep_researcher.checks import accused, doubts, fitting, independent, judge, merge, missing_names, missing_numbers, pairs, really, said, touches


@pytest.mark.parametrize("sentence, quote, gone", [
    ("It costs 21.5 million euros.", "The price is 21.5 million euros.", []),
    ("It costs 21.5 million euros.", "The price is 21,500,000 euros.", []),
    ("It costs 21.5 million euros.", "The price is 12.5 million euros.", ["21.5"]),
    ("They cancelled 5,400 trips.", "There were 5400 trips.", []),
    ("Cuesta 1.200 euros.", "The price is 1,200 euros.", []),
    ("It fell by 3,5 percent.", "It fell by 3.5 percent.", []),
    ("It lasts eight years.", "It lasts 8 years.", []),
    ("It lasts twelve years.", "It lasts eight years.", ["twelve"]),
    ("In 2024 it grew 7%.", "It grew 7 percent.", ["2024"]),
    ("It is worth 1.234.567,89 pesos.", "It is worth 1,234,567.89 pesos.", []),
])
def test_numbers_must_be_in_the_source(sentence, quote, gone):
    assert missing_numbers(sentence, [quote]) == gone


def ev(quote, site="a.example"):
    return {"quote": quote, "site": site}


def test_two_sites_are_two_sources_but_a_copy_is_one():
    a, b = "The boat cost nine million euros in the end, twice the plan.", "Officials confirm the boat was twice as expensive as planned."
    def legs(*evidence):
        groups, copied = independent(list(evidence))
        return len(groups), copied
    assert legs(ev(a), ev(b, "b.example")) == (2, False)
    assert legs(ev(a), ev(a, "b.example")) == (1, True)
    assert legs(ev(a), ev(b)) == (1, False)


def test_a_source_counts_only_when_it_says_the_whole_sentence():
    price, budget = ev("The town buys the machine for 185,000 euros."), ev("Library, sorting machine: 185,000 euros, paid once.", "b.example")
    assert judge("The machine costs 185,000 euros.", [price, budget], "yes", False)["state"] == "backed"
    two = judge("The machine costs 185,000 euros and sorts 700 books per hour.", [price, ev("The machine sorted 700 books per hour.", "b.example")], "yes", False)
    assert two["state"] == "one" and "Each source" in two["why"][0]


def test_a_line_that_has_nothing_to_do_with_the_sentence_is_left_out():
    thinks, other = ev("Old beekeeper Tomas Rehn thinks that the farm poison is the cause."), ev("A colony needs about 15 kilograms.", "b.example")
    assert fitting("Tomas Rehn thinks that farm poison is the cause.", [other, thinks]) == [thinks]
    assert fitting("Something else.", [other]) == [other]


def test_a_reason_or_a_speaker_that_is_not_in_the_source_makes_a_sentence_weak():
    offer = ev("Brenner Pools offers to renew the pool for 2.3 million euros.")
    assert state("The plan is good because Brenner Pools offers to renew the pool for 2.3 million euros.", [offer]) == "weak"
    belt = ev("Books without a chip stopped the belt about five times a day.")
    assert state("Workers report that books without a chip stopped the belt about five times a day.", [belt]) == "weak"
    assert judge("The test report states that books without a chip stopped the belt five times a day.", [belt], "yes", False, "", "Test report")["state"] == "one"
    assert state("The belt stopped about five times a day because of books without a chip.", [belt]) == "one"


def state(sentence, evidence, verdict="yes", disputed=False):
    return judge(sentence, evidence, verdict, disputed)["state"]


def test_how_a_sentence_stands():
    fact, other = ev("The boat is 40 metres long."), ev("At 40 metres, the boat is the longest here.", "b.example")
    assert state("The boat is 40 metres long.", []) == "none"
    assert state("The boat is 40 metres long.", [fact]) == "one"
    assert state("The boat is 40 metres long.", [fact, other]) == "backed"
    assert state("The boat is 40 metres long.", [fact, other], disputed=True) == "disputed"
    assert state("The boat is 45 metres long.", [fact, other]) == "weak"
    assert state("The boat is 40 metres long.", [fact], verdict="no") == "weak"
    assert state("The boat is 40 metres long.", [fact], verdict="unknown") == "weak"
    assert state("Local farmers expect good weather.", [fact]) == "weak"


def test_the_code_wins_over_a_model_that_says_yes():
    got = judge("The boat costs 99 euros.", [ev("The boat costs 12 euros.")], "yes", False)
    assert got["state"] == "weak" and "99" in got["why"][0]


def test_another_language_is_not_called_weak_for_its_words():
    assert state("El barco es más largo que el muelle de la ciudad.", [ev("The boat is longer than the quay of the town.")]) == "one"


def test_a_month_or_a_name_that_is_not_in_the_source_makes_a_sentence_weak():
    vote = ev("The vote takes place in May 2026.")
    assert state("The vote is in May 2026.", [vote]) == "one"
    assert state("The vote is in July 2026.", [vote]) == "weak"
    assert state("The vote that Anna Berg wants takes place in May 2026.", [vote]) == "weak"
    assert judge("The vote in Halden takes place in May 2026.", [vote], "yes", False, "Will Halden vote?")["state"] == "one"


def test_the_model_must_be_right_when_it_says_that_words_are_missing():
    line = "Two workers sorted about 350 books per hour together."
    assert accused("Two workers sorted 350 books per hour.", line) == "yes"
    assert accused("Two workers sorted 350 books per hour, which is slow.", line) == "partly"
    assert accused("Two workers sorted 400 books per hour.", line) == "partly"
    assert accused("Two workers never sorted 350 books per hour.", line) == "partly"
    assert accused("Two workers sorted 350 books because they worked together.", line) == "partly"


LINES = [("a", "The repair of the bridge costs 4.8 million euros."), ("b", "The repair of the bridge costs 7.1 million euros."), ("c", "The bar at the bridge is open from 12."),
         ("d", "The council says that the repair costs 7.1 million euros."), ("a", "The repair of the bridge takes eleven months.")]


def test_lines_that_give_another_value_for_the_same_thing_are_compared_first():
    first, second, *_ = [{LINES[a][1], LINES[b][1]} for a, b in pairs(LINES, "What does the repair of the bridge cost?")]
    assert first == {LINES[0][1], LINES[1][1]} and second == {LINES[0][1], LINES[3][1]}


@pytest.mark.parametrize("one, two, ok", [("4.8 million euros", "7.1 million euros", True), ("4.8", "4.8", False), ("4.8 million", "9 million", False), ("the bar", "the bridge", False)])
def test_a_disagreement_must_be_in_the_words_of_the_lines(one, two, ok):
    assert really(LINES[0][1], LINES[1][1], {"first_says": one, "second_says": two}) is ok


def test_all_sources_on_one_side_become_one_disagreement():
    c = {"about": "price of the repair", "first_says": "4.8 million", "second_says": "7.1 million"}
    turned = {"about": "price", "first_says": "7.1 million", "second_says": "4.8 million"}
    [got] = merge([("a1", "b1", c), ("d1", "a1", turned)])
    assert got["a"] == ["a1"] and got["b"] == ["b1", "d1"]
    assert touches("The repair costs 4.8 million euros.", ["a1"], got) and touches("The repair costs 7.1 million.", ["other"], got)
    assert not touches("The repair takes eleven months.", ["a1"], got)


def test_a_bare_number_gets_its_unit_from_the_line():
    assert said("1,200", "It sorts 1,200 books per hour.") == "1,200 books per hour"
    assert said("41,000", "In 2019 the pool had 41,000 visitors.") == "41,000 visitors"
    assert said("May 2026", "The vote is in May 2026.") == "May 2026"


def test_only_the_same_kind_of_value_can_disagree():
    def says(a, b):
        return {"first_says": a, "second_says": b}
    assert not really("The tower was the tallest building until 1930.", "It was the tallest building for 41 years.", says("1930", "41 years"))
    assert not really("Original height without the antennas: 312 metres.", "The tower is 330 metres high.", says("312 metres", "330 metres"))
    assert really("The tower was opened in 1889.", "The tower was opened in 1891.", says("1889", "1891"))


def test_a_not_in_another_part_of_the_line_says_nothing_about_the_sentence():
    line = "In its last full season, 2019, the Halden pool counted 41,000 visitors, so nobody can say that it was not needed."
    assert state("In its last full season, 2019, the Halden pool counted 41,000 visitors.", [ev(line)]) == "one"
    assert state("The Halden pool was needed in 2019.", [ev("In 2019 the Halden pool was not needed, says the town.")]) == "weak"


def test_values_of_another_kind_do_not_disagree():
    def says(a, b):
        return {"first_says": a, "second_says": b}
    renew = "The renewal of the pool costs 2.3 million euros."
    assert not really(renew, "Running the pool costs the town 280,000 euros each year.", says("2.3 million euros", "280,000 euros"))
    assert not really("In 2019 the pool had 41,000 visitors.", "The next pool is 26 kilometres away.", says("41,000 visitors", "26 kilometres"))
    assert really(renew, "The renewal of the pool costs 3.6 million euros.", says("2.3 million euros", "3.6 million euros"))
    assert really("Repeat it every 12 months.", "Repeat it every three years.", says("12 months", "three years"))
    assert really("The pool costs 250,000 euros a year.", "The pool costs 280,000 euros each year.", says("250,000 euros", "280,000 euros"))


def test_fourteen_thousand_is_not_fourteen():
    clash = {"about": "visitors in 2019", "says": ["41,000 visitors", "14,000 visitors"], "a": ["a"], "b": ["b"]}
    assert touches("In 2019 the pool had 14,000 visitors.", ["b"], clash)
    assert not touches("Most visitors were families with children under 14 years.", ["a"], clash)


def test_a_condition_or_a_reason_with_as_that_the_source_does_not_give_makes_a_sentence_weak():
    def why(sentence, quote):
        return judge(sentence, [{"quote": quote, "site": "a"}], "yes", False)["why"]
    small = "With only 480 pupils, Westbrook School is small, so a ban is easy there."
    assert not why("The ban was easy because the school is small with only 480 pupils.", small)
    advice = "The source does not give this advice."
    assert why("Other schools should consider the ban if they are small.", small) == [advice]
    assert why("Other schools should consider the ban only if they are small.", small) == ["The source words do not set this condition.", advice]
    assert why("The immunity lasts for 12 months, as the guide states to repeat the vaccination every 12 months.",
               "Repeat the FeliGuard vaccination every 12 months.") == ["The source words do not give this reason."]
    assert why("The ban works only if the school is small.", "The school is small and the ban works.") == ["The source words do not set this condition."]
    assert not why("The town can pay only if the region gives a third.", "The town can pay for it only if the region gives a third of the money.")


def test_tokio_is_tokyo():
    assert not missing_names("El museo de Tokio abre hoy.", "The museum in Tokyo opens today.")


@pytest.mark.parametrize("sentence, quote", [
    ("The church of Orsa is younger than the church of Malung.", "The church of Orsa is older than the church of Malung."),
    ("Coffee lowers the risk of heart disease.", "Adults who drink coffee have a smaller risk of heart disease."),
    ("The new road led to fewer accidents.", "After the new road opened there were fewer accidents."),
    ("The storm caused the power cut.", "The power cut came when a storm hit the town."),
    ("Tea prevents colds.", "Drinking tea is linked to fewer colds."),
    ("Malung beat Orsa in the final.", "Orsa beat Malung in the final."),
    ("The bus is more expensive than the train.", "The train is more expensive than the bus."),
    ("Entry is free.", "Entry is free only for members."),
    ("The mayor resigned before the vote was held.", "The vote was held before the mayor resigned."),
])
def test_a_false_cause_a_turned_order_and_a_lost_condition_are_seen(sentence, quote):
    assert state(sentence, [ev(quote)]) == "weak"


@pytest.mark.parametrize("sentence, quote", [
    ("The tower of Malung is lower than the tower of Orsa.", "The tower of Orsa is higher than the tower of Malung."),
    ("The leak made the town close the pool.", "The town closed the pool because of a leak."),
    ("Halden closed the pool due to a leak.", "The pool in Halden closed because the basin was leaking."),
    ("Orsa was lent 2 million euros by Malung.", "Malung lent Orsa 2 million euros."),
    ("Feed the colonies in September if they have little honey.", "Feed the colonies in September if they have less than 15 kilograms of honey."),
    ("The baker made a new cake.", "The baker has a new cake."),
    ("People who drink coffee live longer.", "People in Orsa who drink coffee live longer."),
    ("The pool costs more than the library.", "The library costs less than the pool."),
    ("The train is faster than the bus.", "The bus is slower than the train."),
    ("The train is faster than the bus.", "The train is much faster than the old bus."),
    ("The new battery lasts longer than the old one.", "The new battery lasts longer than the old battery."),
    ("The road between Malung and Orsa is closed.", "The road between Orsa and Malung is closed."),
    ("The council reduced the budget by 5 percent.", "The people who sit in the council cut the budget by 5 percent."),
    ("Malung lies 5 km from Orsa.", "Orsa lies 5 km from Malung."),
])
def test_true_causes_and_orders_stand(sentence, quote):
    assert doubts(sentence, [quote]) == []


def test_sources_about_something_else_are_never_extra_proof_also_in_a_short_sentence():
    lines = [ev("The battery repair costs 203 euros a day in all years."), ev("The crew training costs 204 euros a day in all years.", "b.example"), ev("The island school costs 205 euros a day in all years.", "c.example")]
    got = judge("The battery repair costs 203 euros a day.", lines, "yes", False)
    assert (got["state"], got["legs"], got["why"]) == ("one", 1, ["Only one of these sources says the whole sentence."])
