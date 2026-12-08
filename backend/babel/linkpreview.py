"""Turn a URL into a lightweight library card: title, description, thumbnail, some text.

Babel stores links and previews, never full copies of web pages. Fetching is best-effort:
if a site blocks us, the save still succeeds with whatever we know (the URL itself).
"""

from __future__ import annotations

import json
import logging
import os
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

import httpx
from bs4 import BeautifulSoup

log = logging.getLogger("babel.links")

# Honest, identifiable client string. Some sites (e.g. Wikipedia) reject clients without a
# contact URL; set BABEL_USER_AGENT to point at your project's repo once it has one.
USER_AGENT = os.environ.get(
    "BABEL_USER_AGENT", "BabelLibrary/0.1 (personal bookmarking app; +https://github.com/)")

TRACKING_PARAMS = re.compile(
    r"^(utm_.*|fbclid|gclid|dclid|mc_[a-z]+|igsh|igshid|si|feature|ref|ref_src|ref_url|"
    r"s|t|share_id|_r|_t|web_id|is_from_webapp|sender_device|share_app_id|share_link_id|"
    r"social_sharing|wt\.mc_id|spm|mibextid)$",
    re.I,
)
# Params that look like trackers but carry meaning on specific sites.
KEEP_PARAMS = {"youtube.com": {"v", "t", "list"}, "youtu.be": {"t"}}

SOURCES = [
    ("instagram", ("instagram.com",)),
    ("tiktok", ("tiktok.com",)),
    ("pinterest", ("pinterest.com", "pin.it")),
    ("youtube", ("youtube.com", "youtu.be")),
    ("x", ("twitter.com", "x.com")),
    ("reddit", ("reddit.com", "redd.it")),
    ("artstation", ("artstation.com",)),
    ("tumblr", ("tumblr.com",)),
    ("threads", ("threads.net", "threads.com")),
    ("facebook", ("facebook.com", "fb.watch")),
    ("spotify", ("spotify.com",)),
    ("github", ("github.com",)),
    ("wikipedia", ("wikipedia.org",)),
    ("google-photos", ("photos.google.com", "photos.app.goo.gl")),
]


def detect_source(host: str) -> str:
    host = host.lower()
    for name, domains in SOURCES:
        if any(host == d or host.endswith("." + d) for d in domains):
            return name
    return "web"


def normalize_url(url: str) -> str:
    """Canonical form used for duplicate detection."""
    url = url.strip()
    if not re.match(r"^[a-z][a-z0-9+.-]*://", url, re.I):
        url = "https://" + url
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError("Only http(s) links can be saved")
    host = (parts.hostname or "").lower()
    if not host:
        raise ValueError("That doesn't look like a link")
    host = re.sub(r"^(www\.|m\.|mobile\.)", "", host)
    keep = next((v for k, v in KEEP_PARAMS.items() if host.endswith(k)), set())
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=False)
             if k in keep or not TRACKING_PARAMS.match(k)]
    path = parts.path.rstrip("/") or "/"
    if host == "youtu.be" and path != "/":  # youtu.be/ID -> youtube.com/watch?v=ID
        query = [("v", path.strip("/"))] + query
        host, path = "youtube.com", "/watch"
    if host.endswith("youtube.com") and path.startswith("/shorts/"):
        query = [("v", path.split("/")[2])] + query
        path = "/watch"
    port = f":{parts.port}" if parts.port and parts.port not in (80, 443) else ""
    return urlunsplit(("https", host + port, path, urlencode(sorted(query)), ""))


@dataclass
class LinkPreview:
    url: str
    canonical_url: str
    source: str
    title: str = ""
    description: str = ""
    site_name: str | None = None
    author: str | None = None
    image_url: str | None = None
    body_text: str = ""
    published: str | None = None
    errors: list[str] = field(default_factory=list)


def _meta(soup: BeautifulSoup, *names: str) -> str | None:
    for n in names:
        tag = soup.find("meta", attrs={"property": n}) or soup.find("meta", attrs={"name": n})
        if tag and tag.get("content"):
            return tag["content"].strip()
    return None


