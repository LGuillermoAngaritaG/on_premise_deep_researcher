import gzip
import http.server
import threading

import pytest

from deep_researcher import web
from deep_researcher.web import CannotRead, Web, address_key, parse_duckduckgo


def test_one_page_has_one_key():
    same = ["https://www.Site.com/a/?b=2&a=1&utm_source=x#top", "http://site.com/a?a=1&b=2", "https://site.com:443/a?a=1&b=2&fbclid=9"]
    assert len({address_key(u) for u in same}) == 1
    assert address_key("https://site.com/a?a=2") != address_key("https://site.com/a?a=1")


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost/", "http://[::1]/", "http://169.254.169.254/latest/meta-data", "http://10.0.0.1/",
                                 "http://192.168.1.1/", "http://0.0.0.0/", "http://2130706433/", "file:///etc/passwd", "ftp://a.example/", "http://user:pw@a.example/",
                                 "http://[::ffff:127.0.0.1]/", "https://example.com:22/"])
def test_a_page_can_never_point_inside_the_network(url, monkeypatch):
    monkeypatch.setattr(web.socket, "create_connection", lambda *a: pytest.fail("it tried to connect"))
    with pytest.raises(CannotRead):
        Web().read(url)


@pytest.fixture
def site(monkeypatch):
    """A small site on this computer that plays the outside world."""
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            answer = pages.get(self.path, (404, {}, b""))
            status, headers, body = answer(self.headers) if callable(answer) else answer
            self.send_response(status)
            for k, v in headers.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)
    pages = {}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
    port = server.server_address[1]

    def connect(addr, *a):
        s = web.socket.socket()
        s.settimeout(5)
        s.connect(("127.0.0.1", port))
        return s

    def resolve(host, *a, **k):
        return [(0, 0, 0, "", ("93.184.215.14" if host.endswith(".example") else "10.0.0.7", 0))]
    monkeypatch.setattr(web.socket, "getaddrinfo", resolve)
    monkeypatch.setattr(web.socket, "create_connection", connect)
    yield pages
    server.shutdown()


HTML = {"Content-Type": "text/html; charset=utf-8"}


def test_reads_a_page_through_a_redirect_and_gzip(site):
    site["/old"] = (302, {"Location": "/new"}, b"")
    site["/new"] = (200, HTML | {"Content-Encoding": "gzip"}, gzip.compress(("<title>T</title><p>" + "Good words. " * 20 + "</p>").encode()))
    url, page = Web().read("http://good.example/old")
    assert url == "http://good.example/new" and page.title == "T" and page.text.startswith("Good words.")


def test_a_redirect_to_the_inside_is_refused(site):
    site["/"] = (302, {"Location": "http://router.local/admin"}, b"")
    with pytest.raises(CannotRead, match="inside your own network"):
        Web().read("http://good.example/")


def test_a_small_file_that_unpacks_to_a_giant_is_refused(site):
    site["/"] = (200, HTML | {"Content-Encoding": "gzip"}, gzip.compress(b"a" * 30_000_000))
    with pytest.raises(CannotRead, match="too big"):
        Web().read("http://good.example/")


@pytest.mark.parametrize("answer, reason", [((403, HTML, b""), "refused to show"), ((404, HTML, b""), "not there"), ((200, HTML, b"<p>Hi</p>"), "almost no text"),
                                            ((200, {"Content-Type": "image/png"}, b"x" * 500), "not a page with text"), ((302, {"Location": "/"}, b""), "in circles"),
                                            ((200, HTML, b"<p>Just a moment... Checking your browser before you go on to this site.</p>"), "human check"),
                                            ((200, HTML, ("<p>We use cookies. " + "Accept all cookies or manage your cookie consent here. " * 4 + "</p>").encode()), "cookie question"),
                                            ((200, HTML, ("<p>" + "A nice start of the story. " * 5 + "Subscribe to continue.</p>").encode()), "with an account")])
