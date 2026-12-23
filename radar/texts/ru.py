"""Все тексты бота в одном месте (HTML parse_mode). Править можно без знания кода."""

START_CAPTION = (
    "<b>📡 РАДАР ЗАКАЗОВ</b>\n\n"
    "<blockquote>"
    "📡 Каналов в работе: <b>{channels}</b>\n"
    "🎯 Режим: <b>{mode}</b>\n"
    "🤖 ИИ-отклики: <b>{llm}</b>\n"
    "⏱ Цикл: каждые <b>{interval} мин</b>"
    "</blockquote>\n\n"
    "Новые заказы приходят автоматически. Выбери раздел ниже:"
)
START_MODE_ALL = "Разовые заказы (без SMM, видео и фото)"
START_MODE_BOTS = "Только Telegram-боты"
START_NEW_OWNER = "\n\n🔐 <i>Теперь бот отвечает только тебе.</i>"

NOT_OWNER = "Это личный бот, он работает только для своего владельца. Извини 🙏"
UNKNOWN_INPUT = "Выбери кнопку ниже или команду /start, /status, /channels, /later, /help."

BTN_STATUS = "📊 Статус"
BTN_LATER = "⏰ Отложенные"
BTN_CHANNELS = "📡 Каналы"
BTN_HELP = "❓ Помощь"
BTN_MENU = "← В меню"
BTN_TAKE = "✅ Взять"
BTN_MARK_TAKEN = "☑️ Взял"
BTN_SNOOZE = "⏰ Позже"
BTN_SKIP = "✖️ Скрыть"
BTN_OPEN = "Пост ↗"
BTN_DRAFT = "🔄 Другой отклик"
BTN_WRITE = "💬 Написать {contact}"
BTN_YES_CHAT = "✅ Да — открыть чат"
BTN_YES_POST = "✅ Да — открыть пост"
BTN_HIDE_EXCHANGE = "🔕 Без бирж"
BTN_SHOW_EXCHANGE = "🔔 С биржами"
BTN_BOTS_ONLY = "🤖 Только боты"
BTN_ALL_TOPICS = "🎯 Все заказы"

CB_EXCHANGE_HIDDEN = "Биржевые заказы скрыты: приходят только с прямым контактом"
CB_EXCHANGE_SHOWN = "Биржевые заказы снова приходят (без звука)"
CB_BOTS_ONLY = "Режим: только заказы на Telegram-боты"
CB_ALL_TOPICS = "Режим: разовые заказы (без SMM, видео и фото)"

CARD_HEADER_NEW = "{icon} <b>{category}</b>"
CARD_HEADER_BUCKET_B = "🔵 <b>Агентам</b> · {icon} {category}"
CARD_HEADER_TAKEN = "✅ <b>Взято</b> · {icon} {category}"
CARD_HEADER_SNOOZED = "⏰ <b>Отложено до {until}</b> · {icon} {category}"
CARD_HEADER_REMIND = "🔔 <b>Напоминание</b> · {icon} {category}"
CARD_SKIPPED = '✖️ <s>{title}</s>\n<i>Пропущено</i> · <a href="{url}">пост</a>'

CARD_BUDGET = "<b>💰 {budget}</b>"
CARD_DEADLINE = "⏳ Срок: {deadline}"
CARD_SOURCE = '📍 <a href="{url}">@{channel}</a> · {posted}'
CARD_DIRECT = "☎️ <b>Прямой контакт: {contact}</b>"
CARD_OTHER = "📞 Контакт: {contact}"
CARD_EXCHANGE = "🕓 Через {source}, с задержкой"
CARD_NO_CONTACT = "🕓 Без прямого контакта — отклик через пост"

CARD_DRAFT_BLOCK = "💬 <b>Отклик (нажми, чтобы скопировать):</b>\n<code>{draft}</code>"
DRAFT_HEADER = "💬 <b>Новый отклик ({source})</b> — нажми на текст, чтобы скопировать. Клиенту ничего не отправлено:"

TAKEN_MESSAGE = (
    '✅ <b>Взято в работу: {title}</b>\n\n'
    '<blockquote>{contacts}</blockquote>\n\n'
    'Оригинал: <a href="{url}">@{channel}</a>'
)
TAKEN_CONTACTS = "<b>Как связаться:</b>\n{items}"
TAKEN_NO_CONTACTS = "В посте нет прямого контакта — откликайся через оригинальный пост или бот канала."

