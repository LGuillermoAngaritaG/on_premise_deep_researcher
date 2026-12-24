"""Nothing is lost when the connection goes away, and nothing looks finished when it is not."""
from conftest import ObedientModel, SmallWeb, engine_with, finish, sentences

from deep_researcher.web import NoConnection

PAGE = "<p>" + "The tower is 90 metres high in every season of the year. " * 3 + "</p>"
PAGES = {f"https://{n}.example/": PAGE for n in "abc"}


class Cable(SmallWeb):
    """A web with a cable that can be pulled out."""
    searching = reading = True

    def search(self, query):
        if not self.searching:
            raise NoConnection("There is no connection to test.")
        return super().search(query)

    def read(self, url):
        if not self.reading:
            raise NoConnection("This site could not be found.")
        return super().read(url)


def test_no_connection_stops_the_run_with_the_reason_and_it_goes_on_later(store):
    for off in ("searching", "reading"):
        web = Cable({u.replace("example", f"{off}.example"): p for u, p in PAGES.items()})
        setattr(web, off, False)
        engine = engine_with(store, ObedientModel(), web)
        run = engine.start("How high is the tower?", True)
        info = finish(store, run)
        assert info["state"] == "stopped" and "connection" in info["reason"], off
        setattr(web, off, True)
        engine.go(run)
        assert finish(store, run)["state"] == "done"
        assert sentences(store, run)["q1-0"]["state"] == "one"


def test_one_page_that_does_not_answer_does_not_stop_the_run(store):
    class OneDown(Cable):
        def read(self, url):
            self.reading = "a." not in url
            return super().read(url)
    run = engine_with(store, ObedientModel(), OneDown(PAGES)).start("How high is the tower?", True)
    assert finish(store, run)["state"] == "done"
    assert sorted(s["state"] for s in store.items(run, "source")) == ["failed", "open", "open"]


def test_with_files_the_run_goes_on_without_the_web(store):
    from deep_researcher.text import from_file
    store.save_page("f1", [], "t.txt", "t.txt", from_file("t.txt", b"The tower is 90 metres high. It was built in 1932 by the town."), "file", shelf=True)
    web = Cable(PAGES)
    web.searching = False
    run = engine_with(store, ObedientModel(), web).start("How high is the tower?", True)
    info = finish(store, run)
    assert info["state"] == "done" and "connection" in info["trouble"] and "q1-0" in sentences(store, run)


def test_two_reports_at_once_over_the_same_pages(store):
    web = SmallWeb(PAGES)
    engine = engine_with(store, ObedientModel(), web)
    runs = [engine.start("How high is the tower?", True), engine.start("When was the tower built?", True)]
    for run in runs:
        assert finish(store, run)["state"] == "done" and "q1-0" in sentences(store, run)
    assert len(web.reads) == len(set(web.reads)) == 3
