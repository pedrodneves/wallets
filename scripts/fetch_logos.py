#!/usr/bin/env python3
"""
fetch_logos.py -- keeps every wallet's logo up to date, so each listing
appears on the site with its own icon instead of the two-letter monogram.

The sync action runs this through `build_data.py --fetch-logos`, so a new or
changed logo lands in the same commit as the data. It can also be run by
hand (see Usage). <slug> below is the listing's wallet-name.

For each wallet, in this order:
    1. Its own logo, sent with its listing as logos/<slug>.png in
       canton-foundation/wallets. It is used whenever it is new or has
       changed, and replaces any other logo the wallet had here.
    2. A logo already set in this repo, by hand or by an earlier run: an
       entry in assets/logos/logos.json, or a file named after the wallet
       (assets/logos/<slug>.png, .svg, ...). It is left alone.
    3. Otherwise, one looked up on the web. The first icon that works is used:
         a. the App Store app the wallet's website links to
         b. the Google Play app the website links to
         c. icons the website declares (apple-touch-icon, web app manifest,
            <link rel="icon">), then /apple-touch-icon.png and /favicon.ico
         d. the Chrome Web Store extension the website links to
         e. the page's preview image (og:image), only when it is square
         f. a store app that only shares the website's domain (see below)
       Within each of these, an app icon that fills its square beats a bare
       mark found first (a favicon never does). Placeholder icons that web
       frameworks ship (Next.js, Create React App) are never used.
       A store app is the wallet's own when it carries the wallet's name,
       when the listing's website is the app's store page, or when it links
       back to the website. If the website is one page of a bigger site
       (say example.com/wallet), an app that only links back to that site is
       more likely the company's other product, so it comes last (f). When
       the website is a page on a shared platform (a store, GitHub,
       Telegram, ...), that platform's own icons (c) are not used. An icon
       must be at least 120 px, and not a smaller one enlarged. SVG icons
       are never used: an SVG can carry script, and nothing fetched here is
       looked at by a person before it goes live.
A wallet whose logos.json entry is null keeps its monogram.

Every logo saved here is a 256 x 256 opaque PNG that fills its tile, like
the hand-picked ones. An icon with a transparent background gets a solid
square behind it: the colour of its own edge when it is a badge (a circle, a
rounded square), otherwise a colour it stands out against.

Every download, each wallet's lookup and the whole run have time limits, so
a slow website can't hold up the sync; whatever doesn't finish is tried again
on the next run. Only public internet addresses are fetched, on the usual
ports, and each address is checked as it is connected to.

What it writes:
    assets/logos/<slug>.png      the logo
    assets/logos/logos.json      "<slug>": {"src": "<slug>.png", "fill": true,
                                  "source": "<where it came from>", "fetched": "<date>"}
                                  and, for a wallet's own logo, "submitted": "<fingerprint>"

Usage:
    pip install pillow
    python3 scripts/fetch_logos.py                    # wallets in data.json without a logo
    python3 scripts/fetch_logos.py --src ../wallets   # also bring in logos sent with listings
    python3 scripts/fetch_logos.py --only console-wallet --force --out-dir /tmp/logos
                                                      # look one up again, saving it elsewhere
"""

import argparse          # reads command-line options
import codecs            # tells ordinary charsets from other codecs
import datetime          # dates each logo it adds
import hashlib           # fingerprints the logos sent with listings
import http.client       # web connections, made only to checked addresses
import io                # lets Pillow read downloaded bytes
import ipaddress         # tells public internet addresses from private ones
import json              # reads data.json, logos.json, manifests, store lookups
import os                # path handling
import re                # finds store links, icon sizes and colours
import socket            # looks up a host's addresses and connects to them
import sys               # prints safely whatever a website sends
import threading         # puts a time limit on each wallet's lookup
import time              # time limits
import urllib.error      # HTTP error codes
import urllib.parse      # resolves relative links
import urllib.request    # downloads pages and images
import warnings          # turns Pillow's "huge image" warning into an error
from html.parser import HTMLParser   # reads <link> and <meta> tags

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageStat   # Pillow: pip install pillow

# assets/logos/ in this repo: the logo files and logos.json.
LOGOS_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "assets", "logos"))
# File types a logo set by hand can have, as <slug>.<type> in assets/logos/.
LOGO_TYPES = ("png", "svg", "webp", "jpg", "jpeg")
# Where a wallet's own logo sits in canton-foundation/wallets, and its link.
SUBMITTED_DIR = "logos"
SUBMITTED_URL = "https://github.com/canton-foundation/wallets/blob/main/"
SAFE_SLUG = re.compile(r"[a-z0-9][a-z0-9-]*")

USER_AGENT = "Mozilla/5.0 (compatible; CantonWalletDirectory/1.0; +https://wallets.canton.foundation)"
TIMEOUT = 10                     # seconds a connection may stay silent
REQUEST_TIME = 20                # seconds one download may take in all
WALLET_TIME = 60                 # seconds one wallet's web lookup may take
RUN_TIME = 8 * 60                # seconds: no web lookup starts after this
MAX_PAGE = 4 * 1024 * 1024       # bytes: a web page or store page
MAX_JSON = 512 * 1024            # bytes: a web app manifest or App Store lookup
MAX_IMAGE = 8 * 1024 * 1024      # bytes: one icon
MAX_ICONS = 8                    # a website's own icons tried, at most
MAX_MANIFESTS = 2                # web app manifests read, at most
MIN_SIZE = 120                   # px: smallest icon used (tiles are up to 68 px, twice that on sharp screens)
OUT_SIZE = 256                   # px: logos are saved this size, like the hand-picked ones

# The only formats Pillow may open. Anything else (EPS, PDF, ...) is refused
# before it is read: Pillow's EPS reader, for one, runs Ghostscript.
IMAGE_FORMATS = ["PNG", "JPEG", "ICO", "WEBP", "GIF", "BMP"]
MAX_SIDE = 4096                  # px: the biggest image opened is MAX_SIDE x MAX_SIDE
Image.MAX_IMAGE_PIXELS = MAX_SIDE * MAX_SIDE
warnings.simplefilter("error", Image.DecompressionBombWarning)

