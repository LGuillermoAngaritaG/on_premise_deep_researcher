"""Reads web pages and asks a search engine. Used only when the person turned the web on."""
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
import zlib
from html import unescape
from urllib.parse import parse_qs, parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

from .text import Page, decode, from_file, from_html

NAME = "local-reader"
AGENT = f"Mozilla/5.0 (compatible; {NAME}/1.0)"
MAX_BYTES = 20_000_000
SECONDS = 20
TRACKING = re.compile(r"^(utm_|fbclid$|gclid$|mc_cid$|mc_eid$|ref_src$|igshid$)")


class CannotRead(Exception):
    """The reason is written for the person."""


class NoConnection(CannotRead):
    """Nobody answered at all. It can be this computer that is offline, so it is worth asking again."""


def address_key(url: str) -> str:
    """The same page under slightly different addresses gets one key."""
    p = urlsplit(url.strip())
    host = (p.hostname or "").lower().removeprefix("www.")
    port = f":{p.port}" if p.port and p.port not in (80, 443) else ""
    query = urlencode(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING.match(k.lower())))
    return f"{host}{port}{p.path.rstrip('/') or '/'}" + (f"?{query}" if query else "")


def site_of(url: str) -> str:
    return (urlsplit(url).hostname or url).lower().removeprefix("www.")


def can_open(url: str) -> bool:
    """A link can be broken on purpose, so that a program breaks on it."""
    try:
        p = urlsplit(url)
        return p.scheme in ("http", "https") and bool(p.hostname) and p.port != 0
    except ValueError:
        return False


def robots_allow(rules: str, url: str) -> bool:
    """What the robots.txt of a site says about one address (RFC 9309): the longest rule that fits wins."""
    groups, agents, open_group = {}, [], False
    for row in rules.splitlines():
        key, _, value = row.split("#")[0].partition(":")
        key, value = key.strip().lower(), value.strip()
        if key == "user-agent":
            if not open_group:
                agents = []
            open_group = True
            agents.append(value.lower())
            groups.setdefault(value.lower(), [])
        elif key in ("allow", "disallow"):
            open_group = False
            for a in agents:
                if value:
                    groups[a].append((value, key == "allow"))
    mine = groups.get(NAME, groups.get("*", []))
    p = urlsplit(url)
    path = (p.path or "/") + (f"?{p.query}" if p.query else "")
    fits = [(len(rule), ok) for rule, ok in mine
            if re.match(".*".join(re.escape(part) for part in rule.removesuffix("$").split("*")) + ("$" if rule.endswith("$") else ""), path)]
    return max(fits)[1] if fits else True


def _outside(ip) -> bool:
    if ip.version == 6 and ip in NAT64:  # an old address written as a new one
        ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
    return ip.is_global and not ip.is_multicast


NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _own(mine: str, other: str) -> bool:
    """A site knows the public address of its visitor and can send the visitor back home with it."""
    a, b = (ipaddress.ip_address(x.split("%")[0]) for x in (mine, other))
    return a == b or a.version == b.version == 6 and int(a) >> 64 == int(b) >> 64


def _public_ip(host: str, port: int) -> str:
    """Look the name up once and use that answer, so it cannot change to an inside address later."""
    try:
        found = {i[4][0] for i in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)}
    except (OSError, UnicodeError):
        raise NoConnection("This site could not be found.") from None
    if not found or not all(_outside(ipaddress.ip_address(a.split("%")[0])) for a in found):
        raise CannotRead("This address is inside your own network, so it was not opened.")
    return sorted(found, key=lambda a: ":" in a)[0]


