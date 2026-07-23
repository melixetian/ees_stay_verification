# ees_stay_verification

Небольшая Python-утилита для проверки готовности результата EU EES Stay Verification на официальном сайте:

https://travel-europe.europa.eu/ees/check-how-long-you-can-stay

Программа открывает Chromium через Playwright, заполняет форму из JSON-конфига, ждёт ручного решения CAPTCHA, отправляет форму, показывает результат в консоли и сохраняет полный ответ API в историю.

> CAPTCHA не обходится и не автоматизируется: её нужно решить вручную в открывшемся браузере.

## Структура проекта

```text
configs/                    # локальные JSON-конфиги пользователей
  example.json              # пример конфига, хранится в git
src/ees_stay_verification/  # код приложения
history/                    # история проверок, не хранится в git
user_data/                  # persistent profile Chromium, не хранится в git
debug/                      # скриншот/HTML последней ошибки, не хранится в git
Dockerfile
docker-compose.yml
requirements.txt
```

## Конфигурация

Скопируйте пример и заполните своими данными:

```bash
cp configs/example.json configs/config.json
```

Для нескольких пользователей создайте отдельные файлы:

```bash
cp configs/example.json configs/ann.json
cp configs/example.json configs/narek.json
```

Формат конфига:

```json
{
  "document_type": "P",
  "passport_number": "123456789",
  "issuing_country": "RUS",
  "member_state": "ITA",
  "entry_date": "2026-08-07",
  "exit_date": "2026-08-24"
}
```

Личные конфиги не хранятся в репозитории: в git остаётся только `configs/example.json`.

## Запуск локально

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m playwright install chromium
PYTHONPATH=src python -m ees_stay_verification
```

По умолчанию используется `configs/config.json`.

### Выбор пользователя

Короткий флаг профиля выбирает файл `configs/<name>.json`, отдельную историю и отдельный браузерный профиль:

```bash
PYTHONPATH=src python -m ees_stay_verification --ann
PYTHONPATH=src python -m ees_stay_verification --narek
```

Можно явно указать пути:

```bash
PYTHONPATH=src python -m ees_stay_verification --config configs/ann.json --history history/ann_history.json --profile user_data/ann
```

## Запуск через Docker

Для удобства добавлен `Makefile`. Соберите образ:

```bash
make build
```

Запустите дефолтный профиль (`configs/config.json`):

```bash
make run
```

Запустите конкретного пользователя (`configs/ann.json`):

```bash
make run ann
```

То же самое можно выполнить напрямую через Docker Compose:

```bash
docker compose build
docker compose run --rm ees-stay-verification ees-stay-verification --ann
```

Контейнер монтирует локальные папки `configs/`, `history/`, `user_data/` и `debug/`, поэтому конфиги, история и браузерный профиль сохраняются между запусками.

## Полезные команды

```bash
make help       # показать доступные команды
make check      # compileall + ruff
make local-run  # локальный запуск без Docker
make clean      # удалить Python cache
```