CB_TAKEN = "Взято ✅"
CB_SNOOZED = "Напомню в {until}"
CB_SKIPPED = "Скрыто"
CB_ALREADY = "Уже отмечено"
CB_GONE = "Заказ не найден"

LATER_EMPTY = (
    "<b>⏰ ОТЛОЖЕННЫЕ</b>\n\n"
    "<blockquote>Пока пусто. Нажми «⏰ Позже» на любой карточке — заказ появится здесь.</blockquote>"
)
LATER_HEADER = "<b>⏰ ОТЛОЖЕННЫЕ</b> · {n}\n"
LATER_ITEM = '{i}. <a href="{url}">{title}</a>\n    <i>напомню {until}</i>'
LATER_SHOW_BTN = "Показать {i}"

STATUS = (
    "<b>📊 СТАТУС РАДАРА</b>\n\n"
    "<blockquote>"
    "{state}\n"
    "🎯 Режим: <b>{topics}</b>\n"
    "🤖 ИИ-отклики: <b>{mode}</b>\n"
    "📡 Каналы: <b>{ok} из {total}</b> отвечают\n"
    "🕒 Последний цикл: <b>{last}</b>"
    "</blockquote>\n\n"
    "<b>📈 За последние 24 часа</b>\n"
    "<blockquote>"
    "Просмотрено постов: <b>{seen}</b>\n"
    "Подошло заказов: <b>{matched}</b>\n"
    "✅ Взято: <b>{taken}</b> · ⏰ Отложено: <b>{snoozed}</b> · ✖️ Скрыто: <b>{cancelled}</b>"
    "</blockquote>"
)
STATE_RUNNING = "🟢 Работает · цикл каждые <b>{interval} мин</b>"
STATE_STARTING = "🟡 Запускается · идёт первый цикл"
MODE_LLM = "{provider} + фильтр"
MODE_KEYWORDS = "шаблон (без ИИ)"
TOPICS_BOTS = "только Telegram-боты"
TOPICS_ALL = "все быстрые разовые заказы"

CHANNELS_HEADER = (
    "<b>📡 КАНАЛЫ</b> · {n}\n\n"
    "<blockquote>🟢 Активных: <b>{ok}</b> · ⚪️ Ожидают: <b>{wait}</b> · ⚠️ Ошибки: <b>{err}</b></blockquote>\n"
)
CHANNEL_ITEM = '{icon} <a href="https://t.me/{channel}">@{channel}</a> <i>{note}</i>'
CHANNEL_NOTE_LAST = "пост {last}"
CHANNEL_NOTE_WAIT = "ожидает"
CHANNEL_NOTE_ERR = "не отвечает"
CHANNELS_MORE = "\n<i>…и ещё {rest} каналов</i>"

HELP = (
    "<b>❓ ПОМОЩЬ</b>\n\n"
    "<blockquote>"
    "<b>Карточка заказа:</b>\n"
    "• <b>✅ Да — открыть чат / пост</b> — переход к заказчику (бот сам ничего не отправляет)\n"
    "• <b>✅ Взять</b> — если у заказа есть @username заказчика, открывает чат с ним, "
    "и отклик уже стоит в поле ввода (сам не отправляется). Иначе отмечает заказ и показывает контакты\n"
    "• <b>☑️ Взял</b> — появляется рядом с «✅ Взять», когда та открывает чат: отмечает заказ взятым\n"
    "• <b>⏰ Позже</b> — напомнит через {snooze}\n"
    "• <b>✖️ Скрыть</b> — сворачивает карточку\n"
    "• <b>💬 Отклик</b> — тапни по тексту, чтобы скопировать в один клик"
    "</blockquote>\n\n"
    "<blockquote>"
    "<b>Команды:</b>\n"
    "/start — главный экран и обложка\n"
    "/status — статус радара и статистика\n"
    "/channels — список каналов\n"
    "/later — отложенные заказы\n"
    "/bots — все заказы / только боты\n"
    "/exchange — скрыть или показать биржи\n"
    "/help — эта справка"
    "</blockquote>"
)

ERROR = "Что-то пошло не так. Попробуй ещё раз через минуту."
NEVER = "ещё не было"
