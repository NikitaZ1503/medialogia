# Media Analysis Service

Сервис анализа медиа по URL (см. `TZ_media_analysis_service.docx`).

## Что это за проект (для первого запуска)

Этот проект автоматически обрабатывает видео:

1. скачивает ролик по ссылке (YouTube / TikTok / Instagram) **или** берёт уже готовый файл с диска;
2. извлекает аудио;
3. делает транскрибацию речи в текст (Whisper);
4. анализирует текст (локальная LLM через Ollama);
5. сохраняет результат в удобную папку с файлами отчёта.

Проект рассчитан на запуск у разных людей и на разном железе:

- `WHISPER_RUNTIME=gpu` — NVIDIA GPU;
- `WHISPER_RUNTIME=apple` — Mac (стабильный CPU-режим);
- `WHISPER_RUNTIME=cpu` — запуск без GPU.

---

## Как это работает (простая схема)

```text
Источник (URL или локальный файл)
    ↓
FastAPI (backend)
    ↓
Redis + Celery (очередь фоновых задач)
    ↓
Worker:
  - downloader (yt-dlp)
  - video processor (ffmpeg)
  - transcription (faster-whisper)
  - nlp analyzer (Ollama / OpenAI-compatible API)
    ↓
PostgreSQL (метаданные и результаты) + storage/ (файлы)
```

### Две стадии конвейера

- **IngestPipeline**: загрузка/регистрация источника в БД (`Task`, `SourceItem`, `MediaFile`);
- **TranscriptionPipeline**: извлечение аудио, транскрибация, анализ, запись файлов отчёта.

Такое разделение позволяет одинаково обрабатывать:

- ролики из парсеров;
- ролики, которые добавили вручную.

---

## Подключённые модули и сервисы

### Сервисы Docker

- `backend` — FastAPI API (`/docs`);
- `worker` — Celery worker, выполняет обработку;
- `redis` — очередь задач;
- `postgres` — база данных;
- `ollama` — локальная LLM для анализа текста.

### Python-модули (внутри `backend/app/modules/`)

- `downloader/` — скачивание медиа:
  - `ytdlp_base.py` — общая логика;
  - `youtube.py`, `tiktok.py`, `instagram.py` — платформенные загрузчики.
- `video/processor.py` — извлечение аудио через ffmpeg.
- `transcription/whisper.py` — транскрибация через faster-whisper.
- `nlp/analyzer.py` — анализ текста и генерация JSON-отчёта.
- `metadata/extractor.py` — нормализация метаданных ролика.

### Основные зависимости

- FastAPI, SQLAlchemy, Celery;
- yt-dlp, ffmpeg;
- faster-whisper (speech-to-text);
- Ollama + модель `qwen2.5:7b` (NLP-анализ).

## YouTube: официальный API vs скачивание

**YouTube Data API v3** (официальный, с ключом Google Cloud) умеет:

- метаданные: название, описание, канал, дата публикации;
- списки, комментарии, загрузку **своих** видео на канал.

Он **не отдаёт файлы** чужих роликов для скачивания — такого метода в API нет, это ограничение политики YouTube.

Для MVP по ТЗ используется **yt-dlp**: получает потоки/файлы так же, как браузерный плеер (неофициальный путь). Опционально можно подключить **YouTube Data API** только для обогащения метаданных (`YOUTUBE_API_KEY` в `.env`).

## Быстрый старт

```bash
cp .env.example .env
docker compose up --build
```

API: http://localhost:8000/docs

Первый запуск модели для анализа:

```bash
docker compose exec ollama ollama pull qwen2.5:7b
```

---

## Как запускать (пошагово)

### 1) Подготовка

1. Установи Docker Desktop.
2. В корне проекта создай `.env`:
   - скопируй из `.env.example`;
   - выбери профиль железа:
     - `WHISPER_RUNTIME=gpu` (NVIDIA),
     - `WHISPER_RUNTIME=apple`,
     - `WHISPER_RUNTIME=cpu`.
3. Подними сервисы:

```bash
docker compose up --build -d
```

### 2) Проверка, что всё живое

```bash
docker compose ps
```

Ожидаемо: `backend`, `worker`, `redis`, `postgres`, `ollama` в состоянии `Up`.

### 3) Запуск обработки

Есть 3 варианта:

#### Вариант A: через API по URL

```bash
curl -X POST http://localhost:8000/tasks -H "Content-Type: application/json" -d "{\"url\":\"https://www.youtube.com/watch?v=...\"}"
```

#### Вариант B: через парсер-скрипт (быстро для ручных прогонов)

1. Поменяй `VIDEO_URL` в одном из файлов:
   - `backend/parsers/youtube_parser.py`
   - `backend/parsers/tiktok_parser.py`
   - `backend/parsers/instagram_parser.py`
2. Запусти:

```bash
docker compose exec backend python parsers/youtube_parser.py
docker compose exec backend python parsers/tiktok_parser.py
docker compose exec backend python parsers/instagram_parser.py
```

#### Вариант C: файл уже лежит на диске

Отправь его через endpoint `POST /tasks/from-file` (в Swagger: `http://localhost:8000/docs`).

## GPU (NVIDIA, в т.ч. RTX 50xx / Blackwell)

Транскрибация worker'а идёт на GPU. Образ worker'а (`backend/Dockerfile.worker`)
ставит cuBLAS + cuDNN 9 через pip, а драйвер берётся с хоста. RTX 50xx требует
драйвер с поддержкой CUDA 12.8.

Предусловия на Windows:

1. Свежий драйвер NVIDIA (570+ для RTX 50xx).
2. Docker Desktop на бэкенде **WSL2** (не Hyper-V).
3. NVIDIA Container Toolkit работает через WSL2 «из коробки» в актуальном Docker Desktop.

Проверка, что контейнер видит GPU:

```bash
docker compose run --rm worker nvidia-smi
```

Настройки модели — в `.env`:

| Переменная | Значение | Примечание |
|------------|----------|------------|
| `WHISPER_RUNTIME` | `gpu` | `gpu` / `apple` / `cpu` |
| `WHISPER_MODEL` | `large-v3` | 16 GB VRAM хватает с запасом |
| `WHISPER_COMPUTE_TYPE` | `auto` | авто: `float16` для `gpu`, `int8` для `apple/cpu` |

Если GPU недоступен — поставь `WHISPER_RUNTIME=cpu` и `WHISPER_MODEL=base`, тогда
worker можно собрать обычным `Dockerfile` (убери `dockerfile: Dockerfile.worker`
и блок `deploy` в `docker-compose.yml`).

## Две стадии: загрузка и транскрибация

Конвейер разделён, чтобы источник видео был неважен:

```
Вариант A (парсер):   URL → download_task → [SourceItem + MediaFile в БД] → transcribe_task
Вариант B (вручную):  файл + строка в БД ───────────────────────────────→ transcribe_task
```

`transcribe_task` работает только с записью в БД (`source_item` + `media_file`)
и не знает, кто её создал — парсер по ссылке или ручное добавление.

## Endpoints

| Метод | Путь | Описание |
|-------|------|----------|
| POST | `/tasks` | Вариант A: задача по URL (скачивание + транскрибация) |
| POST | `/tasks/from-file` | Вариант B: видео уже на диске → регистрация в БД + транскрибация |
| POST | `/source-items/{id}/transcribe` | Запуск транскрибации для записи, созданной парсером |
| GET | `/tasks/{task_id}` | Статус |
| GET | `/tasks/{task_id}/result` | JSON-отчёт |
| GET | `/tasks/{task_id}/files` | Список файлов задачи |

Полезная проверка статуса задачи:

```bash
curl http://localhost:8000/tasks/<task_id>
```

## NLP-анализ (локальная LLM через Ollama)

После транскрибации текст анализируется LLM: `summary`, `topics`, `sentiment`,
`entities` (persons/organizations/locations), `key_points`, `risks`.

Модель крутится локально в сервисе `ollama` (на GPU). Настройки в `.env`:

```
LLM_API_BASE=http://ollama:11434/v1
LLM_API_KEY=ollama
LLM_MODEL=qwen2.5:7b
```

Первый запуск — скачать модель:

```bash
docker compose exec ollama ollama pull qwen2.5:7b
```

Если `LLM_API_KEY`/`LLM_API_BASE` пустые — анализатор работает в режиме заглушки.

## Файлы результата по задаче

Для каждой задачи создаётся папка `storage/reports/<название ролика>_<дата анализа>/`
(например `Ледокол тест_2026-05-30_06-13-05/`) с файлами:

| Файл | Что |
|------|-----|
| `video.mp4` | сохранённое исходное видео |
| `metadata.json` | метаданные источника: название, автор, дата, ссылка, **описание** |
| `audio.wav` | извлечённое аудио (вход для Whisper) |
| `transcript.txt` | читаемая транскрибация (+ сегменты с тайм-кодами) |
| `analysis.json` | результат NLP-анализа |

Дополнительно исходник лежит в `storage/downloads/<платформа>/`.

---

## Что получаем в результате

После прогона у тебя есть:

- статус и история обработки в API/БД;
- сырой исходный файл видео;
- извлечённое аудио;
- готовая транскрибация текста;
- структурированный JSON-анализ с ключевыми сущностями/темами/рисками.

То есть проект закрывает цикл "ссылка на ролик -> готовый аналитический отчёт на диске и в БД".

## Парсеры (TikTok / YouTube / Instagram)

Парсер скачивает ролик по ссылке, кладёт его в БД (`Task` + `SourceItem` + `MediaFile`)
и ставит в очередь на транскрибацию. Меняешь только ссылку в скрипте и запускаешь.

TikTok / YouTube / Instagram:

1. Открой нужный скрипт в `backend/parsers/` и поменяй `VIDEO_URL`.
2. Запусти:

```bash
docker compose exec backend python parsers/tiktok_parser.py
docker compose exec backend python parsers/youtube_parser.py
docker compose exec backend python parsers/instagram_parser.py
```

Скачанный файл кладётся в `storage/downloads/<платформа>/`, результат —
в `storage/reports/<название>_<дата>/` (metadata + audio + transcript + analysis).

Общая логика скачивания — в `app/modules/downloader/ytdlp_base.py`; платформы
(`youtube.py`, `tiktok.py`, `instagram.py`) наследуются от неё.

### Instagram и cookies

Многие посты/reels Instagram не качаются анонимно. Тогда нужен файл cookies
авторизованного аккаунта в формате Netscape:

1. Экспортируй cookies из браузера (например, расширением «Get cookies.txt»).
2. Положи их в `storage/cookies/instagram.txt`.
3. Убедись, что в `.env` задано `INSTAGRAM_COOKIES_FILE=/storage/cookies/instagram.txt`.

Если файла нет — парсер пробует скачать анонимно (срабатывает не всегда).

## Структура

```
backend/app/
  api/          # FastAPI routes
  db/           # SQLAlchemy models
  worker/       # Celery
  modules/      # downloader, video, transcription, nlp
  services/     # pipeline оркестрация
storage/        # локальные файлы (MVP)
```