def _json_ld(soup: BeautifulSoup) -> list[dict]:
    out: list[dict] = []
    for tag in soup.find_all("script", type="application/ld+json"):
        try:
            data = json.loads(tag.string or "")
        except Exception:
            continue
        stack = data if isinstance(data, list) else [data]
        while stack:
            d = stack.pop()
            if isinstance(d, dict):
                out.append(d)
                if isinstance(d.get("@graph"), list):
                    stack.extend(d["@graph"])
    return out


def _clean(s: str | None, limit: int) -> str:
    return re.sub(r"\s+", " ", s or "").strip()[:limit]


# Page titles that mean "this is the site's empty shell / a login or bot wall", not the content.
# Reddit, for example, answers automated page fetches with a bare page titled "Reddit".
_SHELL_TITLES = {
    "reddit", "reddit - dive into anything", "instagram", "tiktok", "tiktok - make your day", "x",
    "twitter", "pinterest", "facebook", "threads", "log in", "login", "sign in", "just a moment...",
    "access denied", "attention required!", "please wait for verification", "blocked",
}


def _real_title(s: str | None) -> str | None:
    s = _clean(s, 300)
    return s if s and s.lower() not in _SHELL_TITLES else None


def title_from_url(url: str) -> str | None:
    """Many links carry the post title in the URL itself (Reddit, blogs, news): use it as a last
    resort when the page won't tell us, e.g. /comments/1yf/atm_wont_accept_this_bill/ ->
    'Atm wont accept this bill'."""
    best = ""
    for seg in urlsplit(url).path.split("/"):
        words = [w for w in re.split(r"[-_+]+", seg) if w]
        if len(words) >= 3 and sum(c.isalpha() for c in seg) > len(seg) / 2 and len(seg) > len(best):
            best = seg
    if not best:
        return None
    text = re.sub(r"\.(html?|php|aspx?)$", "", " ".join(w for w in re.split(r"[-_+]+", best) if w))
    return text[:1].upper() + text[1:]


def _reddit_extras(prev: LinkPreview, embed_html: str) -> None:
    """Reddit's oEmbed is the one door it leaves open to apps: title and author, plus the
    subreddit inside the embed HTML. (It doesn't include the post's image.)"""
    m = re.search(r'href="https://www\.reddit\.com/r/([^/"]+)/?"', embed_html)
    if m:
        prev.site_name = f"r/{m.group(1)}"
    if prev.author and not prev.author.startswith("u/"):
        prev.author = f"u/{prev.author}"
    where = f" in {prev.site_name}" if prev.site_name else ""
    by = f" by {prev.author}" if prev.author else ""
    prev.body_text = _clean(f"Reddit post{where}{by}. {prev.body_text}", 3000)


def _oembed(client: httpx.Client, prev: LinkPreview) -> None:
    endpoints = {
        "youtube": "https://www.youtube.com/oembed",
        "tiktok": "https://www.tiktok.com/oembed",
        "x": "https://publish.twitter.com/oembed",
        "reddit": "https://www.reddit.com/oembed",
    }
    ep = endpoints.get(prev.source)
    if not ep:
        return
    try:
        r = client.get(ep, params={"url": prev.url, "format": "json"})
        if r.status_code == 200:
            d = r.json()
            prev.title = prev.title or _real_title(d.get("title")) or ""
            prev.author = prev.author or d.get("author_name")
            prev.image_url = prev.image_url or d.get("thumbnail_url")
            if prev.source == "x" and d.get("html"):  # tweet text lives in the embed HTML
                prev.body_text = _clean(BeautifulSoup(d["html"], "html.parser").get_text(" "), 2000)
            if prev.source == "reddit":
                _reddit_extras(prev, d.get("html") or "")
        else:
            prev.errors.append(f"oembed: HTTP {r.status_code}")
    except Exception as exc:
        prev.errors.append(f"oembed: {exc}")


# Share buttons hand out short links that only redirect to the real page (reddit.com/r/x/s/…,
# vm.tiktok.com, pin.it, a.co…). oEmbed endpoints and duplicate detection need the real one.
_SHORT_HOSTS = {
    "redd.it", "vm.tiktok.com", "vt.tiktok.com", "pin.it", "t.co", "spotify.link", "a.co", "amzn.to",
    "amzn.eu", "bit.ly", "tinyurl.com", "ow.ly", "buff.ly", "lnkd.in", "goo.gl", "maps.app.goo.gl",
    "on.soundcloud.com", "fb.me", "is.gd", "dub.sh", "share.google",
}


