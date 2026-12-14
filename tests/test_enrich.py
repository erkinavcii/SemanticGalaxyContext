from src.enrich import (
    LinkMeta,
    _clean,
    canonical_url,
    detect_source,
    enrich,
    extract_hashtags,
    normalize_url,
    parse_html,
    strip_hashtags,
)


def test_normalize_url():
    assert normalize_url("gemini.google.com/") == "https://gemini.google.com/"
    assert normalize_url("  https://a.com ") == "https://a.com"
    assert normalize_url("#") == ""
    assert normalize_url(None) == ""


def test_detect_source():
    assert detect_source("https://youtu.be/abc") == "youtube"
    assert detect_source("https://m.youtube.com/watch?v=1") == "youtube"
    assert detect_source("https://x.com/a/status/1") == "x"
    assert detect_source("https://www.instagram.com/reel/xyz/") == "instagram"
    assert detect_source("https://notyoutube.com/") == "web"


def test_hashtags():
    assert extract_hashtags("Harika #AI aracı #Ses #ai #2024") == ["ai", "ses"]
    assert strip_hashtags("Başlık #a #b") == "Başlık"


def test_parse_html_meta_and_entities():
    p = parse_html('<title> T </title><meta property="og:title" content="Başlık &amp; Test"><meta name="description" content="Açıklama">')
    assert p.meta["og:title"] == "Başlık & Test"
    assert p.meta["description"] == "Açıklama"
    assert p.title.strip() == "T"


def test_clean_invisible_chars():
    assert _clean("\u200eGoogle Gemini ") == "Google Gemini"


def test_invalid_link_never_raises():
    m = enrich("#")
    assert isinstance(m, LinkMeta) and m.ok is False and m.error


def test_canonical_url_strips_share_tracking():
    assert canonical_url("https://www.instagram.com/reel/ABC/?igsh=xyz") == "https://www.instagram.com/reel/ABC/"
    assert canonical_url("https://youtu.be/abc?si=Q1") == "https://youtu.be/abc"
    assert canonical_url("https://x.com/a/status/1?s=46&t=zz") == "https://x.com/a/status/1"
    assert canonical_url("https://www.youtube.com/watch?v=abc&t=30&utm_source=x") == "https://www.youtube.com/watch?v=abc&t=30"
