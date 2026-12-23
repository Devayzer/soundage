# SoundDL — план реалізації поетапно

- Версія: 1.0 (Етап 2), 2026-12-23. Статус: **план; реалізація ще не почата**.
- Пов’язані документи: [Архітектура](SOUNDDL_ARCHITECTURE.md) · [Структура файлів](SOUNDDL_FILE_STRUCTURE.md) · [База даних](SOUNDDL_DATABASE.md) · [API/WebSocket](SOUNDDL_API.md)

Цей план — порядок робіт, а не дозвіл починати. **Gate 0** вимагає явного
погодження архітектури та рішень D-1…D-10 із §19 архітектури. Дати не
фіксуються: спочатку має з’явитися реальний хост Soundage (або явне рішення
будувати його паралельно). Оцінки фаз — відносні (S/M/L); реалістичний
порядок важливіший за календар.

## 0. Передумови й межі

### 0.1. Жорсткі передумови

1. **Реальний Soundage.** Stage 1 знайшов у репозиторії лише порожній
   `main.py`, порожній `modules/sounddl/` і `.venv` із pip. Доки немає коду
   хоста, «інтеграція» перевіряється лише на тестовому FastAPI-хості та
   fake Library. Це не production. D-1 має бути вирішене до Gate 1.
2. **Погоджені рішення D-1…D-10.** Особливо: стек і залежності (D-2),
   Spotify tier/OAuth (D-3), відмова від SoundCloud-завантаження й
   відсутність підтвердженого Bandcamp-пошуку (D-4), формати/без перекодування
   (D-5), дефолти matching (D-6), семантика auto_import (D-7), секрети (D-8),
   обсяг опційних провайдерів (D-9), FK у Library (D-10).
3. **Реальний HIC.** `HostAuth`, `HostDatabase`, `HostLibraryGateway`,
   `HostLifecycle`, `HostRouter` мають бути підтверджені на справжньому
   хості. Якщо їх немає, спочатку створюється мінімальний хост-контракт у
   Soundage (окрема, погоджена робота), а не власна Library/БД у SoundDL.

### 0.2. Не робимо ніколи в межах цього плану

Власний HTTP-сервер/порт; власна БД, engine або другий Alembic; власна
музична бібліотека/таблиця треків; обхід DRM/підписів/лімітів; завантаження
аудіо з Spotify; stream-ripping YouTube/SoundCloud; `yt-dlp`/недокументовані
ендпоінти; перекодування аудіо (в v1); реальні секрети в git; зміни
наявних файлів Soundage без окремої інтеграційної зміни.

## 1. Огляд фаз

| Фаза | Назва | Залежить від | Обсяг | Основний результат / тести |
|---:|---|---|---|---|
| 0 | Gate: рішення, хост, контракт | — | S | Погодження D-1…D-10; підтверджений HIC |
| 1 | Foundation: пакет, конфіг, core | 0 | S | `bootstrap`-скелет, Settings/ProviderSettings, clock/errors/logging/url_guard; `test_config`, `test_url_guard`, `test_redaction` |
| 2 | Persistence & outbox | 1 | M | models + міграція + repositories + session/lease helpers; `test_migrations`, `test_repositories`, `test_outbox_atomicity` |
| 3 | Spotify Metadata Engine | 2 | M | auth/client/rate/cache/parser/normalizers/resolvers; mock-тести Spotify |
| 4 | Providers: contracts/registry + Direct policy | 1, 3 | M | capabilities, provider manager, URL guard integration; provider contract tests |
| 5 | Matching Engine | 1 | M | normalize/version/scorer/policy/ranker; золоті matching-тести |
| 6 | Search Engine + Search API | 2,3,4,5 | L | search.service/runner/engine, cache, endpoints `/search…`; search integration + API tests |
| 7 | Staging, HTTP fetch, Audio Inspector | 2 | L | storage.*, downloads.fetcher/retry/checkpoint, audio.*; `test_range_resume`, `test_audio_inspector` |
| 8 | Metadata, Artwork, Library Gateway | 2,7 | L | `metadata.*`, `artwork.*`, `library.*`; round-trip тести, idempotent import, duplicate tests |
| 9 | Queue Worker + Download Engine + control API | 2,4,7,8 | L | states/engine/service, queue.*, download endpoints; `test_download_direct`, queue concurrency/recovery, control API |
| 10 | Batch Processor (album/playlist) | 6,9 | L | batches.*; batch integration/recovery/API tests |
| 11 | WebSocket + повний API surface | 9,10 | M | ws.*, history/queue/providers endpoints, OpenAPI; WS tests, API tests |
| 12 | Hardening: security, performance, retention | 9,10,11 | M | audit security, stress/soak, orphan cleanup, error paths; security/regression тести |
| 13 | Optional providers (YouTube, SoundCloud Search) | 4,12 | M (gated) | gated адаптери за конфігом; contract tests |
| 14 | Release readiness | усі | S | повний тест-прогін, migration upgrade/downgrade, smoke, документація, sign-off |

