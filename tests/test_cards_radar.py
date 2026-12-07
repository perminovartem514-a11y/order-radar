import json
from unittest.mock import AsyncMock

from radar.models import ChannelPost
from radar.services.cards import extract_contacts, make_title, render_card
from radar.services.classifier import OrderClassifier
from radar.services.owner import OwnerService
from radar.services.radar import RadarService
from radar.storage.db import iso
from tests.conftest import make_post


def _row(**kw):
    p = make_post(**kw)
    return {
        "id": 1,
        "channel": p.channel,
        "url": p.url,
        "text": p.text,
        "posted_at": iso(p.posted_at),
        "links": json.dumps(p.links),
        "category": "сайт / лендинг",
        "budget": "15 000 ₽",
        "prefilter_reason": "Тема «сайт / лендинг»: лендинг",
    }


def test_card_html_escaped_and_short():
    row = _row(text="Нужен <script>лендинг</script> & бот\n" + "очень длинно " * 600)
    html = render_card(row)
    assert "<script>" not in html and "&lt;script&gt;" in html
    assert len(html) < 4096
    assert "💰 15 000 ₽" in html and "@testchan" in html and "МСК" in html


def test_title_skips_emoji_and_hashtags():
    assert make_title("🌕 ОБЪЯВЛЕНИЕ Требуется дизайнер\n\nтекст") == "Требуется дизайнер"
    assert make_title("#ищу #дизайнер\n\nНужен логотип") == "Нужен логотип"


def test_contacts():
    row = _row(
        text="Нужен бот. Пишите @client_one или mail@site.ru, тел +7 (900) 123-45-67\n"
        "больше заказов — https://t.me/+abc",
        links=["https://t.me/freelance_tgbot?start=x", "https://t.me/addlist/zzz"],
    )
    items = extract_contacts(row)
    joined = " ".join(items)
    assert "@client_one" in joined and "mail@site.ru" in joined and "+7" in joined
    assert "freelance_tgbot" in joined and "addlist" not in joined
    row2 = _row(links=["https://t.me/freelance_tgbot/app?startapp=project-1", "https://t.me/freelance_tgbot?start=x"])
    j2 = " ".join(extract_contacts(row2))
    assert "Открыть заказ" in j2 and "start=x" not in j2
    assert "💬 @site" not in joined


class FakeFetcher:
    def __init__(self, posts):
        self.posts = posts

    async def fetch(self, channel):
        return [p for p in self.posts if p.channel == channel], "Test"

    async def aclose(self):
        pass


async def test_cycle_dedup_and_delivery(storage):
    posts: list[ChannelPost] = [
        make_post(1),  # подходит
        make_post(2, text="Я дизайнер, предлагаю свои услуги, портфолио по ссылке"),  # резюме
        make_post(3, hours_ago=30),  # старше окна первого запуска
    ]
    deliver = AsyncMock(return_value=500)
    owner = OwnerService(storage, None)
    radar = RadarService(
        storage=storage,
        fetcher=FakeFetcher(posts),
        classifier=OrderClassifier(None),
        owner=owner,
        channels=["testchan"],
        deliver=deliver,
        channel_delay_sec=0,
    )
    s1 = await radar.run_cycle()
    assert (s1.posts_new, s1.matched, s1.expired, s1.delivered) == (3, 1, 1, 0)  # владельца ещё нет
    s2 = await radar.run_cycle()
    assert s2.posts_new == 0  # дедуп
    await storage.claim_owner(99)
    assert await radar.deliver_pending(limit=8, expire_rest=True) == 1
    deliver.assert_awaited_once()
    assert deliver.await_args.args[0] == 99
    assert await radar.deliver_pending() == 0  # повторно не шлём


async def test_delivery_failure_requeues(storage):
    deliver = AsyncMock(side_effect=RuntimeError("telegram down"))
    await storage.claim_owner(1)
    radar = RadarService(
        storage=storage,
        fetcher=FakeFetcher([make_post(1)]),
        classifier=OrderClassifier(None),
        owner=OwnerService(storage, None),
        channels=["testchan"],
        deliver=deliver,
        channel_delay_sec=0,
    )
    await radar.run_cycle()
    assert (await storage.count_by_status()).get("pending") == 1
