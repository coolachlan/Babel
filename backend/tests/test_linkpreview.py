"""Link previews when sites give us little (no network)."""

from babel.linkpreview import LinkPreview, _parse_html, _reddit_extras, title_from_url

REDDIT = "https://www.reddit.com/r/CURRENCY/comments/1yfkwop/atm_wont_accept_this_bill_i_got_paid_with_from_a/"


def test_title_from_url():
    assert title_from_url(REDDIT) == "Atm wont accept this bill i got paid with from a"
    assert title_from_url("https://blog.example.com/2026/11/how-to-bake-sourdough-bread.html") == \
        "How to bake sourdough bread"
    assert title_from_url("https://example.com/p/DgrodpXnLSb") is None  # an id, not words
    assert title_from_url("https://example.com/") is None


def test_shell_pages_dont_become_titles():
    prev = LinkPreview(url=REDDIT, canonical_url=REDDIT, source="reddit")
    _parse_html(prev, "<html><head><title>Reddit</title></head><body>Reddit</body></html>", REDDIT)
    assert prev.title == ""  # fetch_preview then falls back to the URL's words

    real = LinkPreview(url="https://x.example", canonical_url="https://x.example", source="web")
    _parse_html(real, '<html><head><meta property="og:title" content="Miso salmon"></head></html>', real.url)
    assert real.title == "Miso salmon"


def test_reddit_embed_gives_subreddit_and_author():
    prev = LinkPreview(url=REDDIT, canonical_url=REDDIT, source="reddit", author="romanx509")
    html = ('<blockquote class="reddit-embed-bq"><a href="https://www.reddit.com/r/CURRENCY/comments/1yfkwop/x/">'
            'ATM won’t accept this bill</a><br> by <a href="https://www.reddit.com/user/romanx509/">u/romanx509</a>'
            ' in <a href="https://www.reddit.com/r/CURRENCY/">CURRENCY</a></blockquote>')
    _reddit_extras(prev, html)
    assert prev.site_name == "r/CURRENCY"
    assert prev.author == "u/romanx509"
    assert "r/CURRENCY" in prev.body_text


def _fake_web(monkeypatch, routes: dict):
    """Serve fetch_preview from `routes` ({url-prefix: response}); record what was fetched."""
    import httpx
    from babel import linkpreview as lp

    seen: list[str] = []

    def handler(request):
        url = str(request.url)
        seen.append(url)
        for prefix, resp in routes.items():
            if url.startswith(prefix):
                return resp
        return httpx.Response(404)

    real = httpx.Client
    monkeypatch.setattr(lp.httpx, "Client", lambda **kw: real(transport=httpx.MockTransport(handler), **kw))
    return seen


def test_reddit_share_link_resolves_to_the_post_with_its_picture(monkeypatch):
    import httpx
    from babel.linkpreview import fetch_preview

    post = "https://www.reddit.com/r/marvelstudios/comments/1yef3ns/who_do_u_think/"
    seen = _fake_web(monkeypatch, {
        "https://www.reddit.com/r/marvelstudios/s/3D77": httpx.Response(
            301, headers={"location": post + "?share_id=abc&utm_source=share&utm_medium=ios_app"}),
        "https://www.reddit.com/oembed": httpx.Response(200, json={
            "title": "Who do u think?", "author_name": "starlordstudios",
            "html": '<blockquote><a href="https://www.reddit.com/r/marvelstudios/">marvelstudios</a></blockquote>'}),
        "https://embed.reddit.com/r/marvelstudios/comments/1yef3ns/": httpx.Response(200, html=(
            '<img src="https://styles.redditmedia.com/t5_2/avatar.png">'
            '<img class="h-full w-full" src="https://preview.redd.it/who-do-u-think-v0-rq.jpeg?width=640">')),
    })
    prev = fetch_preview("https://www.reddit.com/r/marvelstudios/s/3D77qFUqmh")
    assert prev.url == post  # the real post, without the share-tracking params
    assert prev.canonical_url == "https://reddit.com/r/marvelstudios/comments/1yef3ns/who_do_u_think"
    assert prev.title == "Who do u think?" and prev.author == "u/starlordstudios"
    assert prev.site_name == "r/marvelstudios"
    assert prev.image_url.startswith("https://preview.redd.it/who-do-u-think")  # not the avatar
    assert not any(u.startswith(post) for u in seen)  # Reddit's own page is a shell: not fetched


def test_tiktok_gives_apps_nothing_but_its_url_names_the_account(monkeypatch):
    import httpx
    from babel.linkpreview import fetch_preview

    _fake_web(monkeypatch, {
        "https://vm.tiktok.com/ZMabc/": httpx.Response(
            302, headers={"location": "https://www.tiktok.com/@scout2015/video/6718335390845095173?_r=1&_t=x"}),
        "https://www.tiktok.com/oembed": httpx.Response(200, json={"type": "video", "html": "<iframe></iframe>"}),
        "https://www.tiktok.com/@scout2015": httpx.Response(200, html=(
            '<title>TikTok - Make Your Day</title><meta property="og:image" content="https://tiktok.com/logo.png">')),
    })
    prev = fetch_preview("https://vm.tiktok.com/ZMabc/")
    assert prev.url == "https://www.tiktok.com/@scout2015/video/6718335390845095173"
    assert prev.author == "@scout2015"
    assert prev.image_url is None  # the app shell's logo isn't the video's picture


def test_page_fallbacks_for_description_and_picture():
    page = "https://shop.example/dp/B0"
    prev = LinkPreview(url=page, canonical_url=page, source="web")
    _parse_html(prev, ('<html><head><meta property="og:title" content="Wireless earbuds"></head><body>'
                       '<img id="landingImage" data-old-hires="https://img.example/earbuds_SL1500.jpg" src="/small.jpg">'
                       '<p>Short line.</p><p>' + "Active noise cancellation, up to six hours of listening " * 3 +
                       '</p></body></html>'), page)
    assert prev.image_url == "https://img.example/earbuds_SL1500.jpg"
    assert prev.description.startswith("Active noise cancellation")

    wall = LinkPreview(url="https://www.instagram.com/p/X/", canonical_url="https://instagram.com/p/X", source="instagram")
    _parse_html(wall, ('<html><head><title>Instagram</title><meta property="og:description" '
                       'content="Create an account or log in"><meta property="og:image" content="/logo.png">'
                       '</head></html>'), wall.url)
    assert wall.title == "" and wall.description == "" and wall.image_url is None