def _request(url: str, guarded: bool, headers: dict | None = None, body: bytes | None = None):
    """One request, without following a redirect. Returns status, headers and at most MAX_BYTES of body."""
    p = urlsplit(url) if can_open(url) else None
    if not p or p.username:
        raise CannotRead("This address cannot be opened.")
    port = p.port or (443 if p.scheme == "https" else 80)
    if guarded and port not in (80, 443, 8080, 8443):
        raise CannotRead("This address uses an unusual port, so it was not opened.")
    ip = _public_ip(p.hostname, port) if guarded else p.hostname
    end = time.monotonic() + SECONDS
    conn = http.client.HTTPConnection(p.hostname, port, timeout=SECONDS)
    try:
        try:
            conn.sock = socket.create_connection((ip, port), SECONDS)
        except OSError:
            raise NoConnection("This site does not answer.") from None
        if guarded and _own(conn.sock.getsockname()[0], ip):
            raise CannotRead("This address is inside your own network, so it was not opened.")
        if p.scheme == "https":
            conn.sock = ssl.create_default_context().wrap_socket(conn.sock, server_hostname=p.hostname)
        path = quote(p.path or "/", safe="/%:@!$&'()*+,;=~-._") + (f"?{quote(p.query, safe='=&%+:/?@!$,;~-._')}" if p.query else "")
        conn.request("POST" if body is not None else "GET", path, body,
                     {"User-Agent": AGENT, "Accept-Encoding": "gzip", "Accept": "text/html,application/pdf,text/plain;q=0.9,*/*;q=0.5",
                      "Accept-Language": "en,*;q=0.5"} | (headers or {}))
        r = conn.getresponse()
        unzip = zlib.decompressobj(31) if r.headers.get("Content-Encoding", "").lower() == "gzip" else None
        out = bytearray()
        while chunk := r.read1(65536):
            out += unzip.decompress(chunk, MAX_BYTES + 1) if unzip else chunk
            if len(out) > MAX_BYTES:
                raise CannotRead("This page is too big.")
            if time.monotonic() > end:
                raise CannotRead("This site was too slow.")
        return r.status, r.headers, bytes(out)
    except TimeoutError:
        raise CannotRead("This site was too slow.") from None
    except ssl.SSLError:
        raise CannotRead("The security certificate of this site could not be checked, so it was not opened.") from None
    except (OSError, http.client.HTTPException, zlib.error, ValueError):
        raise CannotRead("The connection to this site broke.") from None
    finally:
        conn.close()


class Web:
    """The real web. `engine` is the address of a SearXNG server, or empty for DuckDuckGo."""

    def __init__(self, engine: str = ""):
        self.engine = engine.strip().rstrip("/")
        self.hosts: dict[str, threading.Semaphore] = {}
        self.robots: dict[str, str] = {}
        self.asking: dict[str, threading.Lock] = {}
        self.refused = False  # the search engine asked us to stop, so no more searches in this run
        self.lock = threading.Lock()

    @property
    def engine_name(self) -> str:
        return site_of(self.engine) if self.engine else "duckduckgo.com"

    def search(self, query: str) -> list[dict]:
        try:
            return self._search(query)
        except NoConnection:
            raise NoConnection(f"There is no connection to {self.engine_name}. Look at the internet connection of this computer.") from None

    def _search(self, query: str) -> list[dict]:
        if self.engine:
            status, _, body = _request(f"{self.engine}/search?{urlencode({'q': query, 'format': 'json'})}", False)
            if status != 200:
                raise CannotRead(f"The search server answered {status}. It must allow the json format.")
            try:
                found = json.loads(body).get("results", [])
            except ValueError:
                raise CannotRead("The search server did not answer in json.") from None
            return [{"url": r["url"], "title": str(r.get("title") or r["url"])[:200]} for r in found if can_open(str(r.get("url", "")))][:10]
        if self.refused:
            raise CannotRead("DuckDuckGo refuses more searches from programs now. Wait some minutes, or use your own SearXNG server.")
        status, _, body = _request("https://html.duckduckgo.com/html/", True,
                                   {"Content-Type": "application/x-www-form-urlencoded"}, urlencode({"q": query}).encode())
        if status != 200:
            self.refused = status in (202, 403, 418, 429)
            raise CannotRead("DuckDuckGo did not answer the search. Wait some minutes and try again, or use your own SearXNG server.")
        return parse_duckduckgo(decode(body))

    def ask_robots(self, url: str):
        """Sites can say that programs are not welcome. That is respected, also after a redirect."""
        p = urlsplit(url)
        site = f"{p.scheme}://{p.netloc}"
        with self.lock:
            asking = self.asking.setdefault(site, threading.Lock())
        with asking:
            if site not in self.robots:
                where, status, body = site + "/robots.txt", 0, b""
                for _ in range(4):
                    status, headers, body = _request(where, True)
                    if status not in (301, 302, 303, 307, 308) or not headers.get("Location"):
                        break
                    where = urljoin(where, headers["Location"])
                # no such file means yes; a broken server means no, as the standard says
                self.robots[site] = decode(body[:500_000]) if status == 200 else "" if status < 500 else "User-agent: *\nDisallow: /"
        if not robots_allow(self.robots[site], url):
            raise CannotRead("This site asks programs not to read this page (robots.txt), so it was not opened.")

    def read(self, url: str) -> tuple[str, Page]:
        """Returns the final address and the text."""
        try:
            return self._read(url)
        except CannotRead:
            raise
        except Exception:  # a page can be broken in many ways, also on purpose; the others are still read
            raise CannotRead("This page is broken, so it could not be read.") from None

    def _read(self, url: str) -> tuple[str, Page]:
        if not can_open(url):
            raise CannotRead("This address cannot be opened.")
        with self.lock:
            gate = self.hosts.setdefault(site_of(url), threading.Semaphore(2))
        with gate:
            cookies = {}  # some sites send the reader back to the same page with a cookie; it is forgotten after this page
            for _ in range(6):
                self.ask_robots(url)
                mine = cookies.setdefault(urlsplit(url).netloc, {})
                status, headers, body = _request(url, True, {"Cookie": "; ".join(f"{k}={v}" for k, v in mine.items())} if mine else None)
                mine.update(c.split(";")[0].strip().split("=", 1) for c in headers.get_all("Set-Cookie") or [] if "=" in c.split(";")[0])
                if status in (301, 302, 303, 307, 308) and headers.get("Location"):
                    url = urljoin(url, headers["Location"])
                    continue
                break
            else:
                raise CannotRead("This page sends the reader in circles.")
        if status in (401, 402, 403, 429, 451):
            raise CannotRead(f"This site refused to show the page to a program (answer {status}).")
        if status != 200:
            raise CannotRead(f"This page is not there (answer {status}).")
        kind = headers.get_content_type()
        if kind == "application/pdf" or body[:5] == b"%PDF-":
            try:
                page = from_file(urlsplit(url).path.rsplit("/", 1)[-1] or "file.pdf", body)
            except Exception as e:
                raise CannotRead(str(e) if isinstance(e, ValueError) else "This PDF could not be opened.") from None
        elif kind in ("text/html", "application/xhtml+xml"):
            page = from_html(decode(body, headers.get_content_charset() or ""))
        elif kind.startswith("text/"):
            page = from_file(url.rsplit("/", 1)[-1] or url, body)
        else:
            raise CannotRead("This is not a page with text.")
        if wall := blocked(f"{page.title}\n{page.text}"):
            raise CannotRead(wall)
        if len(page.text) < 80:
            raise CannotRead("There is almost no text on this page. It may need a real browser.")
        return url, page