def is_share_link(url: str) -> bool:
    parts = urlsplit(url)
    host = re.sub(r"^(www\.|m\.)", "", (parts.hostname or "").lower())
    return (host in _SHORT_HOSTS
            or (host.endswith("reddit.com") and bool(re.match(r"/r/[^/]+/s/", parts.path)))
            or (host.endswith("tiktok.com") and parts.path.startswith("/t/")))


def resolve_share_link(client: httpx.Client, url: str, hops: int = 5) -> str:
    """Follow a short link's redirects (without downloading the pages) to the real URL."""
    for _ in range(hops):
        try:
            with client.stream("GET", url, follow_redirects=False) as r:
                loc = r.headers.get("location")
                if r.status_code not in (301, 302, 303, 307, 308) or not loc:
                    return url
        except httpx.HTTPError:
            return url
        url = urljoin(url, loc)
        if not is_share_link(url):  # arrived: no need to touch the real page here
            return url
    return url


def without_tracking(url: str) -> str:
    """The URL minus share-tracking params, keeping its host as is."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    keep = next((v for k, v in KEEP_PARAMS.items() if host.endswith(k)), set())
    query = [(k, v) for k, v in parse_qsl(parts.query) if k in keep or not TRACKING_PARAMS.match(k)]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), ""))


_REDDIT_POST = re.compile(r"https?://(?:www\.|old\.|new\.|np\.)?reddit\.com(/r/[^/]+/comments/[^?#]+)", re.I)
_REDDIT_MEDIA = re.compile(r"https://(?:preview|i|external-preview)\.redd\.it/")


def _reddit_post(client: httpx.Client, prev: LinkPreview) -> None:
    """A Reddit post's picture and text, from Reddit's public embed page (what its oEmbed
    embeds). The full page and the JSON API turn apps away; the embed doesn't."""
    m = _REDDIT_POST.match(prev.url)
    if not m:
        return
    try:
        r = client.get("https://embed.reddit.com" + m.group(1))
    except httpx.HTTPError as exc:
        prev.errors.append(f"reddit embed: {type(exc).__name__}")
        return
    if r.status_code != 200:
        prev.errors.append(f"reddit embed: HTTP {r.status_code}")
        return
    soup = BeautifulSoup(r.text, "html.parser")
    if not prev.image_url:  # the post's own picture (or video poster); avatars live on other hosts
        for tag in soup.find_all(["img", "faceplate-img", "shreddit-player", "shreddit-player-2", "video"]):
            src = next((tag.get(a) for a in ("src", "poster", "preview")
                        if _REDDIT_MEDIA.match(tag.get(a) or "")), None)
            if src:
                prev.image_url = src
                break
    body = soup.select_one("[id$=post-rtjson-content]") or soup.select_one(".md")
    text = _clean(body.get_text(" ", strip=True), 2000) if body else ""
    if text:
        prev.description = prev.description or _clean(text, 300)
        prev.body_text = _clean(f"{prev.body_text} {text}", 3000)


def _author_from_url(prev: LinkPreview) -> None:
    """TikTok no longer says anything about a video to apps, but its URL names the account."""
    m = re.search(r"/@([A-Za-z0-9._]+)", urlsplit(prev.url).path)
    if m and prev.source in ("tiktok", "threads", "youtube", "medium"):
        prev.author = prev.author or f"@{m.group(1)}"


def fetch_preview(url: str, timeout: float = 8.0) -> LinkPreview:
    canonical = normalize_url(url)
    if not re.match(r"^https?://", url.strip(), re.I):
        url = "https://" + url.strip()
    prev = LinkPreview(url=url.strip(), canonical_url=canonical,
                       source=detect_source(urlsplit(canonical).hostname or ""))
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.8"}
    with httpx.Client(follow_redirects=True, timeout=timeout, headers=headers) as client:
        if is_share_link(prev.url):
            real = resolve_share_link(client, prev.url)
            if real != prev.url:
                try:
                    prev.canonical_url = normalize_url(real)
                    prev.url = without_tracking(real)
                    prev.source = detect_source(urlsplit(prev.canonical_url).hostname or "")
                except ValueError:
                    pass
        _oembed(client, prev)
        if prev.source == "reddit":
            _reddit_post(client, prev)  # Reddit's own page is an empty shell for apps; skip it
        else:
            try:
                r = client.get(prev.url)
                ctype = r.headers.get("content-type", "")
                if r.status_code < 400 and "html" in ctype:
                    _parse_html(prev, r.text, str(r.url))
                elif r.status_code < 400 and ctype.startswith("image/"):
                    prev.image_url = str(r.url)
                else:
                    prev.errors.append(f"page: HTTP {r.status_code}")
            except Exception as exc:
                prev.errors.append(f"page: {type(exc).__name__}")
    _author_from_url(prev)
    if not prev.title:
        prev.title = title_from_url(prev.canonical_url) or ""
    if not prev.title:
        parts = urlsplit(prev.canonical_url)
        prev.title = (parts.hostname or "") + (parts.path if parts.path != "/" else "")
    return prev


