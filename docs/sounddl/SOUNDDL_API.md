# SoundDL — специфікація REST API та WebSocket

- Версія: 1.0 (Етап 2), 2026-12-23. Статус: проєкт, на затвердження.
- Пов’язані документи: [Архітектура](SOUNDDL_ARCHITECTURE.md) · [База даних](SOUNDDL_DATABASE.md) · [Структура файлів](SOUNDDL_FILE_STRUCTURE.md) · [План реалізації](SOUNDDL_IMPLEMENTATION_PLAN.md)

Це нормативна специфікація контракту. Назви полів, статуси й коди помилок
нижче є частиною контракту; внутрішні деталі (lease, секрети, SQL) у
відповідях не з’являються.

## 1. Загальні положення

- **Базовий шлях REST:** `/api/v1/sounddl`. **WebSocket:** `/ws/v1/sounddl`.
  Обидва монтуються в наявний застосунок Soundage через Host Integration
  Contract; **окремого HTTP-сервера або порту немає**.
- **Автентифікація/авторизація:** виключно через `HostAuth` Soundage (cookie/
  bearer/інше — як у хоста). Кожен endpoint, включно з WS, вимагає
  автентифікованого `Principal {owner_id, roles}`. Клієнт не передає
  `owner_id`. Власник ресурсу або хост-адміністратор має доступ; для чужих
  ресурсів відповідь **404**, щоб не підтверджувати їх існування (401 — якщо
  не автентифіковано; 403 — якщо хост явно заборонив дію). Усі фонові
  операції перевіряють ownership повторно.
- **Формат:** `Content-Type: application/json; charset=utf-8` (окрім 204).
  Час — ISO 8601 UTC із `Z`; тривалості — цілі мілісекунди (`duration_ms`);
  розміри — цілі байти; оцінки — число 0…1 (4 знаки після коми); UUID — рядки.
- **Версія:** шлях містить `v1`; зворотно несумісні зміни → `v2`.
- **Валідація:** Pydantic; для команд невідомі поля заборонені
  (`extra=forbid`) → 422. Ліміти розмірів рядків/тіла — на рівні хост-сервера
  і схем.
- **Пагінація:** keyset/cursor. Параметри `limit` (ціле 1…100, default 20) і
  `cursor` (непрозорий рядок із попередньої відповіді). Відповідь:
  `{"items": [...], "next_cursor": "..." | null}`. `next_cursor=null` означає
  кінець. Невалідний cursor → 400 `invalid_cursor`. Порядок за замовчуванням —
  новіші спочатку, якщо не вказано інше. Мутації не потребують пагінації.
- **Помилки:** єдиний конверт:

```json
{
  "error": {
    "code": "download_not_found",
    "message": "Завдання не знайдено",
    "details": {},
    "request_id": "req-…"
  }
}
```

  `code` — стабільний машинний ідентификатор (нижній регістр, `_`);
  `message` — локалізований людиночитаний текст; `details` — безпечні
  структуровані дані (наприклад `allowed_actions`, `field_errors`), ніколи не
  stack trace/секрети; `request_id` — кореляційний ID з логу хоста.
- **Загальні коди:** 400 `invalid_request` / `invalid_cursor`; 401
  `not_authenticated`; 403 `forbidden`; 404 `*_not_found`; 405 Method Not
  Allowed (засіб маршрутизації хоста); 409 `invalid_state` або конкретний
  конфлікт; 422 `validation_error` (`details.errors` — перелік полів/правил);
  429 `rate_limited` (лише якщо хост обмежує API; не плутати з лімітом
  провайдера); 500 `internal_error` (без деталей); 503 `module_disabled` /
  `search_disabled` / `provider_not_configured` / `service_unavailable`.
- **Ідемпотентність:** створення пошуку кешується за змістом; `pause/resume/
  cancel` у вже цільовому стані повертають 200 без нової події; `DELETE`
  термінальної задачі — 204 і повторно теж 204 (GET після цього — 404).
  `POST /downloads` не приймає Idempotency-Key у v1 (його можна додати як
  сумісне розширення); клієнт не повинен повторювати створення «наосліп» після
  мережевого тайм-ауту — спершу перевірити `GET /downloads`.
- **Приватність:** у відповідях немає токенів, паролів, `secret_ref`,
  `lease_*`, temp-шляхів, сирих тіл зовнішніх API. `library_track_id` —
  непрозорий ідентификатор Library, який хост уже показує клієнту.
- **Стан:** усі статуси нижче — ті самі рядки, що в БД. Після 202 клієнт
  повинен опитувати ресурс або слухати WS; 202 не означає завершення.

### 1.1. Зведення маршрутів

Обов’язкові за ТЗ позначено `*`; інші — необхідні для повного сценарію.

| Метод і шлях (після `/api/v1/sounddl`) | Призначення | Успіх |
|---|---|---|
| `GET /search` * | Створити/отримати агрегований пошук | 200 (кеш) / 202 |
| `GET /search/{search_id}` * | Стан і підсумок пошуку | 200 |
| `GET /search/{search_id}/targets` | Сторінка цілей пошуку | 200 |
| `GET /search/{search_id}/targets/{target_id}/matches` | Ранжовані кандидати цілі | 200 |
| `GET /providers` * | Реєстр провайдерів | 200 |
| `GET /providers/{provider_id}` * | Опис провайдера | 200 |
| `GET /providers/{provider_id}/status` * | Стан здоров’я | 200 |
| `POST /downloads` * | Створити одну задачу або пакет | 201 (задача) / 202 (пакет) |
| `GET /downloads` * | Список задач | 200 |
| `GET /downloads/history` * | Історія завершень | 200 |
| `GET /downloads/{download_id}` * | Деталі задачі | 200 |
| `POST /downloads/{download_id}/pause` * | Пауза | 200 / 202 |
| `POST /downloads/{download_id}/resume` * | Продовжити | 200 |
| `POST /downloads/{download_id}/cancel` * | Скасувати | 200 / 202 |
| `POST /downloads/{download_id}/retry` | Повторити failed | 202 |
| `DELETE /downloads/{download_id}` * | М’яко видалити термінальну задачу | 204 |
| `GET /batches` | Список пакетів | 200 |
| `GET /batches/{batch_id}` | Деталі/прогрес пакета | 200 |
| `GET /batches/{batch_id}/items` | Елементи пакета | 200 |
| `POST /batches/{batch_id}/items/{item_id}/select` | Підтвердити матч для item | 201 |
| `POST /batches/{batch_id}/retry-failed` | Повторити невдалі item-и | 202 |
| `POST /batches/{batch_id}/cancel` | Скасувати пакет | 200 / 202 |
| `GET /queue` | Знімок черги й ліміту | 200 |

Порядок оголошення статичних сегментів (`/downloads/history`) — **до**
`/downloads/{download_id}`; інакше «history» буде сприйнято як UUID.
`download_id`, `search_id`, `batch_id`, `target_id`, `item_id`, `match_id` —
UUID у канонічній формі; невалідний формат → 422 `validation_error`.