HUMAN = re.compile(r"verify (?:that )?you are (?:a )?human|are you a robot|unusual traffic|complete the captcha|checking your browser|just a moment|"
                   r"access denied|enable javascript|javascript is (?:disabled|required)|please enable js|client challenge|required part of this site couldn.t load|activa(?:r)? javascript", re.I)
WALL = re.compile(r"cookies?|consent|gdpr|datenschutz", re.I)
PAY = re.compile(r"subscribe to (?:read|continue)|subscribers only|sign in to (?:read|continue)|create (?:a free|an) account to|suscríbete para (?:leer|seguir)", re.I)


def blocked(text: str) -> str:
    """A page that is only a door, not the text behind it. A long page that also has such words is fine."""
    if len(text) < 1500 and HUMAN.search(text):
        return "This site wants a real browser or a human check, so the page was not read."
    if len(text) < 2500 and len(WALL.findall(text)) >= 4:
        return "This site showed only its cookie question, not the page."
    if len(text) < 1500 and PAY.search(text):
        return "This page is only for people with an account."
    return ""


def parse_duckduckgo(source: str) -> list[dict]:
    out = []
    for m in re.finditer(r'<a\b([^>]*\bclass="[^"]*\bresult__a\b[^"]*"[^>]*)>(.*?)</a>', source, re.S):
        href = re.search(r'\bhref="([^"]+)"', m[1])
        if not href:
            continue
        url = unescape(href[1])
        p = urlsplit(url)
        if p.path == "/l/":
            url = parse_qs(p.query).get("uddg", [""])[0]
        elif p.path == "/y.js":  # an advertisement
            continue
        if can_open(url) and "duckduckgo.com/y.js" not in url:
            out.append({"url": urlunsplit(urlsplit(url)), "title": unescape(re.sub(r"<[^>]+>", "", m[2])).strip()[:200]})
    return out[:10]