def _json_ld_image(d: dict) -> str | None:
    img = d.get("image") or d.get("thumbnailUrl")
    if isinstance(img, list):
        img = img[0] if img else None
    if isinstance(img, dict):
        img = img.get("url") or img.get("contentUrl")
    return img if isinstance(img, str) and img.strip() else None


def _parse_html(prev: LinkPreview, html: str, final_url: str) -> None:
    soup = BeautifulSoup(html, "html.parser")
    raw_title = _meta(soup, "og:title", "twitter:title") or (soup.title.string if soup.title else "")
    if raw_title and not _real_title(raw_title):
        # A login/bot wall or an app shell ("Instagram", "Just a moment..."): its description and
        # picture are the site's, not the content's, so take nothing from it.
        prev.errors.append(f"page: shell ({_clean(raw_title, 40)})")
        return
    prev.title = prev.title or _real_title(_meta(soup, "og:title", "twitter:title")) \
        or _real_title(soup.title.string if soup.title else "") or ""
    prev.description = _clean(
        _meta(soup, "og:description", "twitter:description", "description"), 1000) or prev.description
    prev.site_name = _meta(soup, "og:site_name") or prev.site_name
    prev.author = prev.author or _meta(soup, "author", "article:author")
    prev.published = _meta(soup, "article:published_time", "og:published_time")
    img = _meta(soup, "og:image:secure_url", "og:image", "twitter:image", "twitter:image:src")
    if not img:  # older conventions some sites still use instead of OpenGraph
        link = (soup.find("link", rel="image_src") or soup.find(attrs={"itemprop": "image"})
                or soup.find("img", id="landingImage"))  # Amazon's product photo
        img = link and (link.get("href") or link.get("content") or link.get("data-old-hires") or link.get("src"))
    if img and not prev.image_url:
        prev.image_url = urljoin(final_url, img)

    # schema.org data (recipes, articles, products, job postings...) is gold for search.
    extra: list[str] = []
    for d in _json_ld(soup):
        t = d.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(x in ("Recipe", "Article", "NewsArticle", "BlogPosting", "Product", "JobPosting",
                     "VideoObject", "CreativeWork", "HowTo") for x in types):
            prev.title = prev.title or _clean(d.get("name") or d.get("headline"), 300)
            if not prev.image_url and _json_ld_image(d):
                prev.image_url = urljoin(final_url, _json_ld_image(d))
            if d.get("description"):
                extra.append(_clean(str(d["description"]), 600))
            for key in ("recipeIngredient", "keywords", "recipeCategory", "recipeCuisine"):
                v = d.get(key)
                if v:
                    extra.append(_clean(", ".join(v) if isinstance(v, list) else str(v), 600))
            loc = d.get("jobLocation")
            if loc:
                extra.append(_clean(json.dumps(loc), 300))

    for tag in soup(["script", "style", "noscript", "nav", "footer", "header", "form", "aside"]):
        tag.decompose()
    root = soup.find("article") or soup.find("main") or soup.body or soup
    paras = [p.get_text(" ", strip=True) for p in root.find_all(["h1", "h2", "h3", "p", "li"])]
    text = " ".join(p for p in paras if len(p) > 30)
    prev.body_text = _clean(" ".join(extra + [prev.body_text, text]), 3000)
    if not prev.description:  # no summary given: the page's first real paragraph is usually one
        first = next((p.get_text(" ", strip=True) for p in root.find_all("p")
                      if len(p.get_text(strip=True)) >= 80), "")
        prev.description = _clean(first, 300) + ("…" if len(_clean(first, 10_000)) > 300 else "")