Орієнтовно це 8–12 інженерних тижнів одному досвідченому розробнику за умови
наявного хоста й доступів; оцінка не є зобов’язанням. Без реального хоста
Gate 1 не проходиться, і «production»-частина не може бути завершена.

## 2. Деталі фаз

### Phase 0 — Gate: рішення й хост (без коду)

**Мета:** отримати право почати реалізацію на реальному Soundage.

- Підтвердити §19 архітектури (D-1…D-10), зафіксувати відповіді в рішенні
  (ADR/протокол зустрічі). Якщо обрано інший стек/провайдер — оновити
  документи до коду.
- Повторити Stage 1 на реальному репозиторії: знайти app factory, router,
  auth dependencies, session factory/Base, Alembic-гілку, Library service/
  моделі, WebSocket менеджер, конфігурацію, логер, тестовий раннер.
- Оформити Host Integration Contract: імена методів, transaction semantics
  Library, idempotency key, типи `library_track_id`, ownership principal.
- Зафіксувати профіль розгортання: один процес чи кілька, PostgreSQL чи
  інша БД, ОС/шляхи, розмір диска, хто адмініструє секрети.
- Перевірити ліцензійну/платформну досяжність: Spotify tier/квоти, YouTube
  API key (якщо потрібен), SoundCloud app (лише якщо погоджено search-only),
  Bandcamp (лише офіційний доступ). Без credentials опційні адаптери не
  блокують ядро.
- **Exit:** письмове «так» на архітектуру й план; реальний хост/HIC доступний
  або окремо погоджений план його створення. **До цього — жодного коду.**

### Phase 1 — Foundation (S)

**Мета:** каркас, який компілюється, валідовує конфігурацію й не робить
зовнішніх викликів.

- `modules/sounddl/` пакет, `__init__.py`, `bootstrap.py` (composition root
  скелет), `runtime.py` (start/stop скелет), `core/{clock,ids,errors,events,
  host,logging,redaction,pagination,secret_store,url_guard}.py`.
- `config/{settings,provider_settings,loader}.py`; `config/sounddl.ini` і
  `config/sounddl.providers.ini` з прикладами §17 (без секретів).
- Затверджені залежності в lock-файлі хоста (або окремий lock, якщо так
  прийнято в хості). Перевірити Python 3.12/3.13/3.14 у CI-матриці; поточна
  `.venv` — 3.14.7.
- `conftest.py`, `support/{clock,host,factories}.py`.
- **Тести/exit:** `test_config`, `test_pagination`, `test_redaction`,
  `test_url_guard` (unit), import smoke; невідомий ключ INI → помилка старту;
  `enabled=false` не монтує routes/runtime; жоден секрет не в логах.
- **Не робити:** БД-таблиці, мережеві клієнти, «заглушки» методів, які мають
  бути реалізовані пізніше (замість цього — відсутній модуль/фаза).

### Phase 2 — Persistence & outbox (M)

**Мета:** єдина БД хоста як надійне джерело істини й черга.

- `persistence/base.py`, `models.py` (усі таблиці [БД-документа](SOUNDDL_DATABASE.md)),
  `session.py` (`SessionScope`/UoW, dialect capabilities), `repositories.py`,
  `migrations/versions/0001_sounddl_initial.py`.
