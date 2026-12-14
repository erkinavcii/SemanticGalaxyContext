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


def _fake_resolve(table):
    def resolve(host):
        if host not in table:
            raise OSError("çözülemedi")
        return table[host]
    return resolve


def test_is_public_url_blocks_internal(monkeypatch):
    import src.enrich as en

    monkeypatch.setattr(en, "_resolve", _fake_resolve({
        "ornek.com": ["93.184.215.14"],
        "localhost": ["127.0.0.1"],
        "ic.ornek.com": ["10.0.0.5"],
        "karma.ornek.com": ["93.184.215.14", "192.168.1.2"],
        "meta": ["169.254.169.254"],
        "v6": ["::1"],
    }))
    assert en.is_public_url("https://ornek.com/a")
    for url in [
        "http://localhost:8000/",
        "https://ic.ornek.com/",
        "https://karma.ornek.com/",
        "http://meta/latest",
        "http://v6/",
        "ftp://ornek.com/",
        "https://yok.ornek.com/",
    ]:
        assert not en.is_public_url(url), url


def test_enrich_returns_blocked_error(monkeypatch):
    import src.enrich as en

    monkeypatch.setattr(en, "_resolve", _fake_resolve({"127.0.0.1": ["127.0.0.1"]}))
    m = enrich("http://127.0.0.1:8000/admin")
    assert m.ok is False and m.error == en.BLOCKED_ERROR


def test_redirect_to_internal_is_blocked(monkeypatch):
    import pytest

    import src.enrich as en

    monkeypatch.setattr(en, "_resolve", _fake_resolve({
        "ornek.com": ["93.184.215.14"], "ic": ["10.1.1.1"],
    }))

    class Resp:
        is_redirect = True
        headers = {"location": "http://ic/gizli"}

        def close(self):
            pass

    monkeypatch.setattr(en, "_get", lambda url, **kw: Resp())
    with pytest.raises(en.BlockedAddressError):
        en._fetch_html("https://ornek.com/yonlen")