## 2. Подання ресурсів (response views)

### 2.1. `TrackRef` (ціль/кандидат)

```json
{
  "title": "Example Song",
  "artists": [{"id": "spotify-artist-id-or-null", "name": "Example Artist"}],
  "album": {"id": "spotify-album-id-or-null", "name": "Example Album"},
  "duration_ms": 214000,
  "isrc": "USABC1234567",
  "disc_number": 1,
  "track_number": 3,
  "release_date": "2021-05-07",
  "explicit": false,
  "artwork_url": "https://i.scdn.co/image/…",
  "source": "spotify"
}
```

Поля, крім `title`, `artists`, можуть бути `null`, якщо провайдер їх не надав.
`artwork_url` — офіційне посилання (без токенів); клієнт не повинен вважати
його довіреним для завантаження без HTTPS. `TrackRef` не містить внутрішніх
snapshots повністю.

### 2.2. `MatchView`

```json
{
  "id": "0a5c…",
  "target_id": "d5e1…",
  "result_id": "f0b2…",
  "provider": {"id": "soundcloud", "display_name": "SoundCloud", "capabilities": ["search"]},
  "candidate": {
    "external_id": "123456789",
    "title": "Example Song",
    "artists": [{"id": null, "name": "Example Artist"}],
    "album_name": null,
    "duration_ms": 214500,
    "isrc": null,
    "version_tags": ["original"],
    "availability": "unknown",
    "canonical_url": "https://soundcloud.com/…",
    "format_hint": null
  },
  "rank": 1,
  "total_score": 0.8732,
  "base_score": 0.8732,
  "coverage": 0.6000,
  "version_relation": "same",
  "subscores": {
    "isrc": {"raw": null, "applicable": false, "weight": 40, "points": 0},
    "title": {"raw": 1.0, "applicable": true, "weight": 20, "points": 20},
    "artist": {"raw": 0.95, "applicable": true, "weight": 20, "points": 19},
    "duration": {"raw": 0.96, "applicable": true, "weight": 15, "points": 14.4},
    "album": {"raw": null, "applicable": false, "weight": 5, "points": 0}
  },
  "flags": [],
  "verdict": "needs_confirmation",
  "algorithm_version": "matching-v1",
  "downloadable": false
}
```

- `downloadable=true` лише якщо провайдер має capability `download` і
  `availability` не `unavailable`. Наявність SearchResult не означає можливість
  завантаження. `subscores` — числа з конфігу на момент оцінки; `weights`
  зберігаються й у `TrackMatch.weights_snapshot` (не повертаються повністю у
  списку, доступні в деталі за потреби).
- `verdict`: `auto_eligible` | `needs_confirmation` | `weak` | `rejected`.
- `rank`: у межах target, 1 = найкращий. `flags`: масив кодів із §8.5
  архітектури. `downloadable=false` для Spotify, YouTube, SoundCloud (у v1).

### 2.3. `SearchView` (відповідь GET /search і GET /search/{id})

```json
{
  "id": "6f1d…",
  "status": "completed",
  "input": {"kind": "spotify_track", "raw": "https://open.spotify.com/track/…"},
  "options": {"limit": 20, "providers": null, "refresh": false},
  "created_at": "2026-12-23T10:00:00Z",
  "started_at": "2026-12-23T10:00:00.120Z",
  "completed_at": "2026-12-23T10:00:02.870Z",
  "expires_at": "2026-12-23T10:05:02.870Z",
  "counts": {"targets": 1, "results": 4, "matches": 4},
  "resolved": {
    "kind": "track",
    "title": "Example Song",
    "artists": [{"id": "…", "name": "Example Artist"}],
    "album": {"id": "…", "name": "Example Album"},
    "artwork_url": "https://i.scdn.co/image/…",
    "track_count": null,
    "snapshot_id": null,
    "catalog": null
  },
  "warnings": [
    {"provider_id": "youtube", "code": "provider_timeout", "message": "Провайдер не відповів вчасно"}
  ],
  "error": null
}
```

- `status`: `queued` | `running` | `partial` | `completed` | `failed` | `expired`.
- `warnings`: помилки окремих провайдерів/пропущені елементи колекції; не
  розкривають чужі тіла відповідей. `error` — лише для `failed` (або
  попередження фатальної причини): `{code,message}`.
- `resolved.kind`: `track`, `album`, `playlist`, `artist`, `text` (для
  текстового пошуку; `catalog` містить `tracks`, `albums`, `playlists`,
  `artists` зі скороченими підсумками). Для колекцій: `title`, власник (якщо
  є), `artwork_url`, `track_count`, `snapshot_id`; для альбому —
  artist/release_date. Для artist — `genres`/images/album-підсумки.
- Для `failed`/`expired` інші поля можуть бути `null`; `expires_at` — NULL,
  поки пошук `pinned` батчем (див. БД-документ).
- **`GET /search`** повертає `SearchView`:
  - 202 Accepted, якщо створено новий пошук (або взято в роботу): заголовок
    `Location: /api/v1/sounddl/search/{id}`, тіло — поточний `SearchView`
    (`status` `queued`/`running`).
  - 200 OK із `SearchView` (`completed`), якщо знайдено свіжий кеш; клієнт
    все одно читає `id`.
  - Параметри запиту:

| Параметр | Тип | Обов’язковість | Правила |
|---|---|---|---|
| `q` | string | `q` XOR `input` | Текст 1…256 символів (обрізання пробілів); не порожній |
| `input` | string | `q` XOR `input` | Spotify URL/URI/ID (1…512 символів). URL — лише офіційні формати з §6.2 архітектури |
| `type` | enum | ні (default `auto`) | Одне з: `auto`, `track`, `album`, `playlist`, `artist`; для сирого ID обов’язковий; `auto` визначає з URL/URI; конфлікт типу → 400 `invalid_spotify_ref` |
| `limit` | int | ні | 1…50, default `search.default_limit`; контекстно обмежує кіл. кандидатів на target |
| `providers` | CSV string | ні | Лише search-провайдери з capability `search` і enabled; невідомий/вимкнений → 400 `invalid_provider` |
| `refresh` | bool | ні, false | Обійти кеш і створити новий пошук |

  - `q` і `input` одночасно або жодного → 422/400 `invalid_request`.
  - 503 `search_disabled` — якщо `search.enabled=false`; 503
    `provider_not_configured` — якщо Spotify не має валідних credentials
    (пошук без Spotify-резолву неможливий); 429 `rate_limited` — лише якщо
    хост обмежує частоту створення.
  - **Побічний ефект GET:** створення запису кешу/черги. Це свідоме рішення
    для сумісності з ТЗ; операція кешується й не змінює даних поза TTL. Клієнти
    не повинні використовувати її як «чисту» ідемпотентну перевірку стану.