- Хост підключає metadata SoundDL і ревізію до своєї Alembic-гілки; жодного
  власного engine/alembic.ini.
- Outbox-побудова (`core.events`), атомарність state+event, helpers для
  claim/lease/optimistic UPDATE (`row_version`), keyset-репозиторії.
- **Тести/exit:** `test_migrations` (upgrade з нуля; downgrade лише SoundDL;
  хост-таблиці неушкоджені), `test_repositories` (FK/унікальності/каскади),
  `test_outbox_atomicity` (rollback не лишає подій), CI на PostgreSQL для
  row-lock/partial index; SQLite — fast tests.
- **DoD:** схема відповідає документу; жодного SQL поза репозиторіями; ніяких
  «другої БД» файлів.

### Phase 3 — Spotify Metadata Engine (M)

**Мета:** офіційний Spotify як primary metadata, без його використання для
аудіо.

- `url_parser.py`, `errors.py`, `models.py`, `auth.py`, `rate_limit.py`,
  `cache.py`, `client.py`, `normalizer.py`, `resolvers/*`, `provider.py`.
- Client Credentials app-token; optional Authorization Code (D-3) із
  `SecretStore`/`ProviderAccount`; single-flight; refresh; мінімальні scopes.
- Реалізувати саме актуальні з огляду на 2026-12-23 ендпоінти: `/search`,
  `/tracks/{id}`, `/albums/{id}`, `/albums/{id}/tracks`, `/artists/{id}`,
  `/artists/{id}/albums`, `/playlists/{id}`, `/playlists/{id}/items`.
  Search limit ≤10, playlist items ≤100, пагінація за фактичними полями.
- Обробка 401/403/404/429 rate vs QUOTA/5xx/timeout; `Retry-After`;
  часткові warnings; кеш TTL + LRU; не логувати токени; не завантажувати
  preview/audio.
- **Тести/exit:** mock `test_spotify_*`, `test_spotify_resolvers`,
  `test_spotify_provider`; усі гілки помилок; опційний live smoke-тест
  (окремо, не CI). Перевірити ще раз офіційні changelog/tier перед релізом.
- **Не робити:** `DownloadProvider` для Spotify, для приватних playlist-ів
  без user OAuth — чітка помилка/`auth_required`.

### Phase 4 — Provider contracts, registry/manager, Direct policy (M)

**Мета:** розширюваність без змін ядра й чесна capability-модель.

- `providers/contracts.py`, `models.py`, `registry.py`, `manager.py`;
  `direct/provider.py` (DownloadProvider only), `url_guard` у дії.
- `ProviderDescriptor` (search/metadata/download), registry fingerprint,
  health/cooldown у БД, upsert `sounddl_providers`, enabled/priority з
  provider-конфігу; відсутність credentials → статус, а не падіння модуля.
- Паралельний пошук/тайм-аути (для майбутніх search-адаптерів), без
  реалізації ще не погоджених провайдерів.
- **Тести/exit:** `test_provider_contract`, `test_direct_provider`,
  `test_provider_status`; перевірка, що Spotify не має DownloadProvider, а
  Direct не має SearchProvider; жодних NotImplemented-заглушок.
- **Gated:** YouTube/SoundCloud адаптери не створюються тут (Phase 13).

### Phase 5 — Matching Engine (M)

**Мета:** пояснювана й конфігурована оцінка відповідності.

- `matching/{models,normalize,version_tags,scorer,policy,ranker,explain}.py`.
- Ваги 40/20/20/15/5; N/A renormalization + coverage; ISRC absence не штраф;
  Unicode; виконавці; тривалість; версійні класи/конфлікти/ремастер;
  suspicious flags; verdict thresholds; auto state/margin.
- **Тести/exit:** золоті набори (`test_matching_*`): exact/missing ISRC,
  wrong live/remix/cover, original↔remaster, duration mismatch, featured
  artists, Unicode, preview, ties; перевірено, що score/coverage не
  дають auto без достатньої доказової бази.
