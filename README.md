# Генерация постов в VK и Telegram

Проект переведен из набора отдельных скриптов в единый пакет:

1. `app/` - backend API на FastAPI.
2. `frontend/` - простой web-интерфейс.
3. `docs/` - ТЗ для backend и frontend разработчиков, плюс план координации.
4. `test.py` и старые модули сохранены для совместимости с legacy-сценарием.

## Что умеет пакет
1. Генерировать текст поста через OpenAI.
2. Генерировать промпт и изображение.
3. Публиковать в VK.
4. Публиковать в Telegram.
5. Работать через единый web-интерфейс.

## Быстрый старт
1. Создать `.env` по образцу `.env.example`.
2. Заполнить ключи OpenAI, VK и Telegram.
3. Установить зависимости:

```bash
pip install -r requirements.txt
```

4. Запустить приложение:

```bash
python main.py
```

5. Открыть в браузере [http://127.0.0.1:8000](http://127.0.0.1:8000).

Чтобы локально поднять API и Telegram-бота вместе (как на Railway):

```bash
python start.py
```

## Диалоговый режим Telegram-бота
Каноническая реализация — `app/genpost_bot.py`. Корневой `genpost_bot.py` — тонкая обёртка, чтобы старая команда продолжала работать.

```bash
python genpost_bot.py
```

или:

```bash
python -m app.genpost_bot
```

Что умеет бот:
1. Спрашивает нишу или продукт клиента.
2. Спрашивает цель поста.
3. Предлагает несколько тем на выбор.
4. Генерирует черновик после выбора темы.
5. Публикует в Telegram, VK или сразу в обе площадки.
6. Опционально: trial, подписка, оплата через YooKassa и внешние webhooks (см. ниже).

### Монетизация (`MONETIZATION_ENABLED`)

В `.env` флаг `MONETIZATION_ENABLED` переключает два режима.

**`false` (значение по умолчанию в `.env.example`)** — удобно при передаче проекта заказчику или пока не настроена оплата:

- лимит на число генераций **не применяется**;
- в интерфейсе бота **нет** счётчиков trial и напоминаний о подписке;
- команда `/plan` сообщает, что действует полный доступ;
- админ-команды оплаты (`/grant_sub`, `/invoice`) **не попадают** в меню команд бота;
- эндпоинты `POST /api/payments/subscription-webhook` и `POST /api/payments/yookassa-webhook` отвечают `503`, пока монетизация выключена.

Переменные вроде `SUBSCRIPTION_PRICE_RUB` и ключи YooKassa можно оставить в `.env` пустыми: они не используются, пока `MONETIZATION_ENABLED=false`.

**`true`** — режим SaaS:

- после исчерпания `TRIAL_FREE_POSTS` показывается пейволл и ссылка из `SUBSCRIPTION_PAYMENT_URL` (если задана);
- `/plan` показывает trial или активную подписку;
- для админа (`ADMIN_CHAT_ID`): `/grant_sub`, `/invoice` и скрипт `scripts/create_yookassa_payment.py`;
- webhooks оплаты работают при корректных секретах и настройках провайдера.

## Переменные окружения
Обязательные для работы ядра:

1. `OPENAI_API_KEY`
2. `VK_API_KEY`
3. `VK_GROUP_ID`
4. `TELEGRAM_BOT_TOKEN`
5. `TELEGRAM_CHAT_ID`

Дополнительно: `MONETIZATION_ENABLED`, `TRIAL_FREE_POSTS`, `SUBSCRIPTION_*`, `YOOKASSA_*`, `PAYMENT_WEBHOOK_SECRET`, `GENPOST_DATA_DIR` — см. комментарии в `.env.example`.

## Данные между деплоями (Railway Volume)

JSON-состояние бота, события оплаты и сгенерированные картинки больше не должны жить рядом с кодом: при каждом деплое Railway поднимает новый контейнер и эти файлы пропадают.

Все runtime-файлы пишутся в **один** каталог, общий для web API и бота:

| Файл / каталог | Назначение |
| --- | --- |
| `genpost_bot_state.json` | сессии, trial |
| `genpost_bot_analytics.json` | события, подписки, `payment_events` (webhooks оплаты) |
| `genpost_bot_runtime.json` | polling offset |
| `genpost_bot.lock` | защита от двух экземпляров polling |
| `generated_images/` | локальные картинки (`local://…`) |

Откуда берётся каталог (первый непустой):

1. `GENPOST_DATA_DIR`
2. `RAILWAY_VOLUME_MOUNT_PATH` (Railway выставляет сам, если Volume примонтирован)
3. корень репозитория — локальный режим как раньше

Каталог создаётся автоматически. Если в новом месте файлов ещё нет, а в корне проекта или в `app/` остались старые — они копируются один раз, без перезаписи.

Volume на Railway крепится **только к одному сервису**. Поэтому API и бот запускаются вместе командой `python start.py` (см. `Procfile`, `nixpacks.toml`, `railway.toml`): web слушает `PORT`, бот polling идёт рядом и при падении перезапускается. Не поднимайте web и бота двумя отдельными сервисами — они не смогут делить Volume, и webhooks оплаты снова попадут в другой файл.

### Что сделать владельцу в Railway (после мержа этого PR)

1. В проекте откройте сервис приложения (тот, который уже деплоит этот репозиторий). Два отдельных сервиса «web» и «bot» не нужны.
2. Создайте Volume: Command Palette (`⌘K` / `Ctrl+K`) → **Add Volume**, либо правый клик по холсту проекта → **Add Volume**. Подключите Volume к этому сервису.
3. Mount path укажите **`/data`** (абсолютный путь). Railway сам выставит `RAILWAY_VOLUME_MOUNT_PATH=/data`.
4. В Variables сервиса задайте:
   - `GENPOST_DATA_DIR=/data` (явно; можно опустить, если Volume уже примонтирован в `/data`)
   - остальные секреты как раньше (`TELEGRAM_BOT_TOKEN`, `OPENAI_API_KEY`, …)
   - `PORT` Railway выставляет сам — не переопределяйте без нужды
5. Start Command должен быть **`python start.py`**. В репозитории это уже задано через `Procfile` / `nixpacks.toml` / `railway.toml`. Если в дашборде вручную стоит `python main.py` — замените на `python start.py`, иначе бот не запустится.
6. Задеплойте. В логах должна появиться строка `Runtime data directory: /data`. Файлы: `/data/genpost_bot_state.json`, `/data/genpost_bot_analytics.json`, `/data/genpost_bot_runtime.json`, `/data/generated_images/`.
7. Проверьте `GET /api/health` и что бот отвечает в Telegram. Оплата через webhook и `/plan` в боте читают один и тот же `genpost_bot_analytics.json`.

Volume недоступен на этапе build — писать данные можно только в start command (так и сделано).

## Тесты

```bash
python -m unittest discover -s tests -v
```

## API
1. `GET /api/health`
2. `GET /api/status`
3. `POST /api/generate`
4. `POST /api/publish`
5. `POST /api/payments/subscription-webhook` (автопродление подписки)
6. `POST /api/payments/yookassa-webhook` (адаптер YooKassa)

### Webhook оплаты подписки
- Endpoint: `POST /api/payments/subscription-webhook`
- Защита: заголовок `X-Webhook-Secret` должен совпадать с `PAYMENT_WEBHOOK_SECRET`
- Идемпотентность: повторный `event_id` не продлевает подписку второй раз

Пример payload:

```json
{
  "event_id": "pay_2026_03_27_0001",
  "provider": "cloudpayments",
  "status": "paid",
  "chat_id": "123456789",
  "amount_rub": 990,
  "period_days": 30
}
```

### YooKassa webhook
- Endpoint: `POST /api/payments/yookassa-webhook`
- Защита: заголовок `X-YooKassa-Token` должен совпадать с `YOOKASSA_WEBHOOK_TOKEN`
- Поддерживается событие только `payment.succeeded`
- В `object.metadata` должны быть:
  - `chat_id` — Telegram chat id клиента
  - `period_days` — необязательно (по умолчанию `SUBSCRIPTION_DEFAULT_DAYS`)

Пример `metadata` при создании платежа в YooKassa:

```json
{
  "chat_id": "123456789",
  "period_days": "30"
}
```

### Создание платежа YooKassa (готовый скрипт)
1. Заполните в `.env`:
   - `YOOKASSA_SHOP_ID`
   - `YOOKASSA_SECRET_KEY`
   - `TARGET_CHAT_ID` (chat id клиента в Telegram)
   - `SUBSCRIPTION_PRICE_RUB`
   - `SUBSCRIPTION_DEFAULT_DAYS`
2. Запустите:

```bash
python scripts/create_yookassa_payment.py
```

Скрипт вернет `confirmation_url` — отправьте эту ссылку клиенту для оплаты.

## Важно
Ранее в проекте секреты лежали прямо в `config.py`. Теперь `config.py` читает значения только из окружения. Старые ключи нужно считать скомпрометированными и заменить.