- **`GET /search/{id}`**: 200 `SearchView` для власника (незалежно від
  статусу); 404 `search_not_found` — немає/чужий; 410 `search_expired` — запис
  існував, але TTL минув і його ще не прибрано (або вже прибрано → 404;
  клієнт обробляє обидва як «створити новий пошук»). 202 не повертається: це
  читання.
- **`GET /search/{id}/targets`**: `limit/cursor`; лише після того, як metadata
  колекції розрезолвлена (`resolved != null`), інакше 409 `search_not_ready`.
  Повертає `{items: TargetView, next_cursor}` у порядку `position`.
  `TargetView`: `id, position, spotify_track_id, title, artists, album,
  duration_ms, isrc, disc_number, track_number, release_date, explicit,
  match_status, match_count, auto_count, best_match {match_id, provider_id,
  total_score, verdict} | null`. `auto_count` — кількість `auto_eligible`.
- **`GET /search/{id}/targets/{target_id}/matches`**: 200 `{items:
  MatchView[], next_cursor}` у порядку `rank ASC`. Query: `limit` 1…50,
  `cursor`, `verdict` (CSV `auto_eligible,needs_confirmation,weak`), за
  замовчуванням показуються всі, крім `rejected`; `include_rejected=true`
  додає їх. `downloadable` рахується на основі capability; жодних прихованих
  переходів стану. 404 якщо search/target не існує/не власний; 409
  `search_not_ready`, якщо матчі ще не обчислені для target (match_status
  pending/matching).

### 2.4. `DownloadTaskView`

```json
{
  "id": "b3c4…",
  "status": "downloading",
  "source_kind": "match",
  "provider": {"id": "direct", "display_name": "Direct URL"},
  "batch": {"id": null, "item_id": null, "position": null},
  "priority": 50,
  "target": { "title": "Example Song", "artists": [{"id": "…", "name": "Example Artist"}],
              "album": {"id": "…", "name": "Example Album"}, "duration_ms": 214000,
              "isrc": "USABC1234567", "disc_number": 1, "track_number": 3,
              "release_date": "2021-05-07", "explicit": false,
              "artwork_url": "https://i.scdn.co/image/…", "source": "spotify" },
  "selection": {
    "external_id": "a1b2", "title": "Example Song",
    "artists": [{"id": null, "name": "Example Artist"}], "album_name": "Example Album",
    "duration_ms": 214500, "isrc": null, "version_tags": ["original"],
    "availability": "available", "canonical_url": "https://example.com/track",
    "format_hint": "flac"
  },
  "progress": {"downloaded_bytes": 104857600, "total_bytes": 209715200,
               "percent": 50.0, "bytes_per_second": 1048576, "eta_seconds": 100,
               "updated_at": "2026-12-23T10:00:20Z"},
  "attempt": {"count": 1, "max_attempts": 3, "next_attempt_at": null},
  "flags": {"pause_requested": false, "cancel_requested": false},
  "error": null,
  "warnings": [],
  "audio": null,
  "integrity": {"source_sha256": null, "final_sha256": null},
  "library": {"import_outcome": null, "track_id": null, "imported_at": null},
  "created_at": "2026-12-23T10:00:00Z",
  "started_at": "2026-12-23T10:00:01Z",
  "updated_at": "2026-12-23T10:00:20Z",
  "finished_at": null
}
```

- `status`: дев’ять станів із §9.2 архітектури.
- `progress.percent` — `round(downloaded/total*100, 1)` або `null` якщо
  `total_bytes` невідомий; `bytes_per_second`/`eta_seconds` можуть бути `null`
  (не вигадуємо точність). `progress.updated_at` — крайній checkpoint.
- `attempt.count` — кількість початих спроб; `next_attempt_at` — час
  наступного retry (лише якщо status `queued` і запланований retry).
- `flags.*` — чи вже прийнято запит; фактичний статус — джерело істини.
- `error` — остання безпечна помилка (навіть якщо задача вже знову `queued`
  після retryable-спроби): `{code, message, retryable}`; термінальний
  `failed` має `retryable=false` (або `true` лише як підказка для ручного
  retry). Внутрішні деталі не повертаються.
- `audio` (після `validating`): `{format, codec, duration_ms, bitrate, sample_rate,
  channels, bits_per_sample, size_bytes}`; `null` до інспекції.
- `library.track_id` — непрозорий ID хоста; `import_outcome`: `imported`,
  `skipped_duplicate`, `not_requested` або `null`.
- Видалена задача (`deleted_at != null`) недоступна через GET (404); у
  списках не показується без `include_deleted=true` (див. нижче).
- `GET /downloads/{id}` → 200; 404 для неіснуючої/чужої/видаленої.
- `GET /downloads` → `{items: DownloadTaskView[], next_cursor}` без важких
  `subscores` (вони лише в MatchView); фільтри: `status` (CSV, повторювані
  значення), `batch_id`, `provider_id`, `include_deleted` (bool, default
  false). Сортування — `created_at DESC, id DESC`; для черги є `/queue`.
- `GET /queue` → 200:

```json
{
  "max_concurrent": 10,
  "active_count": 2,
  "queued_count": 5,
  "paused_count": 1,
  "active": [{"id": "…", "status": "downloading", "progress": {"percent": 42.1}}],
  "queued": [{"id": "…", "priority": 60, "position": 1,
               "next_attempt_at": null, "created_at": "…", "target_title": "…"}],
  "generated_at": "2026-12-23T10:01:00Z"
}
```

  `queued` — перші ≤100 у фактичному порядку запуску (priority DESC,
  next_attempt_at/created_at ASC); активні — до 100. Уся правда — в БД.

### 2.5. `BatchView` і `BatchItemView`

```json
{
  "id": "e5f6…",
  "kind": "playlist",
  "status": "active",
  "provider": {"id": "spotify", "display_name": "Spotify"},
  "spotify_id": "37i9dQZF1DXcBWIGoYBM5M",
  "title": "Example Playlist",
  "metadata": {"owner_name": "Soundage", "artwork_url": "https://i.scdn.co/image/…",
               "snapshot_id": "…", "track_count": 42},
  "auto_select": true,
  "counts": {"total_items": 42, "selected_items": 30, "completed_items": 12,
             "failed_items": 1, "cancelled_items": 0, "skipped_items": 3,
             "awaiting_selection": 9},
  "progress": {"completed_items": 12, "total_items": 42, "percent": 28.6,
               "completed_bytes": 123456789, "total_bytes": 987654321},
  "cancel_requested": false,
  "error": null,
  "created_at": "2026-12-23T10:00:00Z",
  "started_at": "2026-12-23T10:00:01Z",
  "updated_at": "2026-12-23T10:00:20Z",
  "finished_at": null,
  "items_url": "/api/v1/sounddl/batches/e5f6…/items"
}
```

