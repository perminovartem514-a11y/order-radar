"""Все тексты бота в одном месте (HTML parse_mode). Править можно без знания кода."""

START = (
    "🛰 <b>Радар заказов</b>\n\n"
    "Я слежу за фриланс-каналами в Telegram и присылаю только те заказы, "
    "которые ИИ-агент может сделать сам: картинки и логотипы, Telegram-боты, "
    "лендинги и простые сайты, тексты, скрипты и автоматизации.\n\n"
    "На каждой карточке три кнопки:\n"
    "✅ <b>Взять</b> — пришлю контакт заказчика\n"
    "⏰ <b>Позже</b> — отложу и напомню через {snooze}\n"
    "✖️ <b>Отмена</b> — уберу карточку\n\n"
    "☎️ Заказы с прямым контактом (@username заказчика) приходят со звуком и с кнопкой «Написать». "
    "Заказы через биржи и Profi приходят с задержкой, поэтому без звука; "
    "их можно скрыть кнопкой ниже или командой /exchange.\n\n"
    "Проверяю {channels} каналов каждые {interval} мин."
)
START_BOTS_ONLY = (
    "\n\n🤖 Сейчас присылаю только заказы на разработку Telegram-ботов и mini apps. "
    "Вернуть все темы — кнопкой ниже или командой /bots."
)
START_ALL_TOPICS = (
    "\n\n📋 Сейчас присылаю все подходящие темы. Только заказы на боты — кнопкой ниже или командой /bots."
)
START_NEW_OWNER = "\n\n🔐 Теперь бот отвечает только тебе."
NOT_OWNER = "Это личный бот, он работает только для своего владельца. Извини 🙏"
UNKNOWN_INPUT = "Я понимаю кнопки ниже и команды /status, /later, /channels, /bots, /exchange."

BTN_STATUS = "📊 Статус"
BTN_LATER = "⏰ Отложенные"
BTN_CHANNELS = "📡 Каналы"
BTN_MENU = "← В меню"
BTN_TAKE = "✅ Взять"
BTN_SNOOZE = "⏰ Позже"
BTN_SKIP = "✖️ Скрыть"
BTN_OPEN = "Открыть пост ↗"
BTN_DRAFT = "🔄 Другой отклик"
DRAFT_HEADER = "✍️ <b>Черновик отклика</b> ({source}) — только для тебя, клиенту ничего не отправлено. Проверь и отправь сам:"

CARD_HEADER_NEW = "🛰 <b>Новый заказ</b> · {category}"
CARD_HEADER_TAKEN = "✅ <b>Взято</b> · {category}"
CARD_HEADER_SNOOZED = "⏰ <b>Отложено до {until}</b> · {category}"
CARD_HEADER_REMIND = "🔔 <b>Напоминаю</b> · {category}"
CARD_SKIPPED = '✖️ <s>{title}</s>\n<i>Пропущено</i> · <a href="{url}">пост</a>'
CARD_DIRECT = "☎️ <b>Прямой контакт: {contact}</b> — пиши сразу"
CARD_OTHER = "📞 Контакт в тексте: {contact}"
CARD_EXCHANGE = "🕓 Через {source}, с задержкой — другие могли уже откликнуться"
CARD_NO_CONTACT = "🕓 Прямого контакта нет — отклик через пост, с задержкой"
BTN_WRITE = "💬 Написать {contact}"
BTN_YES_CHAT = "✅ Да — открыть чат"
BTN_YES_POST = "✅ Да — открыть пост"
CARD_DRAFT_BLOCK = "✍️ <b>Готовый отклик</b> ({source}) — тапни, чтобы скопировать:\n<pre>{draft}</pre>"
BTN_HIDE_EXCHANGE = "🔕 Скрыть биржевые"
BTN_SHOW_EXCHANGE = "🔔 Показать биржевые"
BTN_BOTS_ONLY = "🤖 Только боты"
BTN_ALL_TOPICS = "📋 Все темы"
CB_EXCHANGE_HIDDEN = "Биржевые заказы скрыты: приходят только с прямым контактом"
CB_EXCHANGE_SHOWN = "Биржевые заказы снова приходят, но без звука"
CB_BOTS_ONLY = "Режим: только заказы на Telegram-боты"
CB_ALL_TOPICS = "Режим: все подходящие темы"
CARD_BUDGET = "💰 {budget}"
CARD_DEADLINE = "⏳ {deadline}"
CARD_SOURCE = '📍 <a href="{url}">@{channel}</a> · {posted}'
CARD_WHY = "💡 {why}"

TAKEN_MESSAGE = '✅ <b>Берём: {title}</b>\n\n{contacts}\n\nОригинал: <a href="{url}">@{channel}</a>'
TAKEN_CONTACTS = "<b>Как связаться</b>\n{items}"
TAKEN_NO_CONTACTS = "В посте нет прямого контакта — откликайся через оригинальный пост или бот канала."

CB_TAKEN = "Взято ✅"
CB_SNOOZED = "Напомню в {until}"
CB_SKIPPED = "Убрал"
CB_ALREADY = "Уже отмечено"
CB_GONE = "Заказ не найден"

LATER_EMPTY = "⏰ <b>Отложенные</b>\n\nПока пусто. Нажми «Позже» на карточке — заказ появится здесь."
LATER_HEADER = "⏰ <b>Отложенные</b> · {n}\n"
LATER_ITEM = '{i}. <a href="{url}">{title}</a>\n    <i>напомню {until}</i>'
LATER_SHOW_BTN = "Показать {i}"

STATUS = (
    "📊 <b>Статус радара</b>\n\n"
    "{state}\n"
    "Фильтр: {mode}\n"
    "Темы: {topics}\n"
    "Каналы: {ok} из {total} отвечают\n"
    "Последняя проверка: {last}\n\n"
    "<b>За 24 часа</b>\n"
    "Просмотрено постов: {seen}\n"
    "Подошло заказов: {matched}\n"
    "Взято {taken} · Отложено {snoozed} · Пропущено {cancelled}"
)
STATE_RUNNING = "🟢 Работает, проверка каждые {interval} мин."
STATE_STARTING = "🟡 Запускается, первая проверка идёт"
MODE_LLM = "нейросеть ({provider}) + ключевые слова"
MODE_KEYWORDS = "ключевые слова (нейросеть не подключена)"
TOPICS_BOTS = "только Telegram-боты (переключить: /bots)"
TOPICS_ALL = "все подходящие (переключить: /bots)"

CHANNELS_HEADER = "📡 <b>Каналы</b> · {n}\n"
CHANNEL_ITEM = '{icon} <a href="https://t.me/{channel}">@{channel}</a> <i>{note}</i>'
CHANNEL_NOTE_LAST = "свежий пост {last}"
CHANNEL_NOTE_WAIT = "ещё не проверен"
CHANNEL_NOTE_ERR = "не отвечает"

ERROR = "Что-то пошло не так. Попробуй ещё раз через минуту."
NEVER = "ещё не было"