def test_the_reason_is_said_in_words(site, answer, reason):
    site["/"] = answer
    with pytest.raises(CannotRead, match=reason):
        Web().read("http://good.example/")


def test_search_results_are_read_and_advertisements_are_not():
    page = """<a rel="nofollow" class="result__a" href="https://duckduckgo.com/y.js?ad_domain=shop.example&u3=x">Buy</a>
    <h2><a rel="nofollow" class="result__a" href="//duckduckgo.com/l/?uddg=https%3A%2F%2Fa.example%2Fb%3Fc%3D1&amp;rut=99">One &amp; <b>two</b></a></h2>
    <a class="result__a" href="https://b.example/">Three</a><a class="result__snippet" href="https://c.example/">no</a>"""
    assert parse_duckduckgo(page) == [{"url": "https://a.example/b?c=1", "title": "One & two"}, {"url": "https://b.example/", "title": "Three"}]


def test_own_search_server(site):
    site["/search?q=tower&format=json"] = (200, {"Content-Type": "application/json"}, b'{"results": [{"url": "https://a.example/", "title": "A"}, {"title": "no address"}]}')
    assert Web("http://search.local").search("tower") == [{"url": "https://a.example/", "title": "A"}]


RULES = """User-agent: BadBot
Disallow: /

User-agent: *
Disallow: /private
Allow: /private/open
Disallow: /*.pdf$
Disallow: /search?"""


@pytest.mark.parametrize("path, ok", [("/", True), ("/private/x", False), ("/private/open/y", True), ("/a/b.pdf", False), ("/a/b.pdf?x=1", True), ("/search?q=1", False), ("/searching", True)])
def test_robots_rules(path, ok):
    assert web.robots_allow(RULES, "https://a.example" + path) is ok
    assert web.robots_allow("", "https://a.example" + path)


def test_robots_rules_for_us_by_name():
    assert not web.robots_allow("User-agent: *\nAllow: /\n\nUser-agent: local-reader\nDisallow: /", "https://a.example/x")
    assert not web.robots_allow("User-agent: one\nUser-agent: *\nDisallow: /x", "https://a.example/x")


def test_a_site_that_refuses_robots_is_not_opened(site):
    site["/robots.txt"] = (200, {"Content-Type": "text/plain"}, b"User-agent: *\nDisallow: /secret")
    site["/secret"] = site["/old"] = (200, HTML, b"<p>" + b"Words of the page. " * 20 + b"</p>")
    with pytest.raises(CannotRead, match="asks programs not to"):
        Web().read("http://good.example/secret")
    assert Web().read("http://good.example/old")
    site["/old"] = (302, {"Location": "/secret"}, b"")
    with pytest.raises(CannotRead, match="asks programs not to"):
        Web().read("http://good.example/old")


def test_a_search_engine_that_says_stop_is_not_asked_again(monkeypatch):
    asked = []
    monkeypatch.setattr(web, "_request", lambda *a, **k: asked.append(1) or (202, {}, b""))
    w = Web()
    for _ in range(3):
        with pytest.raises(CannotRead):
            w.search("tower")
    assert len(asked) == 1


def test_a_site_that_sends_the_reader_back_with_a_cookie_is_read(site):
    text = b"<p>" + b"The tower is 90 metres high in every season of the year. " * 3 + b"</p>"
    site["/a"] = lambda asked: (200, HTML, text) if "seen=1" in (asked["Cookie"] or "") else (302, {"Location": "/a", "Set-Cookie": "seen=1; Path=/"}, b"")
    assert "90 metres" in Web().read("http://a.example/a")[1].text


def test_a_door_is_not_a_page(site):
    site["/a"] = (200, HTML, b"<title>Client Challenge</title><p>A required part of this site couldn\xe2\x80\x99t load. Please check your connection or try a different browser.</p>")
    with pytest.raises(CannotRead):
        Web().read("http://a.example/a")