- `counts.awaiting_selection` — похідне: item-и, що ще не мають активної
  задачі й не є термінальними/пропущеними (`pending`, `matching`,
  `needs_selection`, `no_match`). `progress.percent` — байтовий або
  `completed/total`; якщо total_bytes невідомий, процент може бути null.
- `metadata` — нормалізовані поля колекції; лише безпечні для клієнта.
- `BatchItemView`:

```json
{
  "id": "aa11…", "position": 7, "disc_number": 1, "track_number": 8,
  "selection_status": "needs_selection",
  "target": {"spotify_track_id": "…", "title": "…", "artists": [{"id": "…", "name": "…"}],
             "album": {"id": "…", "name": "…"}, "duration_ms": 210000, "isrc": "…",
             "disc_number": 1, "track_number": 8, "release_date": "…", "explicit": false,
             "source": "spotify"},
  "duplicate_of_item_id": null,
  "selected_match_id": null,
  "download_id": null
}
```

  `download_id` — поточна задача, якщо є; `selected_match_id` може стати null
  після TTL пошуку, але вибір зафіксований у `DownloadTask.selection_json`.
- **`GET /batches`**: `{items: BatchView[], next_cursor}`; фільтри `status`
  (CSV), `kind` (`album|playlist`); сортування `created_at DESC, id DESC`;
  пагінація cursor.
- **`GET /batches/{id}`**: 200 BatchView або 404.
- **`GET /batches/{id}/items`**: `{items: BatchItemView[], next_cursor}` у
  порядку `position ASC, id ASC`; `limit` 1…100 (default 20, як у §1);
  фільтр `selection_status` CSV.
- **`GET /batches/{id}/summary`** не потрібний: BatchView уже містить
  агрегати.

### 2.6. `HistoryView`

```json
{
  "id": "c0de…", "task_id": "b3c4…", "outcome": "completed",
  "import_outcome": "imported", "provider_id": "direct",
  "batch_id": null, "target_title": "Example Song",
  "target_artists": [{"id": null, "name": "Example Artist"}],
  "album_name": "Example Album", "isrc": null, "external_id": "a1b2",
  "library_track_id": "lib-123", "file_sha256": "…", "file_bytes": 12345678,
  "audio": {"format": "flac", "duration_ms": 214000, "bitrate": 941000,
            "sample_rate": 44100, "channels": 2},
  "error": null, "finished_at": "2026-12-23T10:02:00Z"
}
```

- `outcome`: `completed` | `failed` | `cancelled`; `import_outcome`:
  `imported` | `skipped_duplicate` | `not_requested` | null.
- `GET /downloads/history` (оголошується перед `/downloads/{id}`): 200
  `{items: HistoryView[], next_cursor}`. Фільтри: `outcome` (CSV),
  `import_outcome` (CSV), `batch_id` (UUID), `provider_id`, `from`/`to`
  (ISO-8601, за `finished_at`, включно), `limit` 1…100, `cursor`.
  Сортування `finished_at DESC, id DESC`. Історія незмінна; після
  `DELETE /downloads/{id}` записи лишаються. 404 не буває для порожньої
  історії — повертається пустий `items`.

### 2.7. Провайдери

`ProviderView`:

```json
{"id":"spotify","display_name":"Spotify","capabilities":["metadata"],
 "enabled":true,"priority":100,"health_status":"healthy"}
```

`ProviderStatusView`:

```json
{"id":"spotify","health_status":"healthy","health_reason":null,
 "cooldown_until":null,"last_checked_at":"2026-12-23T10:00:00Z",
 "last_success_at":"2026-12-23T10:00:00Z","has_required_credentials":true,
 "accounts_summary":{"connected":0,"attention_required":0}}
```

- `GET /providers` → 200 `{items: ProviderView[]}` (усі зареєстровані,
  включно з вимкненими; порядок `priority DESC, id`). Секції credentials немає.
- `GET /providers/{id}` → 200 розширений опис: `ProviderView` +
  `requires_credentials`, `supports_user_accounts`, `degraded_reason` (без
  значень секретів), `documentation_url` (якщо є). 404 `provider_not_found`.
- `GET /providers/{id}/status` → 200 `ProviderStatusView`. Значення береться з
  `sounddl_providers` (БД), без живого зовнішнього виклику. 404 — невідомий.
- `has_required_credentials` — лише булеве; назви env/секретів не розкриваються.

## 3. Пошук

### 3.1. `GET /api/v1/sounddl/search`

Див. §2.3. Приклад:

```
GET /api/v1/sounddl/search?input=https%3A%2F%2Fopen.spotify.com%2Ftrack%2F4uLU6hMCjMI75M1A2tKUQC&limit=10
```

Відповідь 202:

```json
{
  "id": "6f1d…", "status": "queued",
  "input": {"kind": "spotify_track", "raw": "https://open.spotify.com/track/4uLU6hMCjMI75M1A2tKUQC"},
  "options": {"limit": 10, "providers": null, "refresh": false},
  "created_at": "2026-12-23T10:00:00Z", "started_at": null, "completed_at": null,
  "expires_at": "2026-12-23T10:05:00Z", "counts": {"targets": 0, "results": 0, "matches": 0},
  "resolved": null, "warnings": [], "error": null
}
```

Заголовок `Location: /api/v1/sounddl/search/6f1d…`. Клієнт опитує
`GET /search/6f1d…`, потім `/targets` і `/matches`.

`GET /search?q=...` для тексту: після завершення `resolved.kind="text"`,
`resolved.catalog` має масиви `tracks`, `albums`, `playlists`, `artists` зі
скороченими Spotify-підсумками (id, назва, виконавці/обкладинка/кількість
тощо); для кожного знайденого треку, що став target-ом, є повний
`/targets`-запис і матчі. Каталогові альбоми/плейлисти в catalog не є
target-ами й не тягнуть за собою пошук кандидатів — для них клієнт створює
новий пошук/пакет за Spotify ID.

### 3.2. `GET /api/v1/sounddl/search/{search_id}`

200 `SearchView`; статуси/коди — §2.3. Під час `queued/running` поля
`counts`/`resolved` можуть бути проміжними або порожніми. Після `partial`
показуємо наявні результати й `warnings`.

### 3.3. Targets і matches

`GET /search/{id}/targets?limit=20&cursor=…` →
`{"items": [TargetView], "next_cursor": "…"}`.

`GET /search/{id}/targets/{target_id}/matches?verdict=auto_eligible,needs_confirmation&include_rejected=false&limit=20&cursor=…`
→ `{"items": [MatchView], "next_cursor": null}`.

- `verdict` фільтр — додатковий; `weak` доступні лише явним запитом;
  `rejected` — лише `include_rejected=true`.
- Сортування завжди `rank ASC`. Пагінація за `rank`-курсором стабільна в
  межах незмінного пошуку.
- Для `partial`/`failed` на рівні target можливі відсутні matches; клієнт
  орієнтується на `target.match_status`.

## 4. Завантаження

### 4.1. `POST /api/v1/sounddl/downloads`