- **Gate:** D-6 — зафіксувати дефолти; калібрація лише через тести/дані
  (не «підкрутити» під конкретний трек). Зміна ваг → нова `algorithm_version`/
  weights snapshot.

### Phase 6 — Search Engine + Search API (L)

**Мета:** агрегований пошук за текстом/URL/ID, включно з колекціями, як
асинхронне завдання.

- `search/{models,cache,query_builder,dedupe,engine,runner,service}.py`;
  `api/router.py`, `api/dependencies.py`, `api/errors.py`, `api/schemas.py`
  (search-частина), `api/routes/search.py`.
- SearchRunner із lease, `search.max_concurrent`; паралельно провайдери з
  тайм-аутами; dedupe; persist results/matches; statuses
  `queued/running/completed/partial/failed`; warnings; кеш TTL, pinned batch;
  recovery running→requeue; idempotent upserts.
- Text search Spotify catalog + targets for top tracks; URL/ID track/album/
  playlist/artist; колекції targets (але batch-processing ще в Phase 10;
  `GET /search` для колекції вже працює).
- **Тести/exit:** `test_search_engine`, `test_search_runner_recovery`,
  `api/test_search_api`; partial при падінні одного провайдера; timeouts;
  кеш/refresh; ownership; 202/Location/GET polling; жодної реальної мережі.
- **Обмеження:** search не створює DownloadTask; це робить API/Phase 9.

### Phase 7 — Staging, Fetcher, Audio Inspector (L)

**Мета:** безпечно завантажити байти (з Range) й довести, що це цілісне
аудіо.

- `storage/{paths,staging,space,manager,errors}.py`,
  `downloads/{errors,retry,models,checkpoint,fetcher}.py`,
  `audio/{errors,models,formats,ffprobe,decode_check,hashing,inspector}.py`.
- URL guard/pinned transport/ручні redirects у Fetcher; Range/If-Range,
  200/206/416, Content-Range, Accept-Encoding identity, ліміти,
  chunk-write/flush/fsync, checkpoint + `stat.size` reconciliation, pause/
  cancel cooperative; SHA-256; повний decode-check FFmpeg за наявності;
  дозволені формати/сигнатури.
- **Тести/exit:** `test_storage_paths`, `test_audio_formats`,
  `test_range_resume` (у т.ч. обрив/зміна ETag/200-fallback/416),
  `test_audio_inspector` (реально згенеровані mp3/flac/m4a/ogg/opus/wav,
  пошкодження/обрізання/невідповідність тривалості).
- **Не робити:** тегування, Library-імпорт, запис станів-задач у БД — наступні
  фази; тут — компонентні тести через тимчасові файли й mock HTTP.

### Phase 8 — Metadata Processor, Artwork, Library Gateway (L)

**Мета:** зберегти оригінальну якість, дописати метадані й імпортувати в
Soundage Library без дубля.

- `metadata/{models,reader,merger,mapping,processor,writers/*}.py`,
  `artwork/{models,validator,fetcher,manager}.py`,
  `library/{models,contracts,duplicate,importer}.py` +
  `host_adapter.py` (реальний — після HIC) + тестовий InMemory.
- Read/merge/write на working-копії, збереження невідомих тегів; atomic
  replace; повторна перевірка; повернення оригіналу при помилці.
- Artwork: вибір/завантаження/перевірка/ліміт, non-fatal warning, без Pillow.
- LibraryGateway: `find_import(task_id)` → `import_audio(idempotency_key)` →
  `find_duplicate`; усі три сценарії (успіх, duplicate skip, failure з
  ідемпотентним повтором). `skip_duplicates`, `auto_import`.
- **Тести/exit:** `test_metadata_merge`, `test_metadata_writers`,
  `test_artwork`, `test_metadata_processor`, `test_library_import`,
  `test_duplicate_detection`; round-trip на реальних файлах; симуляція
  падіння між імпортом і commit.
- **Gate:** підтвердити формати Library (D-5) та реальний `host_adapter`
  після HIC; якщо хоста ще немає — тести зелені з fake, але production
  інтеграція не приймається.

