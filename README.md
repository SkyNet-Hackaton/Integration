# SkyNet Signal — интегрированный демонстрационный MVP

Единая точка запуска четырёх модулей хакатонного кейса «Голосовая приёмная SkyNet»:

```
Baresip (учебный SIP-клиент)
  ↕ Asterisk / PJSIP + AudioSocket
Voice (STT + TTS + диалоговый транспорт)
  ↕ HTTP
Core (FSM, политики, подтверждение, SQLite)
  ↕ HTTP                         ↕ HTTP
AI (JEV / локальный классификатор + LLM)   CRM (оператор + руководитель)
```

Это **учебный прототип**, а не production-сервис. Все сервисы слушают только
loopback. Реальная инфраструктура SkyNet, биллинг, договоры и адресная база не
подключены; отсутствующие данные не выдумываются.

## Что где лежит

| Модуль | Каталог | Адрес |
|---|---|---|
| Core | `~/skynet-core-v02` | `http://127.0.0.1:8000` |
| AI | `~/skynet-ai-v01` | `http://127.0.0.1:8001` |
| Voice + PBX | `~/skynet-voice` | AudioSocket `8771/tcp`, HTTP `8772/tcp`, SIP `15060/udp` |
| CRM | `~/skynet-crm-integration` | `http://127.0.0.1:8080/`, руководитель `/manager.html` |
| RAG-панель | `~/skynet-signal/rag` | `http://127.0.0.1:8090/` |
| Интеграционные скрипты и отчёты | `~/skynet-signal` | этот каталог |

Канонические инструкции модулей: `~/skynet-core-v02/README.md`,
`~/skynet-ai-v01/README.md`, `~/skynet-voice/README.md`,
`~/skynet-crm-integration/README.md`. Здесь — только сборка и эксплуатация
интегрированной системы.

## Быстрый старт без Docker (браузерный голосовой канал, ~10 минут)

Путь, проверенный на чистых клонах: Core + AI + CRM + страница /call
(браузерный STT + TTS через OpenRouter). Asterisk/PBX не нужен.

```bash
git clone https://github.com/SkyNet-Hackaton/Core-Module.git
git clone https://github.com/SkyNet-Hackaton/AI.git
git clone https://github.com/SkyNet-Hackaton/CRM.git
git clone https://github.com/SkyNet-Hackaton/Integration.git

cp Integration/.env.example .env   # вставьте свой ключ: это единственный секрет

# 1. AI
cd AI && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
set -a; . ../.env; set +a
.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8001 &

# 2. Core
cd ../Core-Module && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
AI_URL=http://127.0.0.1:8001/v1/analyze AI_HEALTH_URL=http://127.0.0.1:8001/health \
  .venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 &

# 3. CRM + голосовая страница (phone_call.py работает рядом с serve_crm.py)
cd ../CRM && cp ../Integration/phone_call.py .
set -a; . ../.env; set +a
python3 phone_call.py &
```

Открыть: разговор — <http://127.0.0.1:8080/call>, CRM оператора —
<http://127.0.0.1:8080/>, руководитель — <http://127.0.0.1:8080/manager.html>.
Микрофон и браузер со Speech API (Chrome/Edge). Без ключа TTS молчит,
диалог остаётся текстовым (Core/AI работают локально).

## Требования

- Linux; для быстрого старта без Docker: Python 3.12+ и пакет `python3-venv`
  (Debian/Ubuntu: `sudo apt install python3-venv`), `git`.
- Для SIP-профиля: Docker Engine и Compose v2, `curl`, `ss` (iproute2).
- Уже собранные образы Core/AI/Voice/PBX и существующие named volumes:
  `skynet-ai-v01_integration-core-data`, `skynet-voice-linux_voice-models`.
- Файлы окружения существуют и **не коммитятся**:
  `~/skynet-ai-v01/.env`, `~/skynet-voice/runtime/voice-linux/voice.env`.
- Свободные loopback-порты 8000, 8001, 8080, 8771, 8772, 15060/udp и RTP
  22000–22019.
- Для живого звонка — рабочий микрофон/наушники и запущенный вручную
  `skynet-sip-client` (см. ниже).

Скрипты не печатают значения `.env`, SIP-пароль или токены.

## Запуск

```bash
~/skynet-signal/start.sh
```

По умолчанию Voice запускается в **half-duplex** профиле
(`SKYNET_VOICE_HALF_DUPLEX=1` в `runtime/voice-linux/voice.env`): микрофон
закрыт, пока агент говорит, поэтому эхо колонок не обрывает реплику. `start.sh`
читает режим из этого файла, переменная в shell его переопределяет. Full-duplex
(перебивание после ~0.35 с уверенной речи) включается так:

```bash
SKYNET_VOICE_HALF_DUPLEX=0 ~/skynet-signal/start.sh
```

