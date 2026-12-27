import numpy as np

from src.duplicates import find_duplicate_link, find_similar, link_key


def test_link_key_normalizes_variants():
    base = link_key("https://www.youtube.com/watch?v=abc")
    assert base == link_key("youtube.com/watch?v=abc&utm_source=x&si=123")
    assert base == link_key("https://YOUTUBE.com/watch?v=abc#t=10")
    assert link_key("https://site.com/yazi/") == link_key("https://site.com/yazi")
    assert link_key("https://site.com/yazi?id=1") != link_key("https://site.com/yazi?id=2")
    assert link_key("") == "" and link_key(None) == "" and link_key("#") == ""


def test_link_key_same_instagram_post_in_every_form():
    key = link_key("https://www.instagram.com/p/AbC_1-x/")
    for url in (
        "https://www.instagram.com/reel/AbC_1-x/?igsh=MTVy",
        "https://instagram.com/reels/AbC_1-x",
        "https://www.instagram.com/tv/AbC_1-x/",
        "https://www.instagram.com/bir.hesap/p/AbC_1-x/",
        "https://www.instagram.com/bir.hesap/reel/AbC_1-x/?hl=tr",
    ):
        assert link_key(url) == key, url
    assert link_key("https://www.instagram.com/p/abc_1-x/") != key  # kodda büyük/küçük harf ayrımı var
    assert link_key("https://www.instagram.com/bir.hesap/") != key
    assert link_key("https://www.instagram.com/reels/audio/123/") != link_key("https://www.instagram.com/reels/audio/456/")


def test_find_duplicate_link():
    links = ["https://elevenlabs.io", "", "https://www.midjourney.com/"]
    assert find_duplicate_link(links, "midjourney.com") == 2
    assert find_duplicate_link(links, "https://elevenlabs.io/?utm_campaign=a") == 0
    assert find_duplicate_link(links, "https://chatgpt.com") is None
    assert find_duplicate_link(links, "") is None


def test_find_similar_threshold_and_order():
    emb = np.array([[1.0, 0.0], [0.6, 0.8], [0.995, 0.0998]], dtype=np.float32)
    q = np.array([1.0, 0.0], dtype=np.float32)
    hits = find_similar(emb, q, threshold=0.9)
    assert [i for i, _ in hits] == [0, 2]
    assert hits[0][1] >= hits[1][1]
    assert find_similar(np.empty((0, 2)), q) == []
    assert find_similar(emb, np.ones(3)) == []