### Phase 9 — Queue Worker, Download Engine, control API (L)

**Мета:** end-to-end задача Direct URL із чергою, паузою, retry,
відновленням після перезапуску.

- `downloads/{states,engine,service}.py`, `queue/{manager,lease,recovery,
  worker}.py`; `api/routes/downloads.py` (match/direct частина, list/get,
  pause/resume/cancel/retry/delete), `api/routes/history.py`,
  `api/routes/queue.py`, `providers` routes (якщо не в Phase 6/11);
  `runtime.py` реальний start/stop worker pool.
- FSM за §9.3: claim, lease/heartbeat, global max_concurrent, priority,
  retries/backoff, pause/resume, cancel, retry, delete; crash recovery active
  states; reconciliation temp; orphan cleanup (базовий).
- Pipeline: fetch → validate → process → import → complete. `DownloadTask`
  з `match` і `direct_url`; auto_selection checklist §8.6 виконується для
  batch (Phase 10) та явного вибору матчу.
- **Тести/exit:** `test_download_direct`, `test_queue_concurrency` (2
  worker, max ≤10, priority), `test_queue_recovery` (reclaim active states,
  pause/cancel flags), `test_retry_backoff`, `api/test_downloads_api`,
  `api/test_download_control_api`, `api/test_history_api`,
  `api/test_queue_api`; restart simulation: dispose runtime, новий на тих
  самих DB/temp → задача продовжується/завершується без дублювання.
- **DoD:** жодного слот-перевищення; старі worker-и не проходять fencing;
  after crash in importing — import не дублюється (через `find_import`).

### Phase 10 — Batch Processor: album/playlist (L)

**Мета:** пакетна обробка з порядком, незалежними долями й відновленням.

- `batches/{models,progress,service,processor}.py`;
  `api/routes/batches.py`; зв’язка SearchRunner→BatchProcessor; auto-select;
  `needs_selection`/`no_match`/`skipped_duplicate`; duplicate pre-check.
- Album `/albums/{id}/tracks`; Playlist `/playlists/{id}/items`; збереження
  позицій, disc/track; repeat items → skip; ліміт `[search].max_tracks_per_batch`
  (default 500).
- Batch FSM/job lease (`resolving`) із recovery; progress counts; `select`,
  `retry-failed`, `cancel`; незалежні child tasks; child events містять
  `data.batch`; count consistency transaction.
- **Тести/exit:** `test_batch_album`, `test_batch_playlist`,
  `test_batch_recovery`, `api/test_batches_api`; повний плейлист 500+
  треків — 422/batch_too_large; повторний вхід; уже імпортовані; cancel під
  час різних станів; restart resolving/active/awaiting.
- **Gate:** перевірити актуальні обмеження Spotify playlist access для
  обраного tier/OAuth; доступність вмісту не гарантується.

### Phase 11 — WebSocket і повний API surface (M)

**Мета:** реалізувати події, історію, провайдер-ендпоїнти й контракт API
повністю.

- `ws/{protocol,auth,connections,hub,replay,dispatcher,endpoint}.py`;
  завершити `api/routes/providers.py`; OpenAPI/схеми; route ordering;
  `api/router.py` повний.
- 11 типів подій; outbox dispatcher у кожному процесі (local cursor, no
  global published_at); replay за `Last-Event-ID`/`since`, `connection.ready`,
  resync; owner isolation; heartbeat; slow consumer; optional filters.
- History-ендпоїнт із фільтрами/cursor; GET /queue; provider status із
  health/cooldown; повні коди помилок; всі 200/201/202/204/409/410.
- **Тести/exit:** усі `ws/test_ws_*`: auth, 11 events, reconnect/replay,
  cursor retention→resync, duplicate, owner isolation, slow consumer; всі
  `api/test_*`; OpenAPI-схема валідна й відповідає документу.
- **DoD:** WS не є джерелом істини: kill WS/dispatcher → клієнт відновлює
  стан через REST. Ніяких подій до commit.

### Phase 12 — Hardening: безпека, стійкість, продуктивність (M)

