from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.types import CallbackQuery, Message

from radar.handlers.access import OwnerOnlyMiddleware
from radar.handlers.cards import cb_card
from radar.services.owner import OwnerService
from radar.texts import ru
from tests.conftest import make_post


def fake_callback(data: str):
    msg = SimpleNamespace(
        edit_text=AsyncMock(), answer=AsyncMock(return_value=SimpleNamespace(chat=SimpleNamespace(id=1), message_id=77))
    )
    return SimpleNamespace(data=data, answer=AsyncMock(), message=msg)


async def _sent_post(storage, **kw):
    rid = await storage.insert_post_if_new(make_post(**kw))
    await storage.set_status(rid, "sent")
    return rid


async def test_take_then_double_click(storage, cfg):
    rid = await _sent_post(storage)
    cb = fake_callback(f"t:{rid}")
    await cb_card(cb, storage, cfg)
    cb.answer.assert_awaited_once_with(ru.CB_TAKEN)
    edited = cb.message.edit_text.await_args.args[0]
    assert "Взято" in edited
    taken_msg = cb.message.answer.await_args.args[0]
    assert "@coffee_owner" in taken_msg
    assert (await storage.get_post(rid))["status"] == "taken"

    cb2 = fake_callback(f"t:{rid}")
    await cb_card(cb2, storage, cfg)
    cb2.answer.assert_awaited_once_with(ru.CB_ALREADY)
    cb2.message.answer.assert_not_awaited()


async def test_snooze_and_list(storage, cfg):
    rid = await _sent_post(storage)
    cb = fake_callback(f"l:{rid}")
    await cb_card(cb, storage, cfg)
    assert cb.answer.await_args.args[0].startswith("Напомню")
    post = await storage.get_post(rid)
    assert post["status"] == "snoozed" and post["snooze_until"]
    assert [r["id"] for r in await storage.snoozed()] == [rid]
    kb = cb.message.edit_text.await_args.kwargs["reply_markup"]
    assert kb.inline_keyboard[0][0].text == ru.BTN_YES_POST
    assert [b.text for b in kb.inline_keyboard[1]] == [ru.BTN_TAKE, ru.BTN_SKIP]
    # «Позже» второй раз — уже отмечено
    cb2 = fake_callback(f"l:{rid}")
    await cb_card(cb2, storage, cfg)
    cb2.answer.assert_awaited_once_with(ru.CB_ALREADY)
    # из списка «Отложенные» можно взять
    cb3 = fake_callback(f"t:{rid}")
    await cb_card(cb3, storage, cfg)
    assert (await storage.get_post(rid))["status"] == "taken"


async def test_cancel_collapses(storage, cfg):
    rid = await _sent_post(storage)
    cb = fake_callback(f"x:{rid}")
    await cb_card(cb, storage, cfg)
    cb.answer.assert_awaited_once_with(ru.CB_SKIPPED)
    assert "Пропущено" in cb.message.edit_text.await_args.args[0]
    assert cb.message.edit_text.await_args.kwargs["reply_markup"] is None


async def test_unknown_post(storage, cfg):
    cb = fake_callback("t:9999")
    await cb_card(cb, storage, cfg)
    cb.answer.assert_awaited_once_with(ru.CB_GONE)


def _message(user_id: int, text: str, chat_type: str = "private") -> Message:
    return Message.model_validate(
        {
            "message_id": 1,
            "date": datetime.now(timezone.utc),
            "chat": {"id": user_id, "type": chat_type},
            "from": {"id": user_id, "is_bot": False, "first_name": "U"},
            "text": text,
        }
    )


def _callback(user_id: int) -> CallbackQuery:
    return CallbackQuery.model_validate(
        {
            "id": "1",
            "chat_instance": "c",
            "data": "m:home",
            "from": {"id": user_id, "is_bot": False, "first_name": "U"},
        }
    )


async def test_first_start_claims_owner_others_refused(storage):
    mw = OwnerOnlyMiddleware(OwnerService(storage, env_owner=None))
    handler = AsyncMock(return_value="ok")
    with patch.object(Message, "answer", new=AsyncMock()) as answer:
        # не /start от незнакомца, когда владельца нет — отказ
        assert await mw(handler, _message(5, "привет"), {}) is None
        data: dict = {}
        assert await mw(handler, _message(10, "/start"), data) == "ok"
        assert data["new_owner"] is True and await storage.get_owner() == 10
        assert await mw(handler, _message(10, "/status"), {}) == "ok"
        assert await mw(handler, _message(20, "/start"), {}) is None
        answer.assert_awaited_with(ru.NOT_OWNER)
    assert handler.await_count == 2


async def test_env_owner_and_callback_refusal(storage):
    mw = OwnerOnlyMiddleware(OwnerService(storage, env_owner=42))
    handler = AsyncMock(return_value="ok")
    with patch.object(Message, "answer", new=AsyncMock()):
        assert await mw(handler, _message(7, "/start"), {}) is None
        assert await storage.get_owner() is None  # env-владелец не перезаписывается
    with patch.object(CallbackQuery, "answer", new=AsyncMock()) as cb_answer:
        assert await mw(handler, _callback(7), {}) is None
        cb_answer.assert_awaited_once()
        assert await mw(handler, _callback(42), {}) == "ok"


async def test_group_messages_ignored(storage):
    mw = OwnerOnlyMiddleware(OwnerService(storage, env_owner=None))
    handler = AsyncMock()
    with patch.object(Message, "answer", new=AsyncMock()) as answer:
        assert await mw(handler, _message(-100, "/start", "group"), {}) is None
        answer.assert_not_awaited()
    assert await storage.get_owner() is None


async def test_parallel_start_same_user_not_refused(storage):
    import asyncio

    mw = OwnerOnlyMiddleware(OwnerService(storage, env_owner=None))
    handler = AsyncMock(return_value="ok")
    with patch.object(Message, "answer", new=AsyncMock()) as answer:
        res = await asyncio.gather(*(mw(handler, _message(10, "/start"), {}) for _ in range(3)))
    assert res == ["ok", "ok", "ok"]
    answer.assert_not_awaited()