# Sites whose pages belong to many people. A wallet whose website is one of
# their pages would otherwise get the site's own icon (GitHub's, Telegram's).
PLATFORM_HOSTS = {
    "apps.apple.com", "itunes.apple.com", "play.google.com", "chromewebstore.google.com",
    "chrome.google.com", "addons.mozilla.org", "microsoftedge.microsoft.com",
    "github.com", "gitlab.com", "bitbucket.org", "t.me", "telegram.me", "telegram.org",
    "medium.com", "notion.so", "linktr.ee", "x.com", "twitter.com", "discord.com", "discord.gg",
    "youtube.com", "linkedin.com", "facebook.com", "instagram.com", "reddit.com",
}
# On the public internet, but not to be fetched: the address through which
# cloud machines (GitHub's runners among them) talk to their host.
BLOCKED_ADDRESSES = {ipaddress.ip_address("168.63.129.16")}
WEB_PORTS = {None, 80, 443}      # the only ports fetched (None: the scheme's own)

# Links to a store listing, wherever they sit in the page (often inside a
# script as JSON). Each captures what identifies the app. Every repeat is
# bounded, so a hostile page can't make them slow.
APP_STORE_LINK = re.compile(
    r"(?:apps|itunes)\.apple\.com/(?:([a-z]{2})/)?app/(?:[^/\s\"'<>?#]{1,200}/)?(?:id)?(\d{5,12})(?!\d)", re.I)
PLAY_LINK = re.compile(
    r"play\.google\.com/store/apps/details\?(?:[^\s\"'<>#]{0,300}?[&;])?id=([A-Za-z][A-Za-z0-9_.]{0,150})")
CHROME_LINK = re.compile(
    r"chrome(?:webstore)?\.google\.com/(?:webstore/)?detail/(?:[^/\s\"'<>?#]{1,200}/)?([a-p]{32})(?![a-z])")
ICON_SIZE = re.compile(r"(?<!\d)(\d{1,5})\s{0,3}[xX×]\s{0,3}(\d{1,5})(?!\d)")

# Icons web frameworks ship as placeholders (sha256 of the file, first 16
# hex digits). A site that never replaced one would get the framework's logo.
PLACEHOLDER_ICONS = {
    "2b8ad2d33455a8f7",          # Next.js favicon.ico, create-next-app 12.3 to 16.3 (Vercel's triangle)
    "c386396ec70db360",          # Create React App logo192.png (the React atom)
    "9ea4f4da7050c0cc",          # Create React App logo512.png
    "15d08b02d78823c1",          # Create React App logo192.png, green (react-scripts 3.1.2 and 3.2.0)
    "6c9a88867fefa248",          # Create React App logo512.png, green (react-scripts 3.1.2 and 3.2.0)
}

WHITE, NEAR_BLACK = (255, 255, 255), (17, 17, 17)
MARK = "on a plain square"       # how a bare mark is turned into a tile


class Skip(Exception):
    """A page or an icon that can't be used; the message says why."""


# ---- Small helpers ---------------------------------------------------------

def short(url, n=80):
    """A URL cut down for log lines."""
    url = str(url)
    return url if len(url) <= n else url[:n - 1] + "…"


def clean(text, n=300):
    """Text that may come from a website, made safe for the log and the run
    summary: no control or direction characters (which could fake log lines
    or GitHub workflow commands), no unpaired surrogates (which can't be
    printed), and at most n characters."""
    text = re.sub(r"[\x00-\x1f\x7f-\x9f​-‏ -‮⁦-⁩]", " ", str(text))
    text = text.replace("::", ": :").replace("##[", "# #[")
    return short(text.encode("utf-8", "backslashreplace").decode("utf-8"), n)


def unique(items):
    """items without repeats, in first-seen order."""
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def squash(name):
    """'Ledger Wallet™' -> 'ledgerwallet', for comparing names."""
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def names_match(ours, theirs):
    """True when one name contains the other ('Loop' and 'Loop Wallet')."""
    ours, theirs = squash(ours), squash(theirs)
    return bool(ours and theirs) and (ours in theirs or (len(theirs) >= 4 and theirs in ours))


def host_of(url):
    """The host name in a URL, lower case; '' if there is none."""
    try:
        return (urllib.parse.urlsplit(str(url)).hostname or "").lower()
    except ValueError:
        return ""


def site_of(host):
    """The registered part of a host name: 'wallet.looptech.io' ->
    'looptech.io', 'www.example.co.uk' -> 'example.co.uk'."""
    labels = str(host or "").lower().rstrip(".").split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ("co", "com", "net", "org", "gov", "edu", "ac"):
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def is_platform(url):
    """True for a page on a site of many people's pages (PLATFORM_HOSTS)."""
    host = host_of(url)
    return (host[4:] if host.startswith("www.") else host) in PLATFORM_HOSTS


def parse_sizes(sizes):
    """'180x180' -> 180, '16x16 32x32' -> 32, '' or 'any' -> 0 (not stated)."""
    found = [min(int(w), int(h)) for w, h in ICON_SIZE.findall(str(sizes or "")[:200])]
    return max(found, default=0)