- Security review: SSRF-матриця (IPv4/IPv6/rebinding/redirect), URL
  allowlists, redirect chain, path traversal/symlink, MIME/magic/decode
  bombs (ліміт часу/розміру), redaction-аудит логів, секрети у vault,
  ownership-тести на кожному ресурсі.
- Reliability: fault injection для БД-помилок/втрати lease/повільного
  диска/FFmpeg timeout; restart mid-import/mid-download; orphan cleaner;
  outbox retention; error taxonomy.
- Performance/soak: 10 одночасних завантажень, 500-трековий playlist,
  паралельні пошуки, кілька worker-ів; перевірити, що глобальний ліміт і
  БД не деградують; оптимізація індексів/запитів за фактичними планами.
- Docs: `[main] enabled` feature flag і rollback план; health-runbook
  (quota/auth/disk/temp), оновлення експлуатаційної документації.
- **Тести/exit:** `test_architecture_boundaries`, security/regression suite,
  stress/soak, dependency CVE/audit (у хості), без відкритих high/critical
  дефектів; coverage-ціль для чистої доменної логіки (matching, FSM, retry,
  url_guard, merge) — ≥90% рядків; загальний поріг — за рішенням хоста.

### Phase 13 — Optional providers (M, gated)

- `providers/youtube/{client,normalizer,provider}.py`: офіційний Data API
  `search.list`, API key, quota-aware; SearchProvider only; disabled default.
- `providers/soundcloud/{client,normalizer,provider}.py`: офіційний API,
  OAuth client credentials/refresh (single-use), search; **тільки search,
  без DownloadProvider**; disabled default; тільки після підтвердження
  доступу. SoundCloud API Terms забороняють download/store — D-4.
- Bandcamp: не реалізуємо без офіційного API/письмового дозволу; при
  отриманні — новий адаптер без зміни ядра.
- **Тести/exit:** спільні `test_provider_contract`, provider tests; 429/403
  quota mapping; відсутність download-методів; ключі не логуються; у CI —
  лише mock.

### Phase 14 — Release readiness (S)

- Повний тест-прогін на SQLite (fast) і реальній БД хоста; міграції
  upgrade/downgrade на копії хост-БД; smoke на реальному Soundage з
  feature flag; ручні сценарії: пошук за текстом, Spotify URL track/album/
  playlist, вибір/auto, direct URL, пауза/продовження/скасування/retry,
  restart посеред завантаження, дублікати, імпорт у Library, WS reconnect.
- Перевірка operational: логи без секретів, health провайдерів, disk/temp
  cleanup, quota cooldown; документація для адміністратора/користувача;
  відомі обмеження (Spotify Personal tier ≤6 users; SoundCloud/Bandcamp
  обмеження; без перекодування).
- **Exit:** усі критерії фаз закриті; відкритих критичних помилок немає;
  реальний HIC працює; відома/погоджена D-матриця; власник проєкту дає
  дозвіл на rollout. Rollback: `enabled=false` + відкликання ревізії
  застосунку без видалення користувацьких Library-даних.

## 3. Тестова стратегія: обов’язкові категорії та критерії

| Категорія | Мінімум | Файли/фази |
|---|---|---|
| Unit | config, FSM, retry, URL guard, normalizers, matching criteria/version, merge, paths | `tests/sounddl/unit/*`, P1/P5/P8 |
| Integration | search pipeline, provider errors, download Range, metadata round-trip, Library import, restart | `integration/*`, P3–P12 |
| API | усі маршрути/статуси/пагінація/помилки/ownership | `api/*`, P6/P9/P10/P11 |
| Provider | capability contract, mock HTTP, error/quota mapping, no download from YouTube/SoundCloud/Spotify | `providers/*`, P3/P4/P13 |
| Matching | золоті кейси + thresholds/margins + missing ISRC + versions | `unit/test_matching_*`, P5 |
| Download | range/ETag/416/200, pause/resume/cancel, corruption, disk errors | `integration/test_range_resume`, `test_download_direct`, P7/P9 |
| Queue | max 10 global, priority, leases, retries, crash/reclaim, outbox | `test_queue_*`, P2/P9 |
| Database | migrations, constraints, locks, history, outbox atomicity | `test_migrations`, `test_repositories`, P2 |
| WebSocket | 11 events, auth, replay/resync, slow client, owner isolation | `ws/*`, P11 |

