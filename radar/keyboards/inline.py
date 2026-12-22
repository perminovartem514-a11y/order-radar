"""Inline-клавиатуры. callback_data короткие (≤ 64 байт), без чувствительных данных."""

from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup

from radar.services.reply_link import reply_chat_url
from radar.texts import ru


def menu(hide_exchange: bool = False, bots_only: bool = False) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text=ru.BTN_STATUS, callback_data="m:status"),
                InlineKeyboardButton(text=ru.BTN_CHANNELS, callback_data="m:channels"),
            ],
            [
                InlineKeyboardButton(text=ru.BTN_LATER, callback_data="m:later"),
                InlineKeyboardButton(text=ru.BTN_HELP, callback_data="m:help"),
            ],
            [
                InlineKeyboardButton(
                    text=ru.BTN_ALL_TOPICS if bots_only else ru.BTN_BOTS_ONLY,
                    callback_data="m:bots",
                ),
                InlineKeyboardButton(
                    text=ru.BTN_SHOW_EXCHANGE if hide_exchange else ru.BTN_HIDE_EXCHANGE,
                    callback_data="m:exchange",
                ),
            ],
        ]
    )


def back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=ru.BTN_MENU, callback_data="m:home")]])


def has_direct_chat(post: dict | None) -> bool:
    return bool(post and post.get("contact_kind") == "direct" and post.get("contact_url"))


def chat_url_with_reply(post: dict | None) -> str | None:
    """Чат клиента с подставленным откликом из карточки (posts.draft_text) или None."""
    if not post:
        return None
    return reply_chat_url(post, post.get("draft_text"))


def yes_row(url: str, post: dict | None) -> list[InlineKeyboardButton]:
    """Главная кнопка «✅ Да — открыть чат» (прямой контакт) или «✅ Да — открыть пост».

    Для прямого контакта, если можно, сразу подставляет отклик в поле ввода чата.
    """
    if has_direct_chat(post):
        return [InlineKeyboardButton(text=ru.BTN_YES_CHAT, url=chat_url_with_reply(post) or post["contact_url"])]
    return [InlineKeyboardButton(text=ru.BTN_YES_POST, url=url)]


def take_button(row_id: int, post: dict | None) -> InlineKeyboardButton:
    """«✅ Взять»: ссылка на чат клиента с откликом в поле ввода, иначе прежняя callback-кнопка.

    Ссылка-кнопка не сообщает боту о нажатии, поэтому рядом остаётся «☑️ Взял» для отметки статуса.
    """
    link = chat_url_with_reply(post) if has_direct_chat(post) else None
    if link:
        return InlineKeyboardButton(text=ru.BTN_TAKE, url=link)
    return InlineKeyboardButton(text=ru.BTN_TAKE, callback_data=f"t:{row_id}")


def write_row(post: dict | None) -> list[InlineKeyboardButton]:
    """Кнопка прямого Telegram-контакта."""
    if has_direct_chat(post):
        return [InlineKeyboardButton(text=ru.BTN_YES_CHAT, url=post["contact_url"])]
    return []


def card(row_id: int, url: str, *, snoozed: bool = False, post: dict | None = None) -> InlineKeyboardMarkup:
    take = take_button(row_id, post)
    actions = [take]
    if take.url:
        actions.append(InlineKeyboardButton(text=ru.BTN_MARK_TAKEN, callback_data=f"t:{row_id}"))
    if not snoozed:
        actions.append(InlineKeyboardButton(text=ru.BTN_SNOOZE, callback_data=f"l:{row_id}"))
    actions.append(InlineKeyboardButton(text=ru.BTN_SKIP, callback_data=f"x:{row_id}"))
    rows: list[list[InlineKeyboardButton]] = [yes_row(url, post), actions]
    extra: list[InlineKeyboardButton] = []
    if post and post.get("bucket") == "A":
        extra.append(InlineKeyboardButton(text=ru.BTN_DRAFT, callback_data=f"d:{row_id}"))
    if has_direct_chat(post):
        extra.append(InlineKeyboardButton(text=ru.BTN_OPEN, url=url))
    if extra:
        rows.append(extra)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def open_only(url: str, post: dict | None = None) -> InlineKeyboardMarkup:
    rows = [yes_row(url, post)]
    if has_direct_chat(post):
        rows.append([InlineKeyboardButton(text=ru.BTN_OPEN, url=url)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def later_list(row_ids: list[int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    line: list[InlineKeyboardButton] = []
    for i, rid in enumerate(row_ids, 1):
        line.append(InlineKeyboardButton(text=ru.LATER_SHOW_BTN.format(i=i), callback_data=f"s:{rid}"))
        if len(line) == 3:
            rows.append(line)
            line = []
    if line:
        rows.append(line)
    rows.append([InlineKeyboardButton(text=ru.BTN_MENU, callback_data="m:home")])
    return InlineKeyboardMarkup(inline_keyboard=rows)
