from radar.services.parser import normalize_channel, page_is_channel_preview, parse_channel_page
from tests.conftest import SAMPLES


def test_parse_samples():
    for f in SAMPLES.glob("*.html"):
        html = f.read_text(encoding="utf-8")
        assert page_is_channel_preview(html)
        posts, title = parse_channel_page(html, f.stem)
        assert len(posts) >= 10, f.name
        assert title
        ids = [p.post_id for p in posts]
        assert ids == sorted(ids) and len(set(ids)) == len(ids)
        assert all(p.url.startswith("https://t.me/") for p in posts)
        assert all(p.posted_at is not None and p.posted_at.tzinfo for p in posts)
        assert sum(1 for p in posts if p.text) >= len(posts) // 2


def test_parse_keeps_line_breaks_and_links():
    posts, _ = parse_channel_page((SAMPLES / "freelancetg_dev.html").read_text(encoding="utf-8"), "freelancetg_dev")
    assert any("\n" in p.text for p in posts)
    assert any(p.links for p in posts)


def test_not_a_channel_page():
    assert not page_is_channel_preview("<html><body>Contact @someone</body></html>")
    assert parse_channel_page("<html></html>", "x") == ([], None)


def test_normalize_channel():
    assert normalize_channel("@FreelanceTG_Web") == "freelancetg_web"
    assert normalize_channel("https://t.me/s/zakaz_design") == "zakaz_design"
    assert normalize_channel("t.me/job_developer/123") == "job_developer"
    assert normalize_channel("# комментарий") is None
    assert normalize_channel("https://t.me/+AbCdEf") is None
    assert normalize_channel("ab") is None