Тіло — one-of за полем `source.type`; `priority` (int 0…100, default 50)
спільний. Невідомі поля → 422. **Один із варіантів:**

#### A. `match` — вибраний кандидат

```json
{"source": {"type": "match", "match_id": "0a5c…"}, "priority": 60}
```

- Перевірка: матч існує/належить власнику (через search query), має
  `provider` із capability `download`, `availability != unavailable`,
  відповідний матч не `rejected` (якщо `weak` — приймаємо, у warning
  `user_selected_weak`). Для `auto_eligible`/`needs_confirmation` — приймаємо
  (явний вибір користувача).
- Успіх: **201 Created**, `Location: /api/v1/sounddl/downloads/{id}`, тіло —
  `DownloadTaskView` (`status=queued`).
- Помилки: 404 `match_not_found` (немає/чужий/протермінований пошук);
  409 `match_not_downloadable` (немає DownloadProvider, availability
  unavailable); 503 `provider_not_configured`; 422 validation.

#### B. `spotify_album` або `spotify_playlist` — пакет

```json
{"source": {"type": "spotify_playlist", "id": "37i9dQZF1DXcBWIGoYBM5M"},
 "auto_select": true, "priority": 50}
```

- `id`: сирий Spotify ID, URI або URL відповідного типу; `type` у тілі
  визначає очікуваний вид ресурсу; невідповідність → 400
  `invalid_spotify_ref`.
- `auto_select` (bool, default true) — чи створювати задачі автоматично для
  `auto_eligible` (§8.6). Якщо false — усі item-и `needs_selection`.
- Успіх: **202 Accepted**, `Location: /api/v1/sounddl/batches/{id}`, тіло —
  `BatchView` (`status=resolving`, counts нульові до резолву).
- Помилки: 422 `batch_too_large` (ліміт треків, §10.1 архітектури,
  default 500), 400 `invalid_spotify_ref`, 503 `provider_not_configured`,
  409 `duplicates_not_ready`? — ні, дублікати перевіряються асинхронно:
  просто 202.
- Пакет створюється асинхронно; резолв/пошук/матчинг не блокують цей запит.
  Клієнт стежить за `GET /batches/{id}` (полінг) і подіями дітей через WS
  (`data.batch`), або відкриває `GET /batches/{id}/items`.

#### C. `direct_url` — дозволений HTTP(S) аудіофайл

```json
{
  "source": {"type": "direct_url", "url": "https://example-cdn.example/audio/example.flac"},
  "metadata": {
    "title": "Example Song",
    "artists": [{"name": "Example Artist"}],
    "album_name": "Example Album",
    "album_artist": "Example Artist",
    "track_number": 3, "disc_number": 1, "release_date": "2021-05-07",
    "genre": ["Electronic"], "isrc": "USABC1234567"
  },
  "priority": 50
}
```

- `metadata` необов’язкове; використовується як target-підказка в межах
  політики `preserve_existing`. Не передавайте у metadata секрети/URL-токени.
  `artists[].name` обов’язкове в кожному елементі; поля альбому/номерів —
  optional. Відсутність метаданих не блокує: Audio Inspector + наявні теги
  файлу.
- URL проходить `UrlGuard` (схема/приватні адреси/redirects) **під час
  створення задачі**: синтаксис і заборонені схеми/приватні IP-літерали →
  400 `url_not_allowed`/`unsupported_source_url`. Мережева перевірка DNS
  може дати 400 `url_not_allowed` (не резолвиться/приватна адреса) або
  прийняти задачу; повторна перевірка — перед кожним запитом. Підписаний URL
  із query-токеном не зберігається в `selection_json`: якщо запит містить
  чутливі параметри, він шифрується в `SecretStore` (`source_ref`).
- Успіх: **201 Created**, `Location: .../downloads/{id}`, тіло
  `DownloadTaskView(status=queued)`. Помилки: 400 (URL), 422.
- Це не пошук і не гарантія прав; клієнт відповідає за правомірність
  використання посилання.

**Інші коди для POST /downloads:** 401/403 — HostAuth; 404
`provider_not_found` (якщо provider_id у source фактично немає — для match);
409 `provider_capability_missing`; 503 `module_disabled`/`download_disabled`
(якщо download-частину вимкнено). 202 ніколи не створює дублікат задачі
через повтор клієнта автоматично — це відповідальність клієнта (див. §1).

### 4.2. `GET /downloads` і `GET /downloads/{id}`

- `GET /downloads` — §2.4. Приклади фільтрів:
  `?status=queued,downloading&batch_id=<uuid>&limit=20`.
  `status` невідомий → 422. `batch_id` чужий → просто порожній список
  (не розкриваємо існування).
- `GET /downloads/{id}` — §2.4; 404 — немає/чужий/видалений. У разі
  видалення м’яко: `history` лишається доступним.

### 4.3. Керування задачею

Усі ці endpoint-и ідемпотентні щодо повторного виклику в тому самому
стані, якщо не вказано інше; тіло запиту порожнє (або `{}`) → без
обов’язкових полів. Успіх повертає **актуальний `DownloadTaskView`**.

#### `POST /downloads/{id}/pause`

- 200 — `queued` → `paused` (перехід виконано одразу) або вже `paused`;
  тіло `DownloadTaskView` зі статусом `paused`.
- 202 — `downloading`: виставлено `pause_requested_at`; тіло має
  `status="downloading"`, `flags.pause_requested=true`; фактичний `paused` —
  після підтвердження worker-ом (подія `download.paused`).
- 409 `invalid_state` — `validating`, `processing`, `importing`, `completed`,
  `failed`, `cancelled` (пауза під час імпорту неможлива). 404 — немає/чужий.
- Після паузи задача звільняє слот; `resume` — єдиний спосіб продовжити.

#### `POST /downloads/{id}/resume`

- 200 — `paused` → `queued` (`pause_requested_at` очищено; подія
  `download.resumed`, `reason="user_resume"`). 409 у всіх інших станах
  (для `failed` є окремий `/retry`). Вже `queued` без запиту паузи — 200
  без події (ідемпотентно). 404.
- Не виконує завантаження синхронно: задача просто повертається в чергу
  (з урахуванням priority/next_attempt_at).

#### `POST /downloads/{id}/cancel`

- 200 — `queued`/`paused` → `cancelled` одразу (cleanup/history/подія
  `download.cancelled`); вже `cancelled` — 200 без нової події.
- 202 — `downloading`/`validating`/`processing`: виставлено
  `cancel_requested_at`; остаточна відповідь — `cancelled` (подія).
- 409 `not_cancellable` — `importing` (або вже `completed`/`failed`), не
  можна скасувати без ризику для цілісності Library. 409 `invalid_state` для
  решти; 404.
- Скасування пакета — `POST /batches/{id}/cancel` (застосовує політику до
  всіх дітей).

#### `POST /downloads/{id}/retry`