Full-duplex на колонках ноутбука непригоден: живой звонок 18:44 показал, что
эхо агента принимается за речь и обрывает его же (`speech.interrupted`). Для
этого режима нужна гарнитура или AEC; подробности — `QA_REPORT.md` §14.5.1.

`start.sh`:

1. проверяет зависимости, каталоги, env-файлы и Docker;
2. поднимает Core и AI без пересборки и ждёт `/health` / `/health/ready`;
3. поднимает Voice и PBX с профилем `pbx`, ждёт HTTP и SIP-порт;
4. запускает ровно один `serve_crm.py`, пишет PID и лог в
   `~/.local/state/skynet-signal/`;
5. проверяет CRM и выполняет итоговый `status.sh --quiet`.

Повторный запуск не создаёт второй CRM и не пересоздаёт тома.

## Проверка состояния

```bash
~/skynet-signal/status.sh
```

Проверяются контейнеры и health, HTTP Core/AI/CRM, порты Voice/PBX, PID и
`cwd` CRM, реальные счётчики карточек, режим Voice и наличие томов. Код выхода
`0` только если все обязательные проверки прошли. `--quiet` печатает только
предупреждения и ошибки.

## RAG-панель (доказательство корпуса)

```bash
cd ~/skynet-signal/rag
python3 serve.py --port 8090   # http://127.0.0.1:8090/
```

Панель показывает живой локальный корпус AI: 14 документов, TF-IDF-матрицу,
SHA-256 файла и его сверку с контейнером, top-4 выдачи для трёх контрольных
запросов, выбранный гид и след в карточках CRM. Она проксирует read-only
`GET /v1/knowledge` и `POST /v1/search`; `AI_TOKEN` читается на сервере панели
и не отдаётся в браузер. Слушает только `127.0.0.1`.

Это локальный лексический RAG (JSON-корпус + TF-IDF в памяти), **не** внешняя
векторная БД и не облачный retrieval. Подробности — в `DEMO.md` §5 и
`QA_REPORT.md` §14.5.5.

## Остановка

```bash
~/skynet-signal/stop.sh
```

Останавливает только этот стек: CRM-процесс из PID-файла (после проверки
`cwd`/командной строки), затем Voice/PBX и Core/AI через `docker compose stop`.
Тома, SQLite и модели сохраняются. `down -v`, prune и удаление данных не
используются. Контейнер `skynet-sip-client` не затрагивается.

## Живой звонок (вручную)

SIP-клиент уже собран как `skynet-sip-client:local`. Если он не запущен:

```bash
docker run --rm -it --name skynet-sip-client --network host \
  --user "$(id -u):$(id -g)" -e HOME=/tmp \
  -e PULSE_SERVER=unix:/pulse/native \
  -v "$XDG_RUNTIME_DIR/pulse:/pulse:ro" \
  -v "$HOME/.config/skynet-sip:/config" \
  skynet-sip-client:local -f /config
```

В консоли Baresip (не shell):

```
/dial sip:700@127.0.0.1:15060
/hangup
/accept      # для входящего тестового звонка
```

Микрофон на этом ноутбуке сейчас на 70% (`-9.29 dB`): при 30% Whisper терял
окончания слов. Откат, если пики в логах Voice близки к 32767:

```bash
pactl set-source-volume @DEFAULT_SOURCE@ 70%
pactl set-source-mute @DEFAULT_SOURCE@ 0
pactl get-source-volume @DEFAULT_SOURCE@   # ожидается ~70%
# откат: pactl set-source-volume @DEFAULT_SOURCE@ 30%
```

70% — калибровка конкретного ноутбука, не универсальный дефолт. Наушники
предпочтительнее динамиков. Это учебная SIP-линия и учебный PBX; `handoff.connected`
означает соединение с учебной линией, а не с оператором SkyNet.

## Настройки P1 (скорость и STT)

Переменные читаются при старте контейнеров; значения по умолчанию сохраняют
прежнее поведение, кроме `JEV_ACCEPT` в интеграционном профиле.

| Переменная | По умолчанию | Смысл |
|---|---|---|
| `JEV_ACCEPT` | `0.60` в `compose.integration.yaml`; без неё — `JEV_HIGH` (0.90) | уверенный JEV принимается без второго облачного LLM; `0.90` возвращает старый режим |
| `SKYNET_END_OF_TURN_MS` | `1200` (60 кадров) | пауза, завершающая обычную реплику |
| `SKYNET_OPEN_QUESTION_END_MS` | `1660` (83 кадра) | пауза внутри открытого вопроса (адрес и т.п.) |

Пример запуска без fast mode:

```bash
JEV_ACCEPT=0.90 ~/skynet-signal/start.sh
```