def parse_colour(text):
    """'#1a2b3c', '#abc' or 'rgb(1, 2, 3)' -> (r, g, b); anything else -> None."""
    text = str(text or "").strip().lower()
    if text in ("white", "black"):
        return WHITE if text == "white" else (0, 0, 0)
    m = re.fullmatch(r"#([0-9a-f]{3,8})", text)
    if m and len(m.group(1)) in (3, 4, 6, 8):
        digits = m.group(1)
        digits = "".join(c * 2 for c in digits[:3]) if len(digits) <= 4 else digits[:6]
        return tuple(int(digits[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*(?:,[^)]*)?\)", text)
    if m:
        return tuple(min(255, int(v)) for v in m.groups())
    return None


def contrast(colour_a, colour_b):
    """WCAG contrast ratio of two colours: 1 (none) to 21 (black on white)."""
    def luminance(colour):
        def linear(v):
            v /= 255
            return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
        r, g, b = (linear(v) for v in colour[:3])
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    high, low = sorted((luminance(colour_a), luminance(colour_b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def background_for(ink, colours):
    """The first colour ink stands out against: the site's own colours first,
    then white, then near-black."""
    options = [c for c in colours if c] + [WHITE, NEAR_BLACK]
    for colour in options:
        if contrast(colour, ink) >= 3:
            return colour
    return max((WHITE, NEAR_BLACK), key=lambda c: contrast(c, ink))


def with_time_limit(seconds, func, *args):
    """func(*args), or Skip if it takes longer than seconds. It is then left
    to finish on its own, and whatever it returns is thrown away."""
    outcome = {}

    def run():
        try:
            outcome["value"] = func(*args)
        except BaseException as e:      # handed to the caller below
            outcome["error"] = e

    worker = threading.Thread(target=run, daemon=True)
    worker.start()
    worker.join(seconds)
    if worker.is_alive():
        raise Skip(f"gave up after {seconds} s")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


# ---- Fetching --------------------------------------------------------------

def check_url(url):
    """Refuse anything but a plain http(s) address on the usual port. Where
    its name leads is checked as it is connected to (connect_public)."""
    try:
        parts = urllib.parse.urlsplit(url)
        port = parts.port
    except (ValueError, TypeError, AttributeError):
        raise Skip(f"bad address {short(url)}")
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise Skip(f"not a web address: {short(url)}")
    if "@" in parts.netloc or "%" in parts.netloc or port not in WEB_PORTS:
        raise Skip(f"not a plain web address: {short(url)}")


def public_addresses(host, port):
    """Where host can be reached, from one lookup; Skip unless every address
    is on the public internet, so a listing can't point this at the machine
    it runs on or at a private network."""
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError):
        raise Skip(f"can't find {host}")
    for info in infos:
        address = ipaddress.ip_address(info[4][0].split("%")[0])
        if not address.is_global or address in BLOCKED_ADDRESSES:
            raise Skip(f"{host} is not on the public internet")
    return infos


def connect_public(address, timeout=None, source_address=None):
    """Connect to one of the addresses public_addresses checked, so a name
    can't point somewhere else by the time it is connected to."""
    host, port = address
    error = OSError(f"can't connect to {host}")
    for family, kind, proto, _, sockaddr in public_addresses(host, port):
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout)
            sock.connect(sockaddr)
            return sock
        except OSError as e:
            sock.close()
            error = e
    raise error


class _PublicHTTPConnection(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_public


class _PublicHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = connect_public


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def do_open(self, http_class, req, **kwargs):
        return super().do_open(_PublicHTTPConnection, req, **kwargs)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def do_open(self, http_class, req, **kwargs):
        return super().do_open(_PublicHTTPSConnection, req, **kwargs)


class _CheckedRedirects(urllib.request.HTTPRedirectHandler):
    """Follows up to 5 redirects, checking each new address like the first.
    What a redirect response carries is never read."""
    max_redirections = 5

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        fp.close()
        check_url(newurl)
        # Every request here is a GET, for which 308 means the same as 307;
        # Pythons before 3.11 only know 307.
        return super().redirect_request(req, fp, 307 if code == 308 else code, msg, headers, newurl)

    http_error_308 = urllib.request.HTTPRedirectHandler.http_error_302


# Only http and https, never through a proxy, always to checked addresses.
_OPENER = urllib.request.OpenerDirector()
for _handler in (_PublicHTTPHandler(), _PublicHTTPSHandler(), _CheckedRedirects(),
                 urllib.request.HTTPDefaultErrorHandler(), urllib.request.HTTPErrorProcessor(),
                 urllib.request.UnknownHandler()):
    _OPENER.add_handler(_handler)


def http_get(url, limit, accept="*/*"):
    """Download url, following redirects. Returns (final url, content type,
    charset, body). Raises Skip on any failure, when the body is bigger than
    limit bytes, or when it takes longer than REQUEST_TIME."""
    check_url(url)
    request = urllib.request.Request(url, headers={
        "User-Agent": USER_AGENT, "Accept": accept, "Accept-Language": "en"})
    deadline = time.monotonic() + REQUEST_TIME
    body = bytearray()
    try:
        with _OPENER.open(request, timeout=TIMEOUT) as res:
            final, headers = res.geturl(), res.headers
            while True:
                chunk = res.read1(64 * 1024)
                if not chunk:
                    break
                body += chunk
                if len(body) > limit:
                    raise Skip(f"{short(url)}: bigger than {limit // 1024} KB")
                if time.monotonic() > deadline:
                    raise Skip(f"{short(url)}: took over {REQUEST_TIME} s")
    except Skip:
        raise
    except urllib.error.HTTPError as e:
        raise Skip(f"{short(url)}: HTTP {e.code}")
    except Exception as e:       # timeouts, TLS and connection failures
        raise Skip(f"{short(url)}: {type(e).__name__}")
    return final, headers.get_content_type(), headers.get_content_charset(), bytes(body)


def known_charset(name):
    """The charset a page names, if it is an ordinary one: not a codec like
    unicode_escape, which a page has no business choosing."""
    try:
        name = codecs.lookup(name).name
    except (LookupError, TypeError):
        return None
    ordinary = name in ("utf-8", "utf-16", "utf-16-le", "utf-16-be", "ascii", "shift_jis", "euc_jp",
                        "euc_kr", "gb2312", "gbk", "gb18030", "big5")
    return name if ordinary or name.startswith(("iso8859-", "cp125", "koi8", "mac-")) else None


def decode(body, charset):
    """Page bytes -> text, trying the declared charset first."""
    for encoding in (known_charset(charset), "utf-8"):
        if encoding:
            try:
                return body.decode(encoding)
            except UnicodeDecodeError:
                pass
    return body.decode("utf-8", "replace")


class PageTags(HTMLParser):
    """Collects the <base>, <link> and <meta> tags of a web page."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.base = None
        self.links = []    # (rel words, href, sizes, type)
        self.meta = {}     # "og:image", "theme-color", ... -> content; the first one wins

    def handle_starttag(self, tag, attrs):
        a = {k: (v or "").strip() for k, v in attrs}
        if tag == "base" and self.base is None and a.get("href"):
            self.base = a["href"]
        elif tag == "link" and a.get("href"):
            self.links.append((a.get("rel", "").lower().split(), a["href"], a.get("sizes", ""), a.get("type", "").lower()))
        elif tag == "meta" and a.get("content"):
            key = (a.get("property") or a.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, a["content"])


def parse_page(text):
    """The tags of an HTML page (whatever could be read, if it is broken)."""
    tags = PageTags()
    try:
        tags.feed(text)
        tags.close()
    except Exception:
        pass
    return tags


def is_svg(url, kind=""):
    """True for an icon declared, or named, as SVG."""
    return "svg" in str(kind or "").lower() or urllib.parse.urlsplit(url).path.lower().endswith((".svg", ".svgz"))


class Candidate:
    """One icon worth trying."""

    def __init__(self, url, via, size=0, listing=None, square_only=False, colours=None, rank=0, kind=""):
        self.url = url                  # the image itself
        self.via = via                  # where it was found: "App Store", "apple-touch-icon", ...
        self.size = size                # its stated size in px, 0 when not stated
        self.listing = listing          # the store page it came from, if any
        self.square_only = square_only  # usable only if the whole image is square
        self.colours = colours or []    # backgrounds to try first if it has transparency
        self.rank = rank                # order among the site's own icons, lower first
        self.kind = kind                # its stated MIME type, if any


class Site:
    """A wallet's website, read once, and the icons it leads to. If the page
    can't be read, the usual icon addresses on its host are still tried."""

    def __init__(self, wallet):
        website = wallet.get("website")
        if not isinstance(website, str) or not website.strip():
            raise Skip("the listing has no website")
        website = website.strip()
        self.wallet = wallet
        self.website = website if "://" in website else "https://" + website
        check_url(self.website)
        self.notes = []     # why things were passed over, for the log
        self.colours = []   # the site's own colours, for icons with transparency
        self.weak = []      # store apps that only share the website's domain: tried last
        self.url, text = self.website, ""
        try:
            self.url, _, charset, body = http_get(self.website, MAX_PAGE, "text/html,application/xhtml+xml")
            text = decode(body, charset)
        except Skip as e:
            self.notes.append(f"website: {e}")
        # A page on a shared platform: its icons and domain aren't the wallet's.
        self.platform = is_platform(self.website) or is_platform(self.url)
        self.homes = set() if self.platform else {site_of(host_of(u)) for u in (self.website, self.url)} - {""}
        # The website is a whole site, not one page of a bigger one.
        path = urllib.parse.urlsplit(self.website).path.strip("/")
        self.whole_site = not path or re.fullmatch(r"[a-z]{2}(?:[-_][a-z]{2})?|index\.html?", path, re.I) is not None
        self.tags = parse_page(text)
        try:
            self.base = urllib.parse.urljoin(self.url, self.tags.base) if self.tags.base else self.url
        except ValueError:
            self.base = self.url
        # Store links often sit in scripts as JSON, with escaped slashes.
        self.text = text.replace("\\/", "/").replace("\\u002F", "/").replace("\\u002f", "/").replace("&amp;", "&")

    def links_home(self, page):
        """True when a store page mentions the wallet's own domain."""
        return any(re.search(r"(?<![\w-])" + re.escape(home) + r"(?![\w-]|\.\w)", page) for home in self.homes)

    def match(self, name, links_home, direct):
        """How surely a store app is the wallet's own: 2 sure, 1 only shares
        the website's domain (tried last), 0 not at all."""
        if direct or names_match(self.wallet.get("name"), name):
            return 2
        if links_home:
            return 2 if self.whole_site else 1
        return 0

    def keep(self, found, cand, sure, what):
        """File a store app's icon under found (sure) or self.weak."""
        if sure == 2:
            found.append(cand)
        elif sure == 1:
            cand.via += " (same domain only)"
            self.weak.append(cand)
            self.notes.append(f"{what} only shares the website's domain: tried last")
        else:
            self.notes.append(f"{what} is not this wallet's")

    def app_store(self):
        """The App Store app the site links to, if it is the wallet's own."""
        found, ids, seen = [], [], set()
        direct = {app_id for _, app_id in APP_STORE_LINK.findall(self.website)}
        for country, app_id in APP_STORE_LINK.findall(self.website) + APP_STORE_LINK.findall(self.text):
            if app_id not in seen:
                seen.add(app_id)
                ids.append((country, app_id))
        for country, app_id in ids[:3]:
            app = itunes_lookup(app_id, country.lower()) or {}
            art = app.get("artworkUrl512") or app.get("artworkUrl100")
            if not isinstance(art, str):
                continue
            seller = app.get("sellerUrl")
            links_home = isinstance(seller, str) and site_of(host_of(seller)) in self.homes
            listing = app.get("trackViewUrl")
            listing = listing.split("?")[0] if isinstance(listing, str) else f"https://apps.apple.com/app/id{app_id}"
            # Artwork URLs end in "<w>x<h>bb.<ext>": ask for a 512 px PNG instead.
            cand = Candidate(re.sub(r"/[^/]*$", "/512x512bb.png", art), "App Store", 512, listing)
            self.keep(found, cand, self.match(app.get("trackName"), links_home, app_id in direct),
                      f"App Store app {app_id} ({app.get('trackName')})")
        return found

    def google_play(self):
        """The Google Play app the site links to, if it is the wallet's own."""
        found = []
        direct = set(PLAY_LINK.findall(self.website))
        for package in unique(PLAY_LINK.findall(self.website) + PLAY_LINK.findall(self.text))[:3]:
            listing = f"https://play.google.com/store/apps/details?id={package}"
            try:
                image, title, page = store_page(listing + "&hl=en&gl=US")
            except Skip as e:
                self.notes.append(f"Google Play: {e}")
                continue
            title = re.sub(r"\s+-\s+Apps on Google Play$", "", title)
            if not image:
                continue
            # Icon URLs end in "=<options>": ask for 512 px with square corners.
            cand = Candidate(image.split("=")[0] + "=s512", "Google Play", 512, listing)
            self.keep(found, cand, self.match(title, self.links_home(page), package in direct),
                      f"Google Play app {package} ({title})")
        return found

    def chrome_web_store(self):
        """The Chrome extension the site links to, if it is the wallet's own."""
        found = []
        direct = set(CHROME_LINK.findall(self.website))
        for extension_id in unique(CHROME_LINK.findall(self.website) + CHROME_LINK.findall(self.text))[:2]:
            listing = f"https://chromewebstore.google.com/detail/{extension_id}"
            try:
                image, title, page = store_page(listing + "?hl=en")
            except Skip as e:
                self.notes.append(f"Chrome Web Store: {e}")
                continue
            title = re.sub(r"\s+-\s+Chrome Web Store$", "", title)
            if not image:
                continue
            # Extension icons are 128 px at most.
            cand = Candidate(image.split("=")[0] + "=s128", "Chrome Web Store", 128, listing)
            self.keep(found, cand, self.match(title, self.links_home(page), extension_id in direct),
                      f"Chrome extension {extension_id} ({title})")
        return found

    def own_icons(self):
        """Icons the site declares, best first, then the usual file names."""
        if self.platform:
            self.notes.append("the website is a page on a shared platform, whose icons aren't the wallet's")
            return []
        found, manifests = [], 0
        for rel, href, sizes, kind in self.tags.links:
            if not {"manifest", "icon", "apple-touch-icon", "apple-touch-icon-precomposed"} & set(rel):
                continue
            try:
                url = urllib.parse.urljoin(self.base, href)
            except ValueError:
                continue
            if "manifest" in rel:
                if manifests < MAX_MANIFESTS:
                    manifests += 1
                    found += self.manifest_icons(url)
            elif "apple-touch-icon" in rel or "apple-touch-icon-precomposed" in rel:
                found.append(Candidate(url, "apple-touch-icon", parse_sizes(sizes) or 180, rank=0, kind=kind))
            else:
                found.append(Candidate(url, "site icon", parse_sizes(sizes), rank=3, kind=kind))
        theme = parse_colour(self.tags.meta.get("theme-color"))
        if theme:
            self.colours.append(theme)
        tile_image = self.tags.meta.get("msapplication-tileimage")
        if tile_image:
            tile_colour = parse_colour(self.tags.meta.get("msapplication-tilecolor"))
            try:
                found.append(Candidate(urllib.parse.urljoin(self.base, tile_image), "Windows tile image",
                                       colours=[tile_colour], rank=4))
            except ValueError:
                pass
        for path, rank in (("/apple-touch-icon.png", 5), ("/favicon.ico", 6)):
            found.append(Candidate(urllib.parse.urljoin(self.url, path), path[1:], rank=rank))

        usable, seen = [], set()
        # Icons big enough to look sharp first, then by kind, then biggest.
        for cand in sorted(found, key=lambda c: (c.size < 160, c.rank, -c.size)):
            if cand.url in seen:
                continue
            seen.add(cand.url)
            if is_svg(cand.url, cand.kind):
                self.notes.append(f"{cand.via}: SVG, not used")
            elif 0 < cand.size < MIN_SIZE:
                self.notes.append(f"{cand.via}: only {cand.size} px")
            else:
                usable.append(cand)
        return usable[:MAX_ICONS]

    def manifest_icons(self, url):
        """The icons in the site's web app manifest. Also keeps its colours."""
        try:
            final, _, _, body = http_get(url, MAX_JSON, "application/manifest+json,application/json")
            data = json.loads(body.decode("utf-8-sig"))
        except (Skip, ValueError) as e:
            self.notes.append(f"manifest: {e}")
            return []
        if not isinstance(data, dict):
            return []
        for key in ("background_color", "theme_color"):
            colour = parse_colour(data.get(key))
            if colour:
                self.colours.append(colour)
        icons = data.get("icons") if isinstance(data.get("icons"), list) else []
        found = []
        for icon in icons[:50]:
            if not isinstance(icon, dict) or not isinstance(icon.get("src"), str):
                continue
            purpose = str(icon.get("purpose") or "any").lower().split()
            if "any" not in purpose and "maskable" not in purpose:
                continue                       # monochrome-only icons
            try:
                found.append(Candidate(urllib.parse.urljoin(final, icon["src"]),
                                       "web app manifest", parse_sizes(icon.get("sizes")),
                                       rank=1 if "maskable" in purpose else 2, kind=str(icon.get("type") or "")))
            except ValueError:
                pass
        return found

    def preview(self):
        """The page's preview image, which only counts if it is square."""
        found = []
        for key in ("og:image", "og:image:secure_url", "twitter:image"):
            url = self.tags.meta.get(key)
            try:
                if url and url not in [c.url for c in found]:
                    found.append(Candidate(urllib.parse.urljoin(self.base, url), "preview image", square_only=True))
            except ValueError:
                pass
        return found

    def weak_listings(self):
        """Store apps that only share the website's domain, kept for last."""
        return self.weak


def itunes_lookup(app_id, country):
    """The App Store record for an app id (Apple's public lookup API), or None."""
    for cc in unique([country or "us", "us"]):
        try:
            _, _, _, body = http_get(f"https://itunes.apple.com/lookup?id={app_id}&country={cc}",
                                     MAX_JSON, "application/json")
            results = json.loads(body).get("results") or []
        except (Skip, ValueError, AttributeError):
            continue
        if results and isinstance(results[0], dict):
            return results[0]
    return None


def store_page(url):
    """A Google store page's icon (og:image, on googleusercontent.com) and
    title, plus the page text."""
    _, _, charset, body = http_get(url, MAX_PAGE, "text/html")
    text = decode(body, charset)
    tags = parse_page(text)
    image = tags.meta.get("og:image", "")
    if not host_of(image).endswith(".googleusercontent.com"):
        image = ""
    return image, tags.meta.get("og:title", ""), text


# ---- Turning an icon into a tile -------------------------------------------

def open_image(body):
    """Bytes -> Pillow image. SVG and anything that isn't a plain bitmap is refused."""
    head = body[:4096].lstrip().lower()
    if head.startswith(b"<"):
        raise Skip("SVG, not used" if b"<svg" in head else "not an image")
    try:
        image = Image.open(io.BytesIO(body), formats=IMAGE_FORMATS)
        image.load()                    # for .ico files Pillow takes the largest size
    except (Image.DecompressionBombWarning, Image.DecompressionBombError):
        raise Skip(f"too big: at most {MAX_SIDE} x {MAX_SIDE} px")
    except Exception as e:
        raise Skip(f"unreadable image ({type(e).__name__})")
    return image


def to_rgba(image):
    """Any image Pillow opened, as RGBA. 16-bit greyscale is scaled down
    first; converted as it is, it would come out white."""
    if image.mode in ("I", "I;16", "I;16L", "I;16B", "I;16N"):
        if "transparency" in image.info:
            raise Skip("16-bit greyscale with transparency")
        image = image.convert("I").point(lambda v: v * (1 / 257)).convert("L")
    return image.convert("RGBA")


def real_size(image):
    """The size of the picture in an RGBA image, which is smaller than the
    image when a smaller one was enlarged pixel for pixel (as in some .ico
    files): (width, height)."""
    w, h = image.size
    while w % 2 == 0 and h % 2 == 0 and min(w, h) >= MIN_SIZE:
        half = image.resize((w // 2, h // 2), Image.Resampling.NEAREST)
        enlarged = half.resize((w, h), Image.Resampling.NEAREST)
        if any(top for _, top in ImageChops.difference(enlarged, image).getextrema()):
            break
        image, w, h = half, w // 2, h // 2
    return w, h


def is_plain(image, colour=None, share=0.005):
    """True when all but share of an RGB image is one colour (colour, or
    else its median colour): whatever mark it had is lost."""
    colour = tuple(colour) if colour else tuple(int(v) for v in ImageStat.Stat(image).median)
    r, g, b = ImageChops.difference(image, Image.new("RGB", image.size, colour)).split()
    far = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 24 else 0)
    return ImageStat.Stat(far).mean[0] / 255 < share


def fill_holes(mask):
    """A shape's mask (0 or 255) with any holes in it filled."""
    w, h = mask.size
    flood = Image.new("L", (w + 2, h + 2), 0)
    flood.paste(mask, (1, 1))
    ImageDraw.floodfill(flood, (0, 0), 128)
    return flood.crop((1, 1, w + 1, h + 1)).point(lambda v: 0 if v == 128 else 255)


def is_badge(mask):
    """True when a shape is a badge (a circle, a rounded square, ...): with
    any holes filled in, it covers the circle that fits its box and looks
    the same turned a quarter turn. A dense mark, like a fox's head, a
    shield or a bold letter, is not one."""
    small = mask.copy()
    small.thumbnail((128, 128))
    small = fill_holes(small.point(lambda v: 255 if v >= 128 else 0))
    w, h = small.size
    m = max(1, round(0.04 * min(w, h)))           # room for soft edges
    disc = Image.new("L", (w, h), 0)
    ImageDraw.Draw(disc).ellipse((m, m, w - 1 - m, h - 1 - m), fill=255)
    covered = ImageStat.Stat(small, mask=disc).mean[0] / 255
    turned = small.transpose(Image.Transpose.ROTATE_90).resize((w, h), Image.Resampling.NEAREST)
    both = ImageStat.Stat(ImageChops.darker(small, turned)).sum[0]
    either = ImageStat.Stat(ImageChops.lighter(small, turned)).sum[0]
    return covered >= 0.97 and either > 0 and both / either >= 0.95


def on_square(image, outside, holes=None):
    """An RGBA image on a square as wide as its longest side: outside colours
    what surrounds it, holes (if given) any transparent gaps inside it."""
    side = max(image.size)
    x, y = (side - image.width) // 2, (side - image.height) // 2
    canvas = Image.new("RGBA", (side, side), tuple(outside) + (255,))
    if holes:
        # Transparent pixels that the outside can't reach are holes.
        solid = image.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
        flood = Image.new("L", (side + 2, side + 2), 0)
        flood.paste(solid, (x + 1, y + 1))
        ImageDraw.floodfill(flood, (0, 0), 128)
        inside = flood.crop((1, 1, side + 1, side + 1)).point(lambda v: 255 if v == 0 else 0)
        canvas.paste(tuple(holes) + (255,), mask=inside)
    canvas.alpha_composite(image, (x, y))
    return canvas


def solid_inset(image):
    """How far in from each side an RGBA image becomes fully opaque, as for a
    rounded square; None if that takes more than 8% of its size."""
    alpha = image.getchannel("A")
    w, h = image.size
    for d in range(int(0.08 * min(w, h)) + 1):
        if alpha.crop((d, d, w - d, h - d)).getextrema()[0] >= 250:
            return d
    return None


def inner_band(mask):
    """The part of a shape's mask just inside its edge: from 2 px in (past
    the anti-aliased fringe) to about 3% of its size further. A side
    touching the image border counts as edge too."""
    w, h = mask.size
    depth = 2 + max(2, round(0.03 * min(w, h)))
    eroded = Image.new("L", (w + 2 * depth, h + 2 * depth), 0)
    eroded.paste(mask, (depth, depth))
    outer = None
    for step in range(1, depth + 1):
        eroded = eroded.filter(ImageFilter.MinFilter(3))
        if step == 2:
            outer = eroded
    band = ImageChops.subtract(outer, eroded).crop((depth, depth, w + depth, h + depth))
    return band if band.getbbox() else mask


def make_tile(image, colours, square_only=False):
    """Turn an icon into a 256 x 256 opaque tile. Returns (tile, how)."""
    image = to_rgba(image)
    w, h = image.size
    squarish = abs(w - h) <= 0.02 * max(w, h)
    if square_only and not squarish:
        raise Skip(f"not square ({w} x {h} px)")
    if min(w, h) < MIN_SIZE:
        raise Skip(f"only {w} x {h} px")
    real_w, real_h = real_size(image)
    if min(real_w, real_h) < MIN_SIZE:
        raise Skip(f"only {real_w} x {real_h} px, enlarged to {w} x {h}")
    if max(w, h) > 2 * OUT_SIZE:        # plenty of detail for a 256 px tile, and faster
        image.thumbnail((2 * OUT_SIZE, 2 * OUT_SIZE), Image.Resampling.LANCZOS)
        w, h = image.size

    tile = how = None
    alpha = image.getchannel("A")
    if alpha.getextrema()[0] >= 250:
        # No transparency: already an app icon.
        if not squarish:
            raise Skip(f"not square ({w} x {h} px)")
        side = min(w, h)
        x, y = (w - side) // 2, (h - side) // 2
        tile, how = image.crop((x, y, x + side, y + side)), "as is"
    else:
        solid = alpha.point(lambda a: 255 if a >= 128 else 0)
        box = solid.getbbox()
        if not box:
            raise Skip("blank image")
        shape, mask = image.crop(box), solid.crop(box)
        bw, bh = shape.size
        filled = ImageStat.Stat(mask).mean[0] / 255
        squarish_box = abs(bw - bh) <= 0.06 * max(bw, bh)
        inset = solid_inset(shape) if filled >= 0.9 and squarish_box else None
        if (inset is not None or filled >= 0.7 and squarish_box) and min(bw, bh) < MIN_SIZE * 0.75:
            raise Skip(f"shape only {bw} x {bh} px")
        badge = inset is None and filled >= 0.7 and squarish_box and is_badge(mask)
        if inset is not None:
            # A rounded square: crop just inside its corners (the tile rounds
            # its own corners anyway).
            side = min(bw, bh) - 2 * inset
            x, y = (bw - side) // 2, (bh - side) // 2
            tile, how = shape.crop((x, y, x + side, y + side)), "corners trimmed"
        elif badge:
            # A circle or similar: the colour just inside its edge fills the
            # corners, and any see-through gaps inside it get a contrasting
            # one. Unless the whole badge is that colour, mark and all.
            rim = tuple(int(v) for v in ImageStat.Stat(shape.convert("RGB"), mask=inner_band(mask)).median)
            filled_in = on_square(shape, rim, background_for(rim, colours))
            if not is_plain(filled_in.convert("RGB"), rim):
                tile, how = filled_in, "on its own edge colour"
        if tile is None:
            # A bare mark: centre it on a plain square, with a margin like an app icon's.
            if max(bw, bh) < 90:
                raise Skip(f"mark only {bw} x {bh} px")
            ink = tuple(ImageStat.Stat(shape.convert("RGB"), mask=mask).mean)
            pad = Image.new("RGBA", (round(max(bw, bh) / 0.64),) * 2, (0, 0, 0, 0))
            pad.alpha_composite(shape, ((pad.width - bw) // 2, (pad.height - bh) // 2))
            tile, how = on_square(pad, background_for(ink, colours)), MARK
    tile = tile.convert("RGB").resize((OUT_SIZE, OUT_SIZE), Image.Resampling.LANCZOS)
    if is_plain(tile):
        raise Skip(f"comes out as a plain square ({how})")
    return tile, how


def find_logo(wallet, found=None):
    """Look for the wallet's icon. Returns (tile, candidate, how); raises Skip
    listing what was tried when nothing works. found, a dict, gets the first
    bare mark that works as "mark", for a caller that runs out of time while
    a better icon is still being looked for."""
    site = Site(wallet)
    tried, seen = [], set()
    for tier in (site.app_store, site.google_play, site.own_icons, site.chrome_web_store,
                 site.preview, site.weak_listings):
        try:
            candidates = tier()
        except Skip as e:
            tried.append(str(e))
            continue
        except Exception as e:          # a page shaped in a way nobody expected
            tried.append(f"{tier.__name__}: {type(e).__name__}")
            continue
        mark = None                     # the first bare mark, if no full icon turns up
        for cand in candidates:
            if cand.url in seen or (mark and cand.rank > 2):
                continue                # once there is a mark, only an app icon may replace it, not a favicon
            seen.add(cand.url)
            try:
                _, _, _, body = http_get(cand.url, MAX_IMAGE, "image/webp,image/png,image/*;q=0.8,*/*;q=0.5")
                if hashlib.sha256(body).hexdigest()[:16] in PLACEHOLDER_ICONS:
                    raise Skip("a web framework's placeholder icon")
                tile, how = make_tile(open_image(body), cand.colours + site.colours, cand.square_only)
            except Skip as e:
                tried.append(f"{cand.via}: {e}")
                continue
            except Exception as e:      # an image Pillow chokes on
                tried.append(f"{cand.via}: {type(e).__name__}")
                continue
            if how != MARK:
                return tile, cand, how
            if not mark:
                mark = (tile, cand, how)
                if found is not None:
                    found["mark"] = mark
        if mark:
            return mark
    raise Skip("; ".join(site.notes + tried) or "no icon found")


# ---- logos.json --------------------------------------------------------------

def load_manifest(path):
    """logos.json as a dict (empty if there is none yet)."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}


def save_manifest(path, manifest):
    """Write logos.json with one wallet per line, so changes read well in a diff."""
    lines = [f" {json.dumps(slug)}: {json.dumps(entry, ensure_ascii=False)}" for slug, entry in manifest.items()]
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(lines) + "\n}\n")
    os.replace(path + ".tmp", path)


def submitted_logo(src_dir, slug):
    """The wallet's own logo in a canton-foundation/wallets checkout
    (logos/<slug>.png), as (path in that repo, bytes, fingerprint), or None
    if it sent none. Raises Skip if the file is there but can't be used."""
    if not src_dir:
        return None
    for kind in ("png", "jpg", "jpeg", "webp", "svg"):
        rel = f"{SUBMITTED_DIR}/{slug}.{kind}"
        path = os.path.join(src_dir, rel)
        if not os.path.lexists(path):
            continue
        if kind == "svg":
            raise Skip(f"{rel} is an SVG; send a PNG")
        if os.path.islink(path) or not os.path.isfile(path):
            raise Skip(f"{rel} isn't a plain file")
        if os.path.getsize(path) > MAX_IMAGE:
            raise Skip(f"{rel} is bigger than {MAX_IMAGE // 1024 // 1024} MB")
        with open(path, "rb") as f:
            body = f.read()
        return rel, body, hashlib.sha256(body).hexdigest()[:16]
    return None


def own_file(logos_dir, slug):
    """The file in logos_dir named after the wallet (<slug>.png, .svg, ...), if any."""
    for kind in LOGO_TYPES:
        if os.path.isfile(os.path.join(logos_dir, f"{slug}.{kind}")):
            return f"{slug}.{kind}"
    return None


def save_logo(tile, out_dir, slug):
    """Write a tile to out_dir as <slug>.png and return that file name."""
    file = f"{slug}.png"
    tmp = os.path.join(out_dir, file + ".tmp")
    tile.save(tmp, "PNG", optimize=True)
    os.replace(tmp, os.path.join(out_dir, file))
    return file


def update_logos(wallets, logos_dir=LOGOS_DIR, src_dir=None, out_dir=None, only=None, force=False):
    """Bring each wallet's logo up to date (see the top of this file).

    src_dir is a canton-foundation/wallets checkout, for the logos sent with
    listings. Logos and logos.json are saved to out_dir, if given, instead
    of logos_dir. With force, wallets are looked up on the web again even if
    they have a logo; in logos_dir itself that only replaces logos an
    earlier lookup found. Returns [(slug, "added" or "skipped", detail)]."""
    manifest = load_manifest(os.path.join(logos_dir, "logos.json"))
    out_dir = out_dir or logos_dir
    # Files a stopped run left half-written (only this script's own).
    slugs = [w.get("slug") for w in wallets if isinstance(w, dict)]
    for name in ["logos.json"] + [f"{s}.png" for s in slugs if isinstance(s, str) and SAFE_SLUG.fullmatch(s)]:
        if os.path.isfile(os.path.join(out_dir, name + ".tmp")):
            os.remove(os.path.join(out_dir, name + ".tmp"))
    out_path = os.path.join(out_dir, "logos.json")
    out_manifest = load_manifest(out_path)
    in_place = os.path.realpath(out_dir) == os.path.realpath(logos_dir)
    today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
    stop_at = time.monotonic() + RUN_TIME
    results = []

    def record(slug, entry, detail):
        out_manifest[slug] = entry
        save_manifest(out_path, out_manifest)
        results.append((slug, "added", detail))
        print(f"  {slug}: logo added from {clean(detail)}", flush=True)

    def skipped(slug, detail):
        results.append((slug, "skipped", detail))
        print(f"  {slug}: {clean(detail)}", flush=True)

    def reason(e):
        return str(e) if isinstance(e, Skip) else f"error: {e!r}"

    def update(wallet, slug):
        if slug in manifest and manifest[slug] is None:
            return                          # set to keep its monogram
        entry = manifest.get(slug) if isinstance(manifest.get(slug), dict) else None

        # 1. Its own logo, sent with its listing: used when new or changed.
        try:
            submitted = submitted_logo(src_dir, slug)
            if submitted and not (entry and entry.get("submitted") == submitted[2]):
                rel, body, fingerprint = submitted
                tile, how = make_tile(open_image(body), [])
                source = SUBMITTED_URL + rel
                record(slug, {"src": save_logo(tile, out_dir, slug), "fill": True, "source": source,
                              "fetched": today, "submitted": fingerprint}, f"its own logo, {how}: {source}")
                return
            if submitted:
                return                      # already in use
        except Exception as e:              # can't be used: say so, and carry on as if it weren't there
            skipped(slug, f"its own logo isn't used: {reason(e)}")

        # 2. A logo already set here is left alone. With force, look it up
        #    again, replacing in place only what an earlier lookup found.
        if entry or own_file(logos_dir, slug):
            if not force:
                return
            if in_place and not (entry and entry.get("fetched") and not entry.get("submitted")):
                return

        # 3. Look one up on the web.
        if time.monotonic() > stop_at:
            skipped(slug, "no logo looked up: out of time on this run")
            return
        found = {}
        try:
            tile, cand, how = with_time_limit(WALLET_TIME, find_logo, wallet, found)
        except Exception as e:              # Skip, or a bug: either way, carry on with the next wallet
            if "mark" not in found:
                skipped(slug, f"no logo found: {reason(e)}")
                return
            tile, cand, how = found["mark"]     # found before the time ran out
        source = cand.listing or cand.url
        record(slug, {"src": save_logo(tile, out_dir, slug), "fill": True, "source": source, "fetched": today},
               f"{cand.via}, {how}: {source}")

    for wallet in wallets:
        slug = wallet.get("slug") if isinstance(wallet, dict) else None
        if only and slug not in only:
            continue
        if not isinstance(slug, str) or not SAFE_SLUG.fullmatch(slug):
            results.append((str(slug), "skipped", "slug isn't a safe file name"))
            continue
        try:
            update(wallet, slug)
        except Exception as e:              # whatever goes wrong with one wallet, carry on with the next
            results.append((slug, "skipped", f"error: {e!r}"))
            print(f"  {slug}: {clean(f'error: {e!r}')}", flush=True)

    for slug in sorted((only or set()) - {w.get("slug") for w in wallets if isinstance(w, dict)}):
        results.append((slug, "skipped", "not in the wallet list"))
    write_summary(results)
    return results


def write_summary(results):
    """In GitHub Actions, list what happened on the run's summary page.
    Details are shown as code, so nothing a website sent is rendered."""
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if not path or not results:
        return

    def cell(text, n):
        text = clean(text, n).replace("`", "'").replace("|", "\\|")
        return f"`{text}`" if text.strip() else ""

    with open(path, "a", encoding="utf-8") as f:
        f.write("### Wallet logos\n\n| Wallet | Logo |\n|---|---|\n")
        for slug, outcome, detail in results:
            f.write(f"| {cell(slug, 60)} | {'Added' if outcome == 'added' else 'Skipped'}: {cell(detail, 400)} |\n")
        f.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data", default="data.json", help="data.json to read the wallets from")
    parser.add_argument("--logos", default=LOGOS_DIR, help="folder with the logos and logos.json")
    parser.add_argument("--src", help="a canton-foundation/wallets checkout, for the logos sent with listings")
    parser.add_argument("--only", nargs="+", metavar="SLUG", help="only these wallets")
    parser.add_argument("--force", action="store_true",
                        help="look wallets up again even if they have a logo (one set by hand is replaced only with --out-dir)")
    parser.add_argument("--out-dir", help="save logos and logos.json here instead of --logos")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")   # any name prints, whatever the terminal

    with open(args.data, encoding="utf-8") as f:
        wallets = json.load(f)["wallets"]
    if args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
    results = update_logos(wallets, args.logos, args.src, args.out_dir, set(args.only or []), args.force)
    added = sum(outcome == "added" for _, outcome, _ in results)
    print(f"{added} logo(s) added, {len(results) - added} skipped")


if __name__ == "__main__":
    main()