- 202 Accepted — лише `failed`: скидає помилку, `attempt_count=0`,
  видаляє старі staging-артефакти, `status=queued`, подія
  `download.resumed` (`reason="manual_retry"`). Тіло `DownloadTaskView`.
- 409 `invalid_state` для інших статусів (для `paused` — `/resume`; для
  `cancelled`/`completed` — створіть новий запит/задачу). 404.
- Повторний retry одразу після 202: якщо задача вже `queued/downloading` —
  409 (не дублюємо).

#### `DELETE /downloads/{id}`

- 204 No Content — задача термінальна (`completed`, `failed`, `cancelled`);
  м’яко видаляє її (`deleted_at=now()`), очищає staging (якщо лишився),
  не торкається Library/History. Повторний DELETE — 204 (ідемпотентно).
- 409 `download_active` — `queued`, `downloading`, `paused`, `validating`,
  `processing`, `importing`: спершу cancel (якщо можливо).
- 404 — немає/чужий/уже фізично прибраний. GET після успішного DELETE — 404.
- Видалення задачі, створеної з пакета, не робить item «новим»: item
  лишається у своєму стані; повторний auto-select не запускається. Для
  пакета доступний `retry-failed`.

## 5. Пакети

Усі endpoint-и нижче вимагають, щоб `batch_id` належав власнику; інакше 404.

### 5.1. `GET /batches`, `GET /batches/{id}`, `GET /batches/{id}/items`

Див. §2.5. Сортування списку — `created_at DESC, id DESC`. Для
`GET /batches/{id}` доступний розширений query `?include=metadata`? Ні:
`metadata` завжди в `BatchView`; важкі item-и — окремим endpoint-ом.
`GET /batches/{id}/items` підтримує `selection_status` CSV і cursor;
  `download_id` у `BatchItemView` береться з `DownloadTask` (якщо задачу
  видалено — null, `selection_status` при цьому лишається `selected` або
  фактичним термінальним). `counts.completed_items` включає item-и з
  `skipped_duplicate`; вони також окремо пораховані в `counts.skipped_items`
  (підмножина completed).

### 5.2. `POST /batches/{id}/items/{item_id}/select`

Тіло: `{"match_id": "0a5c…"}`.

- Item має належати batch-у, бути в `needs_selection` (або `no_match`, якщо
  користувач знайшов матч вручну; для `pending/matching` — 409
  `item_not_ready`); `match_id` належить pinned-пошуку цього batch-а й
  target-у item. Матч не `rejected`; провайдер має capability `download` і
  кандидат доступний. `weak` — приймається з flag `user_selected_weak`.
- Тіло / семантика: створює `DownloadTask` (як `match`), item →
  `selected`; повертає **201 Created**, `Location: .../downloads/{id}`, тіло
  `DownloadTaskView`. Повторне підтвердження того самого item-а, коли задача
  вже існує, → 409 `item_already_selected` (для іншого матчу) або 200 із
  поточною задачею (той самий `match_id`, якщо її ще не видалено).
- Помилки: 404 `batch_not_found`/`item_not_found`/`match_not_found`; 409
  `item_not_ready`, `item_already_selected`, `match_not_downloadable`,
  `invalid_state` (batch cancelled/completed/failed); 422 validation.

### 5.3. `POST /batches/{id}/retry-failed`

- Без тіла. Лише для нескасованого batch-у; повторює **всі** `failed`
  дочірні задачі (скидання як у `/retry`, подія `download.resumed`,
  `reason=manual_retry`) і, якщо item не мав задачі, повертає його в
  `pending` для повторного matching. Completed/skipped/active не змінюються.
- 202 Accepted, тіло — актуальний `BatchView` (після транзакційного
  оновлення). Якщо failed-елементів немає → 409 `no_failed_items`.
- 409 `invalid_state` для `cancelled`; для `completed`/`completed_with_errors`
  дозволено, якщо є failed (переводить у `active`). 404 — немає/чужий.

### 5.4. `POST /batches/{id}/cancel`

- 202 Accepted, тіло `BatchView` — якщо є активні задачі/резолв; у
  транзакції `cancel_requested_at=now()`, мг’які immediate-cancel для
  queued/paused, для активних — прапорець; item-и без задач стають
  `cancelled`; нові задачі не створюються. Остаточний `cancelled` — коли всі
  дочірні задачі термінальні; події `download.cancelled` — на кожну задачу.
- 200 OK, тіло `BatchView` — якщо пакет уже `cancelled` (ідемпотентно) або
  скасування завершилося синхронно (не було активних). 409
  `invalid_state` — якщо пакет уже `completed`/`completed_with_errors`/
  `failed` (скасувати завершене не можна). 404.
- Під час скасування вже `importing` задачі даються завершитися (як у §9.3);
  вони можуть стати `completed` після запиту cancel. Batch-статус при цьому
  все одно `cancelled` після термінації всіх дітей; counts показують
  фактичні completed.

## 6. Провайдери

`GET /api/v1/sounddl/providers`, `GET /providers/{id}`,
`GET /providers/{id}/status` — див. §2.7. Жодних POST/PUT для зміни
конфігурації через API у v1 немає: credentials/увімкнення — адміністративна
конфігурація хоста (provider-INI/env/vault). Інтерактивний OAuth-потік для
Spotify user token є окремою опційною фазою (D-3) і не входить у цей
стабільний контракт; якщо вмикається, callback-маршрути монтуються в хост і
захищені state/PKCE, але не змінюють ці три GET-и.

## 7. Коди помилок (зведено)

| HTTP | `code` | Коли |
|---:|---|---|
| 400 | `invalid_request` | Некоректна комбінація параметрів |
| 400 | `invalid_cursor` | Пошкоджений cursor |
| 400 | `invalid_spotify_ref` | Не Spotify URL/URI/ID, невідомий type або конфлікт type |
| 400 | `invalid_provider` | Невідомий/не search-провайдер у `providers` |
| 400 | `url_not_allowed` / `unsupported_source_url` | Direct URL не пройшов політику |
| 401 | `not_authenticated` | Немає/невалідна автентифікація |
| 403 | `forbidden` | Хост явно заборонив дію/scope |
| 404 | `search_not_found`, `match_not_found`, `download_not_found`, `batch_not_found`, `batch_item_not_found`, `provider_not_found` | Немає, чужий або (для download) soft-deleted |
| 409 | `search_not_ready` | Targets/matches ще не готові |
| 409 | `invalid_state` | Дія недозволена з поточного стану (pause/resume/cancel/delete/retry/select) |
| 409 | `match_not_downloadable` | Провайдер без download-capability або availability=unavailable |
| 409 | `item_not_ready` / `item_already_selected` | Пакетний item не готовий/уже вибрано інший матч |
| 409 | `not_cancellable` | cancel під час importing або для completed/failed |
| 409 | `download_active` | DELETE активної задачі |
| 409 | `no_failed_items` | retry-failed без кандидатів |
| 410 | `search_expired` | TTL минув (якщо рядок ще є) |
| 422 | `validation_error` | Pydantic-помилка/ліміт batch_too_large/невідомі поля |
| 429 | `rate_limited` | Хост-обмежувач частоти API |
| 500 | `internal_error` | Необроблена помилка; без деталей клієнту |
| 503 | `module_disabled`, `search_disabled`, `download_disabled`, `provider_not_configured`, `service_unavailable` | Вимкнений модуль/підсистема, немає валідного провайдера |