После изменения переменных Core/Voice нужно пересоздать
(`docker compose up -d --no-deps`), а не только перезапустить `start.sh`.

Пошаговая репетиция официальных кейсов — в [`DEMO.md`](DEMO.md).

## Пересборка после изменения кода

Скрипты запуска используют `--no-build`, чтобы не тратить время на тяжёлую
сборку при каждом старте. После изменения исходников пересоберите только
затронутый модуль (не запуская это во время активного звонка):

```bash
# AI
cd ~/skynet-ai-v01
docker compose -f compose.integration.yaml build ai
docker compose -f compose.integration.yaml up -d --no-deps ai

# Core (если менялся Core)
cd ~/skynet-ai-v01
docker compose -f compose.integration.yaml build core
docker compose -f compose.integration.yaml up -d --no-deps core

# Voice
cd ~/skynet-voice
docker compose \
  --env-file ~/skynet-ai-v01/.env \
  --env-file ~/skynet-voice/runtime/voice-linux/voice.env \
  -f compose.voice-linux.yaml build voice
```

После пересборки снова выполните `~/skynet-signal/status.sh`.

## Тесты (фактические команды этого прогона)

```bash
# AI: из пересобранного образа, без запуска второго сервера
docker run --rm --entrypoint python skynet-ai-v01-ai \
  -m unittest discover -s tests -v

# Core: локальный venv (канонический путь модуля)
cd ~/skynet-core-v02
.venv/bin/python -m unittest discover -s tests -v

# Voice: barge-in-тест требует full-duplex
docker exec -e SKYNET_VOICE_HALF_DUPLEX=0 \
  skynet-voice-linux-voice-1 python -m unittest test_skynet_voice -v

# Официальные кейсы A/B: только изолированный Core, не демо-БД
cd ~/skynet-signal/qa
python official-cases.py --url http://127.0.0.1:8100 \
  --output official-cases.json
```

Запуск `official-cases.py` требует отдельного Core на 8100 с одноразовой БД;
инструкция — в шапке скрипта и в [`QA_REPORT.md`](QA_REPORT.md). Скрипт
отказывается работать, если `/health` не выглядит как изолированный Core.

Браузерные проверки CRM выполнялись Playwright-скриптами из
`/tmp/opencode/skynet-qa/`; их результаты сведены в `QA_REPORT.md`.

## Данные и резервные копии

- Живая БД Core: named volume `skynet-ai-v01_integration-core-data`,
  файл `/data/core.sqlite3`.
- Модели Voice: `skynet-voice-linux_voice-models` (~605 MB).
- Резервная копия перед изменениями:
  `/home/kate/.local/state/skynet-backups/core-20261128-155003.sqlite3`
  (каталог 700, `PRAGMA integrity_check = ok`).
- CRM не хранит бизнес-данные в `localStorage`; источник — Core API.
  `localStorage` используется только для UI-настроек.
- Не коммитить `.env`, `voice.env`, SQLite, модели, аудио и реальные диалоги.

## Ограничения

Кратко: Voice в half-duplex — стабильный демо-профиль; full-duplex на колонках
обрывает агента эхом (живой звонок 18:44), для перебивания нужна гарнитура;
STT `large-v3-turbo` точнее прежнего `small`, но всё ещё может терять «не» на
длинных фразах,
`JEV_ACCEPT=0.60` — сознательный компромисс скорости и точности,
официальные A/B проверены текстовым HTTP, а не живым SIP,
auth/RBAC отсутствует, Core сериализует вызовы AI. Полный список и способы
обхода — в [`LIMITATIONS.md`](LIMITATIONS.md).

## Откат

- Остановить стек: `~/skynet-signal/stop.sh`.
- Вернуть исходный код CRM: после коммита — `git -C ~/skynet-crm-integration revert <commit>`;
  до коммита — `git -C ~/skynet-crm-integration restore <file>` для конкретного файла.
- Вернуть AI: `git -C ~/skynet-ai-v01 restore provider.py tests/test_ai.py`,
  затем пересобрать образ AI.
- Вернуть fast mode Core: `git -C ~/skynet-core-v02 restore core/config.py
  core/engine.py` или просто не задавать `JEV_ACCEPT` (тогда порог 0.90);
  пересобрать Core.
- Вернуть Voice P1: `git -C ~/skynet-voice restore skynet_voice.py
  skynet_voice_audio.py skynet_voice_dialogue.py skynet_voice_transport.py
  compose.voice-linux.yaml`; пересобрать Voice. Значения пауз по умолчанию
  совпадают со старыми, поэтому сброс только этих env ничего не ломает.
- Восстановление SQLite из резервной копии — только после остановки Core и с
  отдельной проверкой копии; не выполнять «на всякий случай» на живой БД.

Публикация ветки CRM и любой merge в `main` требуют отдельного согласования.
