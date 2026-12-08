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
