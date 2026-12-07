# 🛰 Радар заказов (@tema_order_radar_bot)

Личный Telegram-бот: каждые 5 минут читает публичные фриланс-каналы (веб-лента `https://t.me/s/<канал>`,
без логина и userbot), отбирает заказы (по умолчанию — только разработка Telegram-ботов и mini apps;
все темы включаются командой /bots), и присылает владельцу карточку с кнопками «✅ Взять», «⏰ Позже», «✖️ Отмена».

## Структура
```
radar/
  handlers/   access.py (только владелец), menu.py (/start, Статус, Отложенные, Каналы), cards.py (кнопки карточки)
  services/   fetcher → parser → prefilter/classifier → radar (цикл) ; cards/screens (тексты экранов)
  llm/        GigaChat или любой OpenAI-совместимый API; промпт защищён от prompt injection, ответ — JSON
  storage/    SQLite (дедуп по (channel, post_id), атомарные переходы статусов)
  texts/ru.py все тексты бота   keyboards/inline.py клавиатуры
channels.txt  список каналов (по одному в строке)
scripts/      start.sh / stop.sh / run_forever.sh (автоперезапуск), render_previews.py (PNG-макеты)
```

## Настройки (env, см. .env.example)
- `BOT_TOKEN` — обязательно. Токен только в env/секретах хостинга, в коде и логах его нет.
- `OWNER_CHAT_ID` — необязательно: без него владельцем становится первый, кто нажал /start в личке (сохраняется в БД).
- `GIGACHAT_CREDENTIALS` — ключ авторизации GigaChat (Freemium для физлиц). Без ключа работает фильтр по ключевым словам.
- либо `LLM_BASE_URL` + `LLM_API_KEY` + `LLM_MODEL` — любой OpenAI-совместимый API (например, OpenRouter `:free`-модели).
- `DB_PATH` — путь к SQLite на постоянном диске (по умолчанию `data/radar.db`).

## Запуск на этом компьютере
```
scripts/start.sh     # фон + автоперезапуск, логи: logs/bot.log (JSON)
scripts/stop.sh
```

## Проверки
```
.venv/bin/python -m pytest -q
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/python scripts/render_previews.py   # PNG в previews/
```

## Деплой на хостинг
Любая платформа, где работает долгоживущий Python-процесс: `pip install -r requirements.txt`, команда запуска
`python -m radar.main`, переменные `BOT_TOKEN`, `DB_PATH=/<постоянный диск>/radar.db`. Long polling, порты не нужны.
Важно: одновременно может работать только ОДНА копия бота (иначе Telegram вернёт конфликт getUpdates) —
перед запуском на хостинге остановить копию на этом компьютере (`scripts/stop.sh`).

## Прямые контакты (05.12.2026)

Детектор: `radar/services/contacts.py`. Для каждого поста сохраняются `contact_kind` (direct | other | exchange | none),
`contact`, `contact_url`, `contact_source` (колонки добавляются миграцией при старте, старые посты размечаются сами).

- **direct** — @username или t.me/username человека. Карточка: «☎️ Прямой контакт», кнопка «💬 Написать», сообщение со звуком.
- **exchange** — freelance.tg/Profi, Kwork, hh.ru, форма, чужой бот: «🕓 Через …, с задержкой», сообщение без звука.
- Не считаются контактом: боты (…bot), свои каналы из channels.txt, t.me/+инвайты, addlist, ссылки на посты,
  имена из рекламного хвоста и имена, повторяющиеся в ≥4 постах канала (подписи каналов), список `STATIC_EXCLUDE`.
- В очереди заказы с прямым контактом идут первыми. `/exchange` или кнопка в меню — скрыть/показать биржевые заказы.
- `/bots` или кнопка «Только боты» / «Все темы» — режим только заказов на Telegram-боты (включён по умолчанию).
- Бэкапы перед миграцией: `data/radar.db.bak-*`, `channels.txt.bak-*`.

## Деплой на FadeHost (бесплатный план, загрузка кода)

1. `.venv/bin/python scripts/build_bundle.py` → `/workspace/order_radar_deploy/radar.zip` (код, без секретов) и `radar.db` (снимок БД).
2. Приложение: Telegram bot → Upload your code; язык Python (3.13); команда запуска `python -m radar.main`; веб-адрес НЕ включать (иначе бесплатное приложение засыпает).
3. Переменные окружения (значения только в панели): `BOT_TOKEN`, `OWNER_CHAT_ID`, `DATA_DIR=/data/storage`, `TZ=Europe/Moscow`.
4. Перенос данных: остановить локальный бот (два polling на один токен = Conflict), сделать свежий снимок, остановить приложение на FadeHost, загрузить `radar.db` в Files → `/data/storage/`, запустить.