Для 409 `invalid_state` у `details.allowed_actions` рекомендовано повертати
масив дозволених дій (`["pause","cancel"]`), але це розширення не змінює
обов’язкові коди. 405/406/415 — за стандартною обробкою роутера хоста.
Помилки провайдерів не «просочуються» сирими: у 5xx/503 лише стабільний
код і безпечне повідомлення; деталі — в логах за `request_id`.

## 8. WebSocket `/ws/v1/sounddl`

### 8.1. Підключення та авторизація

- WebSocket піднімається на тому самому роутері/ASGI-застосунку хоста.
  Автентифікація — через `HostAuth`: браузерні клієнти надсилають ту саму
  сесійну cookie, що й для REST; не-браузерні можуть використовувати
  заголовок Authorization, який підтримує хост. **Довгоживучий токен у query
  string не приймається і не логується.** Доступ без автентифікації — закриття
  з close-code `4401` (policy violation) або HTTP 401 до upgrade — за
  правилами хоста.
- Після підключення Principal фіксується. Кожна подія фільтрується:
  `event.owner_id == principal.owner_id`; адмін-роль (якщо є в хоста) може
  підписатися на всіх, але це не типовий режим. Клієнт не може змінити
  `owner_id` повідомленням.
- Опційні query-параметри handshake: `since=<event_id>` (курсор replay,
  див. нижче), `download_id=<uuid>` (CSV, ≤100) або `batch_id=<uuid>` (CSV,
  ≤100) — початковий фільтр. Після підключення клієнт може надіслати
  `filter`-команду (§8.3). Якщо нічого не вказано — потік **усіх** подій
  власника (для його завдань).
- Один WS-процес не блокується іншими: для кожного з’єднання обмежена
  вихідна черга (наприклад ≤1000 повідомлень). Якщо клієнт не встигає —
  dispatcher відкидає `download.progress` для цього з’єднання (state-події
  лишає), а клієнту надсилається `resync.required`; за тривалого
  переповнення з’єднання закривається. Повільний клієнт не впливає на БД чи
  інших.

### 8.2. Формат повідомлень

Усі повідомлення — текстові JSON-об’єкти (UTF-8).

**Доменна подія (server → client):**

```json
{
  "type": "download.progress",
  "event_id": "1842",
  "occurred_at": "2026-12-23T10:00:20.123Z",
  "data": {
    "download_id": "b3c4…",
    "status": "downloading",
    "revision": 7,
    "downloaded_bytes": 104857600,
    "total_bytes": 209715200,
    "percent": 50.0,
    "bytes_per_second": 1048576,
    "eta_seconds": 100,
    "progress_updated_at": "2026-12-23T10:00:20Z",
    "batch": null
  }
}
```

- `type` — рівно один із 11 типів §8.4. `event_id` — рядкове подання
  `sounddl_outbox_events.id` (монотонний курсор). `occurred_at` — час
  транзакції. `data.download_id` — UUID задачі. `data.status` — статус у БД
  **після** зміни (для `download.failed` non-final — `queued`!). `revision` —
  `DownloadTask.row_version` після операції. `data.batch` — або `null`, або:

```json
{"id":"e5f6…","status":"active","total_items":42,"completed_items":12,
 "failed_items":1,"cancelled_items":0,"skipped_items":3,"percent":28.6}
```

- **Гарантії:** at-least-once; подія може прийти двічі або (при втраті
  з’єднання) не прийти — клієнт дедуплікує за `event_id` і при розриві/
  пропуску `revision` перепитує `GET /downloads/{id}`. Порядок у межах
  з’єднання — за `event_id` (усі події одного process-dispatcher-а йдуть
  послідовно). `revision` збільшується на кожній зміні задачі; прогалина в
  ревізіях для одного `download_id` — сигнал зробити REST-звірку (прогрес
  навмисно тротлиться, тому пропуск progress-подій можливий, але state-події
  пишуться завжди).
- **Протокольні повідомлення** (не доменні події, без числового `event_id`):
  `connection.ready`, `pong`, `resync.required`, `error`.

`connection.ready` (перше після авторизації/початку replay):

```json
{"type":"connection.ready","data":{"connection_id":"c1a2…",
 "cursor":"1842","heartbeat_seconds":30,"resync_required":false}}
```

`cursor` — `event_id` останньої події, яку сервер уже надіслав/за якою
починатиметься live-потік. Якщо replay не вдався — `resync_required:true`
і клієнт має взяти REST-знімок.

`resync.required`:

```json
{"type":"resync.required","data":{"reason":"cursor_expired",
 "message":"Потрібно оновити стан через REST"}}
```

`reason`: `cursor_expired` (курсор старіший за retention), `cursor_unknown`,
`replay_limit_exceeded`, `overflow`. Після нього клієнт перечитує
`GET /downloads/{id}` / `GET /batches/{id}` / списки, потім може
продовжити отримувати live-події. Сервер не гарантує відтворення всієї
історії; БД — джерело істини.

`error` (protocol-level, не HTTP): `{"type":"error","data":{"code":"invalid_message","message":"…"}}`.

### 8.3. Повідомлення клієнта (client → server)

Клієнт надсилає лише команди; сервер може ігнорувати невідомі `op` з
`error.code="invalid_message"` (або закрити за політикою хоста).

| `op` | Тіло | Відповідь |
|---|---|---|
| `ping` | `{"op":"ping","nonce":"abc"}` (необов’язково) | `{"type":"pong","nonce":"abc"}`; server також може періодично надсилати `ping`-подію, клієнт відповідає `pong` |
| `pong` | `{"op":"pong","nonce":"…"}` | без відповіді; оновлює last-seen |
| `filter` | `{"op":"filter","download_ids":["…"],"batch_ids":["…"]}` (порожні масиви = без фільтра; max 100 кожного) | `{"type":"filter.applied","data":{"download_ids":[…],"batch_ids":[…]}}`; наступні події — лише за фільтром (state-перевірка ownership і надалі) |
| `resubscribe` | `{"op":"filter","download_ids":[],"batch_ids":[]}` | прибрати фільтр |

- Клієнт не може «замовити» чужі `download_id`/`batch_id`: невідомі або
  чужі ідентификатори не додаються у фільтр (відповідь `filter.applied`
  показує фактично застосовані; помилка ownership не розкриває існування).