**Заборонено:** CI-залежність від реальних Spotify/YouTube/SoundCloud;
реальні ключі в репозиторії; тести, що мовчки пропускаються при відсутності
мережі; порожні/always-green тести. Пропуск тесту дозволений лише з явним
маркером (наприклад, PostgreSQL-специфічний тест на SQLite) і другим запуском
у передбаченому CI.

## 4. Ризики та контроль

| Ризик | Вплив | Контроль |
|---|---|---|
| Хост Soundage відсутній | неможлива реальна інтеграція | Gate 0/D-1; не оголошувати production до HIC; тестовий хост не видавати за інтеграцію |
| Spotify змінює API/ліміти/tier | зламаний resolver; доступ | адаптер із мінімальним набором актуальних ендпоінтів, mock-контрактні тести, щорічна/передрелізна перевірка changelog; graceful `partial`/`auth_required` |
| Spotify Personal: власник Premium, ≤5 users, quota shared | обмеження продукту | D-3; явно показати обмеження; Business для публічного сервісу; квоту не обходити, `QUOTA_EXCEEDED` без retry |
| SoundCloud забороняє download; Bandcamp немає API | частина вимог ТЗ нездійсненна офіційно | D-4; capability matrix без download; Bandcamp лише за офіційного доступу; не робити scraping/yt-dlp |
| Втрата/дублювання задач при краху/кількох worker-ах | цілісність | lease/fencing/heartbeat, атомарні UPDATE, idempotent Library key, recovery tests, global lock |
| Невідомий діалект БД/несумісність з Python 3.14 | зупинка фази | підтвердити стек/HIC, CI-матриця 3.12–3.14, PostgreSQL-тести, SQLAlchemy portable types |
| Автоімпорт невідповідного треку | погана якість Library | консервативні thresholds + coverage + margin + flags, заборона auto при конфліктах, audio duration check, прозорі match subscores |
| SSRF/шкідливі файли/секрети | безпека | url_guard, pinned IP, ручні redirects, ліміти/MIME/FFprobe/decode, vault+redaction, security tests |
| Дублікати при падінні між Library commit і SoundDL commit | дублікати | `find_import(task_id)` + idempotent `import_audio` + `find_duplicate`; хост зобов’язаний не фіксувати частковий імпорт |
| Диск заповнений/завеликий файл | збій задач | перевірка вільного місця до/під час, ліміт байтів, cleanup, `insufficient_storage` без часткового імпорту |
| Надто широкий обсяг (усі провайдери одразу) | строки/ризики | ядро+Spotify+Direct спершу; YouTube/SoundCloud — Phase 13 gated; Bandcamp окремо |

## 5. Що вважається готовністю (Definition of Done) кожної фази

- Код фази відповідає затвердженим документам і не змінює контракт без
  оновлення docs + версії.
- Усі тести фази й попередніх фаз зелені в CI; немає `pass`/`NotImplemented`
  у методах, які мали бути реалізовані цією фазою.
- Нові залежності — лише погоджені D-2; жодних нових серверів/БД/бібліотек.
- Логи/помилки не містять секретів; ownership перевірено.
- Є тест на помилку/відновлення, а не лише «щасливий шлях».
- Оновлені за потреби приклади конфігурації/міграції; жоден наявний файл
  Soundage не зламаний.

## 6. Що потрібно від вас зараз

1. Погодити або відхилити рішення D-1…D-10 (особливо D-1 «де хост», D-3
   Spotify tier, D-4 обмеження SoundCloud/Bandcamp).
2. Надати доступ до реального Soundage/HIC або погодити створення хоста
   окремою фазою.
3. Дати дозвіл на Phase 1 (і лише потім — наступні фази; після кожної фази
   можна переглядати результати й коригувати).

До цього моменту жоден файл реалізації не створюється. Цей документ — лише
план; він не запускає роботи й не є дозволом на код.
