import json

from radar.keyboards import inline
from radar.services.cards import render_card
from radar.services.contacts import boilerplate_names, detect_contact
from radar.services.radar import RadarService
from radar.storage.db import iso
from tests.conftest import make_post

CH = ["zakaz_design", "freelancetg_web"]


def d(text, links=(), channel="somechan", **kw):
    return detect_contact(text, list(links), channel, channels=CH, **kw)


def test_at_username_is_direct():
    c = d("Нужен бот.\nКонтакты для связи: @Karina13_1")
    assert (c.kind, c.contact, c.url) == ("direct", "@Karina13_1", "https://t.me/Karina13_1")


def test_tme_link_in_text_is_direct():
    c = d("Нужен дизайнер\nОТКЛИК: t.me/ZhannaNikitinaNS")
    assert c.kind == "direct" and c.contact == "@ZhannaNikitinaNS"


def test_hyperlink_only_is_direct():
    c = d("Нужен сайт, пишите по ссылке", ["https://t.me/lizashpakova"])
    assert c.kind == "direct" and c.contact == "@lizashpakova"


def test_excluded_links():
    # бот, свой канал, список каналов, ссылка на пост, чужой канал из списка, инвайт
    links = [
        "https://t.me/Zakaz_Design_Bot",
        "https://t.me/somechan",
        "https://t.me/addlist/zzz",
        "https://t.me/zakaz_design/4409",
        "https://t.me/zakaz_design",
        "https://t.me/+abcDEF123",
        "https://t.me/freelance_tgbot/app?startapp=project-1",
    ]
    c = d("Нужен логотип, бюджет 3000", links)
    assert c.kind == "exchange" and c.source == "freelance.tg (Profi)"


def test_bot_mention_not_direct():
    assert d("Пишите @GetClient_TG_bot").kind != "direct"


def test_footer_ad_name_ignored():
    text = "Нужен бот за 5000 ₽, срочно нужен разработчик, пишите в личку заказчику.\n➖➖➖\nРеклама: @some_admin"
    assert d(text).kind != "direct"


def test_boilerplate_name_ignored():
    posts = [(f"Заказ {i}, детали. Админ: @MrAdmin77", []) for i in range(5)]
    bp = boilerplate_names(posts)
    assert "mradmin77" in bp
    assert d("Заказ 9. Админ: @MrAdmin77", [], boilerplate=bp).kind != "direct"


def test_exchange_sources():
    assert d("Нужен сайт", ["https://kwork.ru/projects/1"]).source == "Kwork"
    assert d("Нужен сайт", ["https://hh.ru/vacancy/1"]).source == "hh.ru"
    assert d("Нужен сайт", ["https://t.me/SomeHelper_bot?start=1"]).source == "бот"
    assert d("Нужен сайт", [], channel="freelancetg_web").source == "freelance.tg (Profi)"


def test_direct_beats_exchange():
    c = d("Нужен бот. Пишите @client_one", ["https://kwork.ru/projects/1"])
    assert c.kind == "direct"


def test_phone_and_email_are_other():
    assert d("Звоните +7 (900) 123-45-67").kind == "other"
    assert d("Пишите на ivan@site.ru").contact == "ivan@site.ru"
    assert d("Нужен сайт, пишите в лс").kind == "none"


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
        "budget": None,
        "prefilter_reason": None,
    }


def test_card_labels_and_button():
    row = _row()
    row |= {"contact_kind": "direct", "contact": "@coffee_owner", "contact_url": "https://t.me/coffee_owner"}
    html = render_card(row)
    assert html.startswith("☎️ <b>Прямой контакт: @coffee_owner</b>")
    kb = inline.card(1, row["url"], post=row)
    assert kb.inline_keyboard[0][0].url == "https://t.me/coffee_owner"
    assert [b.callback_data for b in kb.inline_keyboard[1]] == ["t:1", "l:1", "x:1"]  # кнопки статусов целы
    row2 = _row() | {"contact_kind": "exchange", "contact_source": "Kwork"}
    assert "Через Kwork, с задержкой" in render_card(row2)
    assert len(inline.card(1, row["url"], post=row2).inline_keyboard) == 2
    assert "Прямой контакт" not in render_card(_row())  # старый пост без разметки