- Сервер може надсилати JSON-ping (`{"type":"ping","ts":"…"}`) кожні
  `heartbeat_seconds`; клієнт має відповісти `{"op":"pong","ts":"…"}`. Якщо
  від клієнта немає жодного кадру (pong/ping/filter) понад 2×heartbeat
  інтервалу — сервер закриває з’єднання (код `4408` або типовий 1001,
  залежно від роутера). Клієнт може слати власні `ping` частіше.

### 8.4. Типи подій і payload

Події створюються в тій самій транзакції БД, що й перехід. Нижче перелічені
специфічні поля `data`; спільні (`download_id`, `status`, `revision`,
`batch`) присутні завжди.

| Тип | Коли (стан після) | Додаткові поля `data` |
|---|---|---|
| `download.created` | Задачу створено (`queued`), включно з auto-створенням у batch | `source_kind`, `provider_id`, `target_title`, `priority`, `batch` |
| `download.started` | Задача отримала слот і перейшла у `downloading`; повторні спроби теж | `attempt`, `recovered` (bool — reclaim після падіння), `resume_offset_bytes` |
| `download.progress` | Періодично під час `downloading` (не частіше інтервалу) | `downloaded_bytes`, `total_bytes`, `percent`, `bytes_per_second` (nullable), `eta_seconds` (nullable), `progress_updated_at` |
| `download.paused` | Підтверджена пауза (`paused`) | `downloaded_bytes`, `total_bytes`, `reason` (`user`) |
| `download.resumed` | `paused→queued` або ручний retry `failed→queued` | `reason` (`user_resume` \| `manual_retry`), `next_attempt_at` |
| `download.validating` | Почалася перевірка (`validating`) | `size_bytes`, `source_complete` (bool) |
| `download.processing` | Перевірка успішна, почався metadata/artwork (`processing`) | `format`, `duration_ms`, `size_bytes` (зі `audio_info`) |
| `download.importing` | Почався імпорт у Library (`importing`) | `file_sha256`, `size_bytes` |
| `download.completed` | Термінально завершено (`completed`) | `import_outcome` (`imported` \| `skipped_duplicate` \| `not_requested`), `library_track_id` (nullable), `final_sha256`, `audio` (format/duration_ms/bitrate/sample_rate/channels), `warnings[]`, `batch` |
| `download.failed` | Невдала спроба або термінальний збій | `error:{code,message,retryable}`, `final` (bool), `will_retry` (bool), `next_attempt_at` (nullable), `attempt_count`, `max_attempts`, `batch`. Для `final=false` статус у БД `queued` (retry заплановано); для `final=true` — `failed` |
| `download.cancelled` | Термінально скасовано (`cancelled`) | `reason` (`user` \| `batch_cancel` \| `user_batch_cancel`), `downloaded_bytes` (якщо є), `batch` |

Додатково:
- `download.failed` — **не завжди термінальний**: `final=false` означає лише
  невдалу спробу; наступний `download.started` прийде після `next_attempt_at`.
  Термінальний `failed` має `final=true`, `will_retry=false`.
- Після `download.completed` або термінального `download.failed` /
  `download.cancelled` подальших подій для цієї задачі не буде, поки
  користувач не зробить `retry` (тоді знову `download.resumed` → `started`).
- `download.progress` може бути пропущений (тротлінг); повний перелік
  state-подій завжди в outbox. `data` не містить URL із токенами, заголовків
  чи шляхів файлів. `library_track_id` — лише для власника.
- Batch-події окремими типами не є: будь-яка подія дочірньої задачі несе
  актуальний `data.batch` (якщо задача в batch); для змін statusу batch без
  задачі клієнт використовує GET (це рідкісні переходи `resolving` →
  `awaiting_confirmation` без створеної задачі).

### 8.5. Перепідключення, replay, синхронізація

1. **Звичайний розрив:** клієнт перепідключається з останнім отриманим
   `event_id` у заголовку `Last-Event-ID` (для не-браузерів) або query
   `?since=<event_id>` (для браузерів; cursor не є секретом). Також можна
   повторити активний фільтр у query.
2. **Replay:** сервер перевіряє Principal, бере з outbox події з
   `id > since` **тільки цього owner_id** (і його фільтра), у порядку `id`,
   не більше `websocket.replay_limit` за один прохід. Якщо рядків більше —
   надсилає доступні до ліміту, потім `resync.required`
   (`replay_limit_exceeded`) і завершує replay; клієнт читає REST-знімок і
   перепідключається з новим cursor-ом (можна почати з максимуму, щоб не
   тягнути стару історію). Дублікати можливі — клієнт дедуплікує за
   `event_id`.
3. **Курсор поза retention / невідомий:** `resync.required`
   (`cursor_expired` / `cursor_unknown`). Клієнт оновлює стан через REST
   (`GET /downloads`, `GET /batches`, конкретні ресурси) і може залишитися
   підключеним: сервер після `resync.required` починає live-потік від
   поточного максимуму outbox. Ніякої «тихої» втрати подій без цієї
   вказівки немає.
4. **Новий клієнт без `since`:** сервер НЕ відправляє історію; `cursor` у
   `connection.ready` — поточний максимум `id` на момент підключення; далі
   лише нові події. Стан клієнт завжди бере через REST-знімок.
5. **Відсутність WS:** клієнт завжди може працювати через полінг REST
   (`GET /downloads/{id}`, `/batches/{id}`); це повноцінна поведінка, не
   деградація контракту.

### 8.6. Реалізація доставки (для розробника)

- Outbox-запис створюється в тій самій транзакції, що стан; event
  `payload` містить уже підготовлений JSON `data` (або його побудова з тієї ж
  транзакції). `aggregate_id` = download_id, `owner_id`/`batch_id` для
  фільтрації. `event_id` у клієнтському конверті — string(id).
- `ws/dispatcher.py` у кожному процесі періодично (`websocket.poll_interval_ms`)
  читає `sounddl_outbox_events` з `id > local_cursor` (нові процеси
  встановлюють `local_cursor` на MAX(id) на старті) і передає події у
  `ws/hub.py`; hub розсилає їх локальним з’єднанням, що проходять фільтр і
  ownership. **`published_at` не ставимо глобально**: кожен процес має свій
  курсор, тож кілька процесів/WS-інстансів не «з’їдають» події один у
  одного. Це at-least-once, не exactly-once.
- Для replay конкретного з’єднання `ws/replay.py` робить запит до outbox за
  `id > since` і `owner_id=principal.owner_id` (фільтр застосовується в
  пам’яті/за batch_id), порядок `id`, limit `replay_limit`; далі live-курсор
  установлюється на останню надіслану/поточну max-id. Гонку replay↔live
  закриваємо тим, що live починає з `id > cursor_after_replay`, а події, що
  прийшли під час запиту, будуть у наступному poll-і.
- Обов’язкові тести: два процеси/два hub-и, reconnecting client,
  cursor-expired, duplicate delivery, owner isolation, slow client,
  progress coalescing, transaction rollback не залишає outbox-подію.
