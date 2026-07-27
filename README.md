# ees_stay_verification

Небольшая Python-утилита для проверки готовности результата EU EES Stay Verification на официальном сайте:

https://travel-europe.europa.eu/ees/check-how-long-you-can-stay

Программа открывает Chromium через Playwright, заполняет форму из JSON-конфига, ждёт ручного решения CAPTCHA, отправляет форму, показывает результат в консоли и сохраняет полный ответ API в историю.

> CAPTCHA не обходится и не автоматизируется: её нужно решить вручную в открывшемся браузере.

## Структура проекта

```text
configs/                    # локальные JSON-конфиги пользователей
  example.json              # пример конфига, хранится в git
ees_stay_verification/      # код приложения
history/                    # история проверок, не хранится в git
user_data/                  # persistent profile Chromium, не хранится в git
debug/                      # скриншот/HTML последней ошибки, не хранится в git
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
make install
make run
```

По умолчанию используется `configs/config.json`.

Если используете `direnv`, можно не выполнять `source .venv/bin/activate` вручную:

```bash
direnv allow
make install
make run
```

### Выбор пользователя

Короткий флаг профиля выбирает файл `configs/<name>.json`, отдельную историю и отдельный браузерный профиль:

```bash
make run ann
make run narek
```

Можно явно указать пути:

```bash
python -m ees_stay_verification --config configs/ann.json --history history/ann_history.json --profile user_data/ann
```

## Полезные команды

```bash
make help       # показать доступные команды
make install    # установить зависимости и Chromium для Playwright
make run        # локальный запуск с configs/config.json
make run ann    # локальный запуск с configs/ann.json
make check      # compileall + ruff
make clean      # удалить Python cache
```