class _F:
    def __init__(self, posts):
        self.posts = posts

    async def fetch(self, ch):
        return self.posts, "T"


async def test_pipeline_saves_contact_and_hide_toggle(storage):
    from unittest.mock import AsyncMock

    from radar.services.classifier import OrderClassifier
    from radar.services.owner import OwnerService

    p1 = make_post(1, text="Нужен Telegram-бот для записи в кофейню. Бюджет 15 000 ₽. Пишите @coffee_owner")
    p2 = make_post(2, text="Нужен Telegram-бот для магазина. Бюджет 15 000 ₽.", links=["https://forms.gle/abc"])
    deliver = AsyncMock(side_effect=[10, 11])
    owner = OwnerService(storage, 123)
    r = RadarService(
        storage=storage, fetcher=_F([p1, p2]), classifier=OrderClassifier(None), owner=owner,
        channels=["testchan"], deliver=deliver, channel_delay_sec=0,
    )  # fmt: skip
    await r.run_cycle()
    rows = {x["post_id"]: x for x in [await storage.get_post(1), await storage.get_post(2)]}
    assert rows[1]["contact_kind"] == "direct" and rows[1]["contact"] == "@coffee_owner"
    assert rows[2]["contact_kind"] == "exchange" and rows[2]["contact_source"] == "форма"
    # приоритет: сначала уходит биржевая (выше в чате), прямой — последним (внизу, свежий)
    assert [c.args[1]["post_id"] for c in deliver.call_args_list] == [2, 1]


async def test_hide_exchange_skips_non_direct(storage):
    from unittest.mock import AsyncMock

    from radar.services.classifier import OrderClassifier
    from radar.services.owner import OwnerService

    p1 = make_post(1, text="Нужен Telegram-бот для записи в кофейню. Бюджет 15 000 ₽. Пишите @coffee_owner")
    p2 = make_post(2, text="Нужен Telegram-бот для магазина. Бюджет 15 000 ₽.", links=["https://forms.gle/abc"])
    await storage.set_setting("hide_exchange", "1")
    deliver = AsyncMock(return_value=10)
    r = RadarService(
        storage=storage, fetcher=_F([p1, p2]), classifier=OrderClassifier(None), owner=OwnerService(storage, 123),
        channels=["testchan"], deliver=deliver, channel_delay_sec=0,
    )  # fmt: skip
    await r.run_cycle()
    assert deliver.await_count == 1 and deliver.call_args.args[1]["post_id"] == 1
    assert (await storage.get_post(2))["status"] == "filtered"


async def test_backfill_and_migration(storage):
    await storage.insert_post_if_new(make_post(1, text="Нужен бот. Пишите @someone_x"))
    assert (await storage.get_post(1))["contact_kind"] is None
    r = RadarService(
        storage=storage, fetcher=None, classifier=None, owner=None, channels=["testchan"], channel_delay_sec=0
    )  # fmt: skip
    assert await r.backfill_contacts() == 1
    assert (await storage.get_post(1))["contact"] == "@someone_x"
    assert await r.backfill_contacts() == 0


async def test_paywalled_exchange_never_shown(storage):
    from unittest.mock import AsyncMock

    from radar.services.classifier import OrderClassifier
    from radar.services.owner import OwnerService

    posts = [
        make_post(
            1, text="Нужен Telegram-бот для записи в кофейню. Бюджет 15 000 ₽.", links=["https://kwork.ru/projects/5"]
        ),
        make_post(
            2,
            text="Нужен Telegram-бот для магазина. Бюджет 15 000 ₽.",
            links=["https://t.me/freelance_tgbot/app?startapp=project-1"],
        ),
        make_post(3, text="Нужен Telegram-бот для салона. Бюджет 15 000 ₽. Пишите @salon_owner"),
    ]
    deliver = AsyncMock(return_value=10)
    r = RadarService(
        storage=storage, fetcher=_F(posts), classifier=OrderClassifier(None), owner=OwnerService(storage, 123),
        channels=["testchan"], deliver=deliver, channel_delay_sec=0,
    )  # fmt: skip
    await r.run_cycle()
    assert [c.args[1]["post_id"] for c in deliver.call_args_list] == [3]
    assert (await storage.get_post(1))["status"] == "filtered"
