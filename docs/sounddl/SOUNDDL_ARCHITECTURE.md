# SoundDL — архітектура модуля Soundage

- Версія: 1.0 (Етап 2 — архітектурне проєктування), 2026-12-23
- Статус: **на затвердження**. Код не реалізовано; реалізація починається лише після дозволу замовника.
- Супутні документи: [Структура файлів](SOUNDDL_FILE_STRUCTURE.md) · [База даних](SOUNDDL_DATABASE.md) · [REST API та WebSocket](SOUNDDL_API.md) · [План реалізації](SOUNDDL_IMPLEMENTATION_PLAN.md) · [Звіт Етапу 1](STAGE1_COMPATIBILITY_REPORT.md)

## 0. Рамки та чесні припущення

Етап 1 встановив: у робочій теці немає жодного коду Soundage, ORM, міграцій,
конфігурації, роутера, WebSocket-інфраструктури чи Library. Тому цей документ
описує **цільову архітектуру інтеграції**, а не підтверджену сумісність із
наявним кодом.

- Усе, що SoundDL має отримати від Soundage, зведено до явного **Host
  Integration Contract (HIC)** (§3.4). Доки хоста немає, контракт реалізують
  лише тестові адаптери (FastAPI test app, SQLite/in-memory mock Library).
- «FastAPI/SQLAlchemy/Alembic» нижче — **рекомендований базовий стек**, якщо
  хост їх уже використовує або затвердить. Якщо Soundage побудований на іншому
  стеку, адаптери REST/WebSocket/БД мають використати його; предметна логіка
  SoundDL не залежить від цих бібліотек.
- Жодних нових серверів, БД, брокерів чи систем авторизації не створюється.
  Все працює в процесі Soundage (in-process модуль + фонові asyncio-задачі,
  запущені lifecycle-хуком хоста).
- Спостереження про зовнішні API перевірені 2026-12-23 на офіційних сторінках
  провайдерів (§2). Вони можуть змінитися; це враховує адаптери та
  передбачає актуалізацію перед релізом.

## 1. Сумісність і рішення про повторне використання

### 1.1. Що знайдено та що з цим робимо

| Потреба SoundDL | Стан у Soundage (Етап 1) | Архітектурне рішення |
|---|---|---|
| Точка входу, життєвий цикл | лише порожній `main.py` | Lightweight bootstrap-модуль, який реєструється з хоста; HIC |
| Маршрутизація / REST | відсутня | API-адаптер на роутері хоста (базово FastAPI `APIRouter`) |
| WebSocket + менеджер з’єднань | відсутній | власний WS-адаптер SoundDL на роутері хоста; події з DB outbox |
| БД, ORM, міграції | відсутні; у `.venv` лише `pip` | SQLAlchemy-моделі з префіксом `sounddl_` у metadata хоста, Alembic-міграції хоста |
| Конфігурація | відсутня | окремі `config/sounddl.ini` + `config/sounddl.providers.ini`; завантажувач власний |
| Авторизація | відсутня | лише dependency/порт хоста; власних користувачів/паролів/токенів не створюємо |
| Soundage Library | відсутня | `LibraryGateway` порт; хост виконує імпорт і володіє файлами/записами |
| Сховище бібліотеки | відсутнє | фінальні шляхи призначає хост; SoundDL володіє лише temp/staging |
| Логування, конфіг застосунку, тести | відсутні | власний логер-адаптер і тести; інтеграція з логером хоста після появи |
| Залежності | жодної сторонньої | перелік нових нижче; мінімально необхідний набір |

**Висновок:** підтверджених компонентів Soundage для повторного використання
немає. Усе предметне створюємо в `modules/sounddl/`; інтеграційні адаптери
(БД, Library, auth, router, конфіг хоста) — за контрактом HIC. Заборона
«не дублювати» означає: не створювати власного користувача, власну Library,
власний HTTP-сервер, власну БД. Як тільки реальний хост з’явиться, Stage 1
повторюється і замінює відповідні тестові адаптери на справжні.

### 1.2. Залежності

| Залежність | Тип | Для чого | Чому саме вона / що не додаємо |
|---|---|---|---|
| Python 3.12+ | runtime | мова | У `.venv` зараз 3.14.7. Сумісність усіх залежностей із 3.14 перевірити під час Phase 1; не знижувати версію без потреби. |
| `httpx` | нова runtime | async HTTP до Spotify, провайдерів, обкладинок, Direct URL | потрібні streaming, range, тайм-аути; не тягнемо `requests`/`aiohttp`/`spotipy`/`yt-dlp` |
| `pydantic` | нова runtime | DTO, валідація входів API, INI-конфігу, помилки | вказано в ТЗ; якщо FastAPI вже є — залежність уже присутня |
| `SQLAlchemy` ≥ 2.x | нова runtime (якщо немає в хості) | ORM-моделі, UoW | потрібна сумісна БД хоста; рекомендовано PostgreSQL, тести — SQLite |
| `alembic` | нова runtime/dev (якщо немає в хості) | міграції в спільній БД | не робимо власного `create_all` у production |
| `fastapi` | нова runtime (лише якщо хост не має роутера) | REST/WebSocket-адаптер | вимога ТЗ «if used by Soundage»; без власного сервера; `uvicorn` не додаємо |
| `mutagen` | нова runtime | читання/запис ID3, FLAC, MP4/M4A, Vorbis-тегів | вказано в ТЗ; єдина бібліотека тегування |
| `rapidfuzz` | нова runtime | Unicode-стійке fuzzy-порівняння назв/виконавців | якість і швидкість Track Matching; альтернатива — повільніший `difflib`; потребує погодження |
| `cryptography` | **умовно** runtime | локальний `FernetVault` для refresh-токенів, якщо хост не має secret store | якщо хост має Vault/SM — не додається |
| `pytest`, `pytest-asyncio`, `pytest-cov` | dev | тести | не потрапляють у production |
| `aiosqlite` / драйвер БД хоста | dev/як у хості | тестова SQLite або БД хоста | production-драйвер уже належить хосту |
| FFmpeg/FFprobe | системні бінарники | аналіз, перевірка декодування | вже є в системі (7.1.1); запуск без shell, тайм-аути; `ffprobe` обов’язковий, `ffmpeg` — лише перевірка цілісності |

Не додаємо: `spotipy` (власний тонкий клієнт дає контроль лімітів/кешу/помилок),
`yt-dlp` та подібні засоби (обхід платформних обмежень заборонено), Celery/Redis/
RabbitMQ (черга й outbox у БД хоста), `Pillow` (не декодуємо довільні зображення;
перевірка magic bytes + ліміт байтів), `pydub`/`librosa`/FFmpeg-обгортки (не
перекодовуємо і не аналізуємо звук власними алгоритмами).

### 1.3. Архітектурні принципи

1. **Модульний моноліт у процесі хоста.** Шість логічних шарів: Presentation
   (`api`, `ws`) → Application (`search`, `downloads`, `batches`, `queue`,
   `metadata`, `library`) → Domain/Core (`core`, `matching`) → Adapters
   (`spotify`, `providers.*`, `persistence`, `audio`, `artwork`, `storage`,
   `library.host_adapter`) → DB/host. Залежності напрямлені всередину; предметні
   сервіси не імпортують FastAPI чи SQLAlchemy безпосередньо, а працюють із
   репозиторіями/портами.
2. **Provider capabilities замість «товстого» інтерфейсу.** Жоден провайдер не
   зобов’язаний реалізовувати те, чого не вміє. Spotify не має `DownloadProvider`.
3. **DB — джерело істини; WS — лише повідомлення.** Будь-який стан можна
   відновити з БД; подія може загубитися/дублюватися, клієнт робить звірку
   через REST.
4. **Явні стани та переходи.** Статуси зберігаються, перевіряються умовними
   UPDATE і таблицею переходів; жодних «майже станів» у пам’яті.
5. **Відновлюваність.** Кожна довготривала операція має lease/heartbeat або
   ідемпотентний ключ; тимчасові файли й часткові завантаження переживають
   перезапуск.
6. **Безпека за замовчуванням.** SSRF-захист, TLS, ліміти розміру, заборона
   path traversal, шифрування/редакція секретів, найменші привілеї.
7. **Повага до платформ.** Лише офіційно дозволені API й лише дозволені
   сценарії; ніякого DRM, stream ripping, обходу обмежень чи недокументованого
   scraping.
8. **Прозорість matching.** Кожна оцінка має підкритерії, покриття, версію
   алгоритму та прапорці; «сира» й підсумкова оцінки зберігаються.

## 2. Зовнішні API: актуалізовані обмеження (перевірено 2026-12-23)

### 2.1. Spotify Web API

Офіційні джерела: [Authorization](https://developer.spotify.com/personal/documentation/web-api/concepts/authorization),
[Client Credentials Flow](https://developer.spotify.com/personal/documentation/web-api/concepts/client-credentials-flow),
[Access tiers](https://developer.spotify.com/personal/documentation/web-api/concepts/access-tiers),
[Quotas & Rate Limits (Personal)](https://developer.spotify.com/personal/documentation/web-api/concepts/rate-limits-personal),
[Changelog, February 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/february-2026),
[March 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/march-2026),
[July 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/july-2026),
[December 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/december-2026).

**Auth.** Client Credentials (server-to-server) дає app-токен лише для
публічних каталогових даних: пошук, трек, альбом, артист. Він не дає доступу до
приватних/користувацьких даних. Для playlist-ів користувача потрібен
Authorization Code (сервер із Client Secret) або Authorization Code з PKCE;
потрібні scopes беруться з офіційного списку (мінімально
`playlist-read-private` для приватних playlist-ів). Access token живе ~1 годину;
Client Credentials не має refresh token (новий токен береться тим самим
grant-ом); refresh token користувача може мати обмежений строк (для деяких
застосунків 6 місяців — див. Dashboard застосунку), `invalid_grant` при
refresh означає повторну згоду користувача, а не retry.

**Tier-обмеження (критично для продукту).** Новi застосунки стартують у
**Personal tier**: власник застосунку повинен мати Spotify Premium; застосунок
може використовувати власник і до **5 інших Spotify-користувачів**, доданих у
User Management; це персональний/некомерційний сценарій. Публічний
багатокористувацький продукт потребує **Business tier** (зареєстрований бізнес,
KYB-верифікація, схвалення). Для Soundage як персонального застосунку це може
бути прийнятно; для hosted-сервісу — ні. Це рішення власника продукту, а не
деталь реалізації. Ліміти та доступні поля/ендпоінти залежать від tier-у;
адаптер читає офіційну документацію того tier-у, що вказаний у Dashboard.

**Ендпоінти, на які спираємося (актуальні для обох tier-ів станом на дату):**
`GET /search`, `GET /tracks/{id}`, `GET /albums/{id}`, `GET /albums/{id}/tracks`,
`GET /artists/{id}`, `GET /artists/{id}/albums`, `GET /playlists/{id}`,
`GET /playlists/{id}/items`. Ми **не** покладаємося на видалені у Feb-2026
`/tracks`, `/albums`, `/artists` (кілька ID), `/artists/{id}/top-tracks`,
browse-ендпоінти та поля `popularity`/`followers`/`label`; частину з них у
Dec-2026 повернули лише в Personal, тому для переносимості їх не використовуємо.
`external_ids.isrc` на треках чинний (було відновлено в березні 2026).
`available_markets` і частина інших полів доступні не всюди — не є обов’язковими.
`linked_from` видалений — не залежимо. `GET /search` від лютого 2026 має
`limit` максимум **10** (default 5) — не просимо 20/50 «як раніше».
`GET /playlists/{id}/items` — ліміт 1…100 за сторінку; використовуємо
`limit/offset` або `next` за офіційною відповіддю. `GET /albums/{id}/tracks` —
пагінований, читаємо `next`/offset, не хардкодимо невідомий максимум.
Плейлисти: `tracks`-варіант видалено, поле `items`; доступність вмісту залежить
від видимості, авторизації й tier-у; не кожен публічний playlist гарантовано
читається app-токеном. Відсутні/недоступні (`null`) елементи та local tracks
пропускаємо з причиною, не вигадуємо метадані. `snapshot_id` зберігаємо як
версію плейлиста.

**Ліміти.** `429` із `error.reason = "QUOTA_EXCEEDED"` — це вичерпана квота:
**не робити автоматичних retry**, зачекати `Retry-After` (може бути довго) і
показати «тимчасово недоступно». `429` без `reason` — короткочасний rate limit:
читати `Retry-After`, виконати обмежену кількість спроб (3–5) із backoff.
Personal-квоти спільні на рівні developer account для всіх його застосунків;
endpoint-групи й точні ліміти не публікуються і змінюються. Тому: не робити
burst-запитів, кешувати (TTL), повторно використовувати токен, не обходити
ліміти. Один 429 не повинен валити весь батч.

**Аудіо.** Spotify не використовується як джерело аудіо; preview_url тощо не
завантажуємо. Обхід DRM/потоків заборонено.

### 2.2. YouTube Data API v3

Офіційна довідка: [search.list](https://developers.google.com/youtube/v3/docs/search/list) ·
[Quota Calculator](https://developers.google.com/youtube/data/determine_quota_cost).
YouTube Data API дає офіційний `search.list` (відео/канали/плейлисти, метадані
snippet) із квотою проєкту; квота обмежена й списується за виклики (див.
калькулятор). Це **лише SearchProvider** (за потреби й MetadataProvider для
своїх кандидатів). Офіційного API для завантаження аудіо немає; ми не
використовуємо `yt-dlp`, потокові URL, обхід підписів чи лімітів. Тому для
YouTube `download` capability відсутня. Пошук вимкнений за замовчуванням, доки
не заданий API key; запити кешуються й обмежуються квотою.

### 2.3. SoundCloud

Офіційні джерела: [API Guide](https://developers.soundcloud.com/docs) ·
[API Terms of Use, §Caching and Downloading](https://developers.soundcloud.com/docs/api/terms-of-use#caching) ·
[Public APIs policy](https://help.soundcloud.com/hc/en-us/articles/115003446727-SoundCloud-Public-APIs).
API: OAuth 2.1, PKCE для Authorization Code; Client Credentials для публічних
ресурсів (search, playback, resolve); токени ~1 год, refresh-токени одноразові
(rotating); потрібен зареєстрований застосунок із client_id/secret. Пошук
треків — офіційно підтримуваний. **Але API Terms прямо забороняють**
file-save/download/offline-зберігання будь-якого User Content через API,
навіть якщо Uploader дозволив завантаження на платформі. Тому:
`SoundCloudSearchProvider` — можливий (за наявності затвердженого доступу й
credentials, вимкнений за замовчуванням); **`DownloadProvider` для SoundCloud
не реалізується**. Вимога ТЗ про імпорт «якщо автор або платформа дозволяє»
суперечить чинним API Terms; для такого сценарію потрібна окрема письмова
домовленість із SoundCloud. Це рішення для погодження (D-3).

### 2.4. Bandcamp

Станом на дату в офіційних джерелах не знайдено публічного задокументованого
API пошуку Bandcamp. Недокументовані внутрішні JSON-ендпоінти та scraping HTML
не використовуємо (нестабільно й не є дозволеним офіційним API). Тому
`BandcampSearchProvider` не реалізується «наосліп»; після отримання
офіційного/партнерського доступу додається адаптер без зміни ядра.
Куплені/авторизовано завантажені файли можна імпортувати через:
(а) `direct_url` — лише якщо користувач має пряме HTTPS-посилання на сам
аудіофайл (без обходу авторизації Bandcamp); або (б) майбутній узгоджений
сценарій «завантажений користувачем файл». У цій архітектурі Bandcamp
залишається зарезервованим провайдером без capability до окремого рішення
(D-4).

### 2.5. Direct

`DirectUrlProvider` — це **не пошуковик і не metadata provider**, лише
`DownloadProvider` для явно переданого користувачем HTTP(S)-URL аудіофайлу.
Передбачається, що користувач має право на завантаження. Провайдер не шукає
трек і не «вгадує» права. Для нього діють усі правила §16: схеми лише
http/https, заборонені приватні/loopback/link-local адреси (SSRF), ручна
обробка redirects, TLS verify, ліміт розміру, MIME/format перевірка, Range.

## 3. Огляд архітектури

### 3.1. Компонентна діаграма

```mermaid
flowchart LR
    C[Клієнт / UI Soundage] -->|REST /api/v1/sounddl| API[api: routers + Pydantic schemas]
    C <-->|WS /ws/v1/sounddl| WS[ws: connection hub]
    API --> SEARCH[search: SearchService / runner]
    API --> DL[downloads: DownloadService / engine]
    API --> BATCH[batches: BatchService / processor]
    API --> PROV[providers: ProviderManager]
    API --> HIST[history queries]

    BATCH --> SEARCH
    SEARCH --> SPOT[spotify: Metadata Engine]
    SEARCH --> MATCH[matching engine]
    SEARCH --> PM[providers: registry + capabilities]
    SPOT --> PM
    PM --> YT[youtube SearchProvider]
    PM --> SC[soundcloud SearchProvider]
    PM --> DIRECT[direct DownloadProvider]
    SEARCH --> DB[(основна БД Soundage: sounddl_*)]
    DL --> QUEUE[queue: scheduler/worker, leases]
    QUEUE --> DL
    DL --> PM
    DL --> FETCH[downloads.fetcher / checkpoint]
    DL --> STORAGE[storage: staging, cleanup]
    DL --> AUDIO[audio: FFprobe/FFmpeg inspector]
    DL --> META[metadata.processor + artwork]
    DL --> LIB[library: importer / duplicate lookup]
    LIB --> HOSTLIB[(Soundage Library через HIC)]
    META --> STORAGE
    AUDIO --> STORAGE
    DB --> DISP[ws.dispatcher: outbox reader]
    DISP --> WS
    DB --> REC[queue recovery / batch resolver / orphan cleaner]
```

Стрілки — напрямок виклику/залежності. `SearchRunner`, `WorkerPool`,
`BatchProcessor`, `OutboxDispatcher`, `OrphanCleaner` — фонові корутини, що
стартують у `SoundDLRuntime.start()` (lifespan хоста), а не окремий сервіс.

### 3.2. Два потоки виконання

- **Запит-відповідь (REST):** авторизація хоста → Pydantic-валідація → сервіс
  → коротка транзакція БД → відповідь. Жодних мережевих викликів провайдерів
  у межах HTTP-запиту, крім читання з БД.
- **Фонові задачі:** `SearchRunner` виконує пошук, `WorkerPool` завантажує й
  обробляє, `BatchProcessor` резолвить колекції, `OutboxDispatcher` розсилає
  події, `OrphanCleaner` прибирає старі staging-файли. Усі вони використовують
  БД як чергу (lease). Це дозволяє кілька процесів хоста без Redis.

### 3.3. Dependency rule

`api` та `ws` не містять бізнес-логіки. `search`, `downloads`, `batches`,
`matching`, `metadata`, `storage`, `library.importer` не імпортують FastAPI,
Starlette чи Pydantic-схем HTTP. Вони отримують `SessionFactory`/UoW,
`UnitOfWork`-репозиторії, `Clock`, `ProviderManager`, `SecretStore`,
`LibraryGateway`. Інфраструктурні модули (`spotify`, `providers.*`,
`persistence`, `audio`, `artwork`, `storage`) залежать від core-типів, а не від
API. Циклів бути не повинно; `import-linter` або архітектурний тест перевіряє
напрямки імпорту (див. [структуру файлів](SOUNDDL_FILE_STRUCTURE.md)).

### 3.4. Host Integration Contract (HIC)

Це мінімум, який Soundage повинен надати для інтеграції. Конкретні назви
методів/модулів хоста фіксуються під час повторного Stage 1; тут — обов’язкова
семантика.

| Порт / відповідальність | Що має надати Soundage | Що робить SoundDL |
|---|---|---|
| `HostRouter` | FastAPI `APIRouter`/аналог і спосіб підключити router + WS route, префікс `/api/v1/sounddl`, `/ws/v1/sounddl` | формує власний роутер; не створює app/сервер/uvicorn |
| `HostAuth` | аутентифікація REST і WS; повертає `Principal {owner_id, scopes/roles}`; узгоджені 401/403 | застосовує dependency до всіх маршрутів, перевіряє ownership кожного ресурсу |
| `HostDatabase` | engine/SessionFactory, спільні SQLAlchemy `Base`/metadata, запуск ALEMBIC-міграцій | свої моделі, репозиторії, UoW; ніколи не створює другу БД/engine |
| `HostLifecycle` | startup/shutdown hook або вже наявний tasks manager | запускає/зупиняє `SoundDLRuntime`; реєструє лише один runtime на застосунок |
| `HostLibraryGateway` | пошук дублікатів, ідемпотентний імпорт аудіо в Library, повернення `library_track_id`/дубліката | викликає лише цей порт; не пише таблиці Library і не вигадує шляхи бібліотеки |
| `HostStoragePolicy` | (за наявності) політика шляхів/FS, права, ліміти, дисковий простір | пише тільки у свій `temporary_dir`; фінальний шлях визначає хост |
| `HostSecretStore` | get/put/delete секретів (Vault/OS/INІ-змінні) | зберігає/читає OAuth-токени через порт; не логує |
| `HostLogger` (необов’язково) | налаштовані логери | власні structured-логи з `redaction`; без токенів |
| `HostFeatureFlags` (необов’язково) | увімкнення/вимкнення модуля на рівні хоста | `[main] enabled=false` → модуль не реєструється |

**LibraryGateway — обов’язковий контракт (цільові операції):**

- `find_duplicate(owner_id, candidate)` → `DuplicateMatch | None` за SHA-256,
  Spotify/ISRC (якщо хост зберігає такі external IDs) та/або нормалізованим
  metadata-ключем; хост вирішує, що вважати дублікатом.
- `find_import(idempotency_key=task_id)` → `ImportResult | None` — перевірка,
  чи вже виконано імпорт (для відновлення після падіння між комітами).
- `import_audio(ImportRequest)` → `ImportResult {library_track_id, duplicate_of?,
  path?, metadata_written?}`; **ідемпотентний за `task_id`**, атомарний для
  хоста: копіює/переміщує аудіо в Library, створює запис Library, повертає
  ідентифікатор. Хост відповідає за остаточний формат тегів, прийнятний для
  його Library (погоджується окремою ADR після появи коду).
- Помилки: `DuplicateConflict`, `ImportFailed(retryable: bool)`,
  `UnsupportedByLibrary`; SoundDL не намагається обійти відмову.

Якщо хост не має Library API, Phase 3+ не можна завершити «як на продакшені»:
створення такого API в межах Soundage — перший крок інтеграції, а не привід
робити власну Library.

## 4. Канонічна доменна модель і потоки

### 4.1. Канонічні DTO (не ORM)

- `TrackMetadata`: `source`, `source_track_id`, `title`, `artists[] {id,name}`,
  `album {id,name,album_type,release_date,artists?}`, `duration_ms`, `isrc?`,
  `disc_number?`, `track_number?`, `track_total?`, `disc_total?`,
  `release_date?`, `genre?` (лише якщо є), `artwork {url,width,height}[]`,
  `explicit?`, `version_hints[]`, `external_url?`, `language?` (лише якщо
  провайдер чесно надав), `raw_hints?` (лише нормалізовані поля, не сирі
  відповіді API). Усі поля, крім `source`, `source_track_id`, `title` —
  optional; відсутність не вважається помилкою.
- `ProviderCandidate`: `provider_id`, `external_id`, `canonical_url?`,
  `TrackMetadata`-подібні поля + `availability`, `version_tags[]`,
  `provider_rank?`, `extra_metadata{}` (artwork, uploader, формат).
- `SelectionSnapshot`: provider, account? (без токенів), external_id, title,
  artists, album_name, duration_ms, isrc, version_tags, canonical_url, artifact
  hints (розмір/формат, якщо відомі). Для Direct — лише безпечні поля; сам URL
  з токеном лежить у `SecretStore` під `source_ref`.
- `AudioInspection`, `TagMergePlan`, `ImportRequest/Result` — див. §11–13.
- Ідентифікатори: UUIDv4/UUIDv7 з `uuid` (PK у БД); у API — рядки UUID.
  Ніяких послідовних int ID у публічному API.

### 4.2. Основний сценарій (один трек)

1. `GET /search` з `q` або Spotify URL/URI/ID → `InputClassifier` визначає
   `input_kind`; для ID потрібен явний `type`.
2. Створюється `SearchQuery(status=queued)`; `SearchRunner` бере її з черги.
3. Spotify Resolver отримує metadata (app-токен або user-токен для приватного
   playlist-у) → `Target` зі знімком.
4. `QueryBuilder` формує запити для кожного enabled `SearchProvider`.
5. `ProviderManager` паралельно (з лімітами) опитує провайдерів; результати
   зберігаються в `SearchResult` (дедуплікація).
6. `MatchingEngine` рахує оцінки для кожного target×candidate, зберігає
   `TrackMatch` із поясненням.
7. `GET /search/{id}` віддає статус; `/targets` і `/matches` — результати.
8. Користувач обирає `match_id` → `POST /downloads {source.type=match}` →
   `DownloadTask(queued)` + outbox `download.created`.
9. `WorkerPool` атомарно бере задачу → `downloading` → `started`; завантажує з
   Range-відновленням; періодично `download.progress`.
10. `validating` → Audio Inspector; `processing` → Metadata Processor +
    Artwork; `importing` → Library Importer; `completed` → WS + history.
11. Помилка → `failed` (або невидимий для термінального стану retry: подія
    `download.failed` з `final=false` і повернення в `queued` з
    `next_attempt_at`).

### 4.3. Альбом / Spotify-плейлист

`POST /downloads {source.type=spotify_album|spotify_playlist, auto_select}` →
`DownloadBatch(resolving)`. `BatchProcessor` резолвить колекцію, створює
pinned `SearchQuery` з усіма targets, зберігає впорядковані item-и (позиція
плейлиста, disc/track номери). Далі по кожному target — search/matching.
Auto-eligible матчі одразу створюють `DownloadTask(queued)`; решта item-ів
отримують `needs_selection` (або `no_match`). Batch може одночасно мати
активні завантаження й елементи, що чекають вибору; статус пакета — похідний
від них (див. §10.4). Користувач обирає матчі через
`POST /batches/{id}/items/{item_id}/select`; успішні задачі йдуть у ту саму
чергу з глобальним лімітом.

### 4.4. Запит за текстом

Spotify `search` по `track,album,playlist,artist` (ліміт ≤10 за офіційним
обмеженням; кілька сторінок лише до `default_limit`). Для знайдених треків
створюються targets і виконується агрегований пошук кандидатів. Альбоми,
плейлисти, артисти повертаються як `catalog`-підсумки для подальшого вибору
(клієнт може передати їх Spotify ID у `GET /search` або створити batch).
Артист не завантажується «цілком»: для нього повертаємо профіль і список
альбомів (сторінка); top-tracks не використовуємо (ендпоінт видалений).
Якщо Spotify-резолв не вдався — `failed`; якщо metadata є, а один із
search-провайдерів упав/таймаут — `partial`, решта результатів доступна.

## 5. Провайдери та capabilities

### 5.1. Контракти

Порти описані в `modules/sounddl/providers/contracts.py` (лише протоколи/типи,
без реалізацій). Кожен провайдер має незмінний `ProviderDescriptor`:
`id`, `display_name`, `capabilities: frozenset[Capability]`, `config_section`,
`requires_credentials`, `contract_version`. Реєстр будує `ProviderManager` з
явних реєстрацій; «магічного» сканування пакетів немає.

| Capability | Основна операція (семантика) | Повертає / зобов’язання |
|---|---|---|
| `SearchProvider` | `search(request, context) -> collection[ProviderCandidate]` (async) | `SearchRequest`: title, artists, album?, duration_ms?, isrc?, version_hints?, query variants, limit, locale/market; `context`: credential scope, timeouts, cancellation. Провайдер повертає лише те, що реально знайшов; не вигадує ID/тривалість. Помилки типізовані. Не виконує завантаження. |
| `MetadataProvider` | `fetch(ref, context) -> ProviderMetadata` / `search_catalog(...)` за наявності | Spotify-адаптер як `MetadataProvider`; провайдер може мати власні metadata-поля для своїх кандидатів. Обов’язково вказує походження й optional поля. |
| `DownloadProvider` | `prepare(selection, context) -> DownloadPlan`; `open(plan, byte_offset, validators, context) -> DownloadStream` | `DownloadPlan` — лише офіційно дозволене джерело; `DownloadStream` — async iterator байтів + content metadata (`content_length`, `content_type`, `etag`, `last_modified`, `range_supported`, `final_url`). Провайдер не пише у Library, не знає temp-шляхів. |

`context` ніколи не містить сирий токен у логах: це `CredentialHandle`/callback
від `AuthenticationManager`. `ProviderManager` надає адаптеру лише потрібні
scopes. Скасування — `asyncio.CancelledError`/тайм-аути; усі мережеві виклики
async.

### 5.2. Матриця можливостей (цільова, з урахуванням §2)

| Провайдер | Search | Metadata | Download | Статус у v1 |
|---|---|---|---|---|
| Spotify | каталог — усередині Spotify Metadata Engine (не як аудіо-кандидати) | **так, primary** | **ні** | обов’язковий Metadata Engine; за credentials |
| Direct URL | ні | ні (metadata з файлу/запиту) | так | обов’язковий; лише дозволений HTTP(S) аудіофайл |
| YouTube Data API v3 | так | ні (снипет для кандидата) | **ні** | опційний, вимкнений без API key |
| SoundCloud | так | ні | **ні** (заборона API Terms) | опційний SearchProvider, вимкнений за замовчуванням |
| Bandcamp | н/д (немає підтвердженого офіційного API) | ні | н/д | не реалізується без офіційного доступу; D-4 |

Spotify не реалізовує `DownloadProvider`; Direct не реалізовує `SearchProvider`.
Якщо провайдер не має capability, відповідний метод не існує (не stub із
`NotImplementedError`).

### 5.3. ProviderManager / Registry / Health

- **Registry** — статичний набір фабрик адаптерів. `ProviderManager` під час
  старту: валідовує provider-конфіг, створює лише ввімкнені адаптери, робить
  upsert `sounddl_providers` (capabilities/priority/enabled) з коду+конфігу.
  Якщо ввімкнений провайдер не має обов’язкових credentials — не падає весь
  модуль: статус `misconfigured`/`auth_required`, решта працює; старт хоста
  отримує явний warning. Невалідний конфіг = fail-fast для явно заданих значень.
- **Health:** статус зберігається в БД. `429` rate → `rate_limited` +
  `cooldown_until`; `QUOTA_EXCEEDED` → `quota_exhausted` + cooldown на
  `Retry-After`; 401/403 через авторизацію → `auth_required`; 5xx/мережа →
  `degraded` з тимчасовим cooldown/backoff. Успішний виклик → `healthy`.
  ProviderManager не робить live-запит у `/status` (статус із БД).
- **Паралельний пошук:** `asyncio.gather(return_exceptions=True)` з
  per-provider timeout із `[search].timeout` та окремим семафором
  конкурентності на провайдера (спільний на процес; глобальні ліміти
  провайдерів — у їхніх адаптерах). Один провайдер може мати власний
  `RateLimiter` (наприклад Spotify). Якщо `parallel_search=false` — послідовно
  за спаданням priority.
- **Динамічна реєстрація:** новий провайдер = окремий пакет +
  `ProviderDescriptor` + `register()` у composition root (`bootstrap`) + секція
  provider-конфігу + contract-тести. Ядро (`search`, `downloads`, `matching`,
  API) не змінюється. Адаптер не має права самостійно вигадувати нові типи
  подій або писати в чужі таблиці.

### 5.4. Формування запитів і дедуплікація

`QueryBuilder` створює для кожного target один або кілька запитів: основна
форма `"title" "primary artist"`, потім (якщо необхідно) варіанти без
feat./version-суфіксів; додаткові варіанти — лише обмежено, щоб не витрачати
квоту. Spotify metadata використовується як джерело цілі, а не як запит до
аудіо-пошуковика. Дедуплікація: нормалізований `external_id` у межах
провайдера; для провайдерів, що повертають кілька форматів одного запису,
`dedupe_key` формується зі стабільного ID запису (а не з URL із токеном).
Дублікати з різних провайдерів не зливаються в один результат: вони можуть
бути різними джерелами одного треку; matching оцінює кожного окремо.

## 6. Spotify Metadata Engine

### 6.1. Компоненти

| Компонент (файл) | Відповідальність |
|---|---|
| `spotify/url_parser.py` | Розпізнає Spotify URL/URI/ID; повертає `SpotifyRef(kind, id)` або типізовану помилку. |
| `spotify/auth.py` | `SpotifyAuthManager`: Client Credentials (app token) + Authorization Code (user tokens); refresh, scopes, single-flight, ротація, делегування у `SecretStore`; не пише токени в БД у відкритому вигляді. |
| `spotify/client.py` | Тонкий async-клієнт Web API: побудова URL, параметри, заголовки, тайм-аути, типізовані помилки, 401-refresh-once, дотримання 429/Retry-After; ніякої бізнес-логіки. |
| `spotify/rate_limit.py` | Локальний coordinator (TokenBucket/адаптивне гальмування) на credential scope; м’яке обмеження паралелізму; шанобливе ставлення до `Retry-After`. |
| `spotify/cache.py` | In-memory TTL+LRU кеш GET-відповідей (або порт спільного кешу хоста); ключ включає тип credential scope/акаунта, endpoint, параметри; без токенів; single-flight; негативний кеш короткий. |
| `spotify/normalizer.py` | Перетворює Spotify-об’єкти у `TrackMetadata`/collection DTO; відсутні поля → `None`; ніколи не вигадує ISRC/тривалість; вибирає artwork-варіанти. |
| `spotify/models.py` | Внутрішні Pydantic-моделі відповідей (лише потрібні поля) та DTO. |
| `spotify/errors.py` | `SpotifyError`-ієрархія: `Auth`, `AccessDenied`, `NotFound`, `RateLimited`, `QuotaExceeded`, `Unavailable`, `InvalidResponse`, `Network`. |
| `spotify/resolvers/tracks.py` | `TrackResolver`: `GET /tracks/{id}`. |
| `spotify/resolvers/albums.py` | `AlbumResolver`: album + усі сторінки `/albums/{id}/tracks`; порядок disc/track. |
| `spotify/resolvers/artists.py` | `ArtistResolver`: профіль, genres/зображення (якщо повернуті), список альбомів (пагіновано). |
| `spotify/resolvers/playlists.py` | `PlaylistResolver`: metadata + усі сторінки `/playlists/{id}/items`; `snapshot_id`; пропуск null/local; причина в warnings. |
| `spotify/provider.py` | Адаптер `MetadataProvider` (і catalog search для Search Engine); не має `DownloadProvider`. |

### 6.2. Вхідні формати

Приймаємо: `https://open.spotify.com/{track|album|playlist|artist}/{id}` (у
т.ч. `/intl-xx/`), `spotify:{type}:{id}`, сирий 22-символьний base62 ID лише
з явним `type` у запиті. Query `?si=...` відкидається, не зберігається і не
логується. Не приймаємо довільні `spotify.com`-піддомени/текст із посиланням;
не робимо HTTP-запит для «розкриття» short link. Невідомий type/ID → 400
`invalid_spotify_ref`. `type=artist`: підтримуємо metadata/огляд, не є
download-ціллю.

### 6.3. Автентифікація

- **App-only (типово):** Client Credentials із секретами з provider-конфігу
  (через env/vault). Токен кешується до ~expires_in − 60 с; при 401 — один
  forced refresh і одноразовий повтор запиту; якщо знову 401 — `auth_required`.
  Один потік оновлює токен (asyncio lock + повторне читання).
- **User OAuth (опційно, для приватних/користувацьких playlist-ів):**
  Authorization Code (серверний, Client Secret) — основний; PKCE — якщо
  застосунок не може зберігати secret (у нашому сервері зберігає). `state`
  проти CSRF, перевірка при callback, запит мінімальних scopes
  (`playlist-read-private`; не запитувати зайві `user-read-email` тощо).
  Refresh token зберігається у `SecretStore` як `ProviderAccount.secret_ref`;
  access token — тимчасово в пам’яті/кеші. При `invalid_grant` або закінченні
  refresh token — `reauth_required`, без повторів. Якщо interactive OAuth не
  ввімкнено в конфігурації, приватні playlist-и дають 403/`auth_required` з
  поясненням; публічний каталог працює через app token.
- Усі секрети — `SecretStr`, маскуються у логах; provider-конфіг не є
  загальною INI і не потрапляє в git у вигляді справжніх значень.

### 6.4. Кеш, ліміти та помилки

- TTL кешу — `spotify.cache_ttl` (типово 300 с, узгоджено з `[search].cache_ttl`).
  Спільний LRU з обмеженням елементів; ключ містить account/credential scope.
  Приватні дані одного користувача не віддаються іншому. Кешуємо лише
  GET-відповіді, не токени; не зберігаємо повні сирі відповіді в БД.
- HTTP-клієнт: connection pool, `connect/read` тайм-аути з provider-конфігу;
  user-agent `SoundDL/<version>`; Accept JSON. 429/5xx — обробка за §2.1;
  мережеві тайм-аути/обриви — обмежені retry з експоненційним backoff (лише
  ідемпотентні GET). Ніколи не retry `QUOTA_EXCEEDED` автоматично.
- Помилки нормалізуються в коди для API/логів без тіла чужої відповіді, URL із
  токенами чи заголовків Authorization. `error_code` стабільний; людський текст
  — окремо й українською/локалізовано на рівні API.

| Ситуація | Дія |
|---|---|
| 401 | один refresh/новий app token і одноразовий повтор; далі `auth_required` |
| 403 `insufficient_scope`/обмеження tier | не retry; `access_denied`/`reauth_required`; підказка про tier/scope |
| 404 / недоступний ресурс | `not_found`; часткові результати деградують у warnings для колекції |
| 429 без reason | читати `Retry-After`, backoff (3–5 спроб), provider `rate_limited`; не блокувати весь батч |
| 429 `QUOTA_EXCEEDED` | **без retry**; cooldown на `Retry-After`, `quota_exhausted`; чесне повідомлення |
| 5xx | обмежений backoff retry; далі `unavailable` |
| timeout/мережа | обмежений retry; далі `unavailable`; частковий результат |
| 2xx з неочікуваним JSON/полем | `invalid_response`; обов’язкові поля відсутні → помилка, optional → `None` |

## 7. Search Engine

### 7.1. Склад

`search/service.py` створює/валідує пошуковий запит, повертає кеш або ставить у
чергу; `search/runner.py` — фоновий виконавець із lease; `search/engine.py` —
оркестрація: Spotify resolve → query planning → parallel providers → normalize
→ persist → matching; `search/query_builder.py` — варіанти запитів;
`search/dedupe.py` — dedupe/canonicalization; `search/cache.py` — ключі кешу;
`search/models.py` — статуси, `SearchOutcome`, warnings. Доступ до БД — через
репозиторії в `persistence/repositories.py`, а не окремий repository у `search`.

### 7.2. Життєвий цикл пошуку

`queued → running → completed | partial | failed`; `expired` — TTL-прибирання.
Claim з `lease_owner/lease_expires_at` через спільний lock; після падіння
процесу прострочений `running` повертається в `queued` і перезапускається
ідемпотентно (upsert за unique-ключами; оцінки перераховуються для target-ів,
що не завершені). Один пошук може мати кілька target-ів; `match_status`
оновлюється по мірі обробки, тож клієнт бачить проміжний прогрес через
`GET /search/{id}`. `completed` = усі стадії успішні (навіть якщо матчів 0);
`partial` = metadata є, але >=1 провайдер/частина колекції впала з помилкою
або таймаутом; `failed` = не вдалося отримати/розібрати цільові metadata або
внутрішня фатальна помилка. Помилки провайдерів не перетворюються на
«0 результатів»: warning із кодом і `partial`.

Кеш: ключ з owner_id + input_hash + canonical options + fingerprint
зареєстрованих провайдерів/їхніх налаштувань. Віддається лише свіжий
`completed` результат того самого owner. `refresh=true` йде повз кеш;
паралельні ідентичні запити можуть coalesce-уватися (один running query).
TTL: `search.cache_ttl`; 0 = вимкнено. `pinned` для batch — без TTL до кінця
пакета. `expires_at` для непінованого пошуку встановлюється при створенні
(`created_at + cache_ttl`) і оновлюється після завершення; `pinned=true`
робить його `NULL`. `default_limit` (1…50, default 20) — максимальна кількість кандидатів
на target у відповіді/провайдерському запиті; Spotify catalog page-size
обмежений офіційним максимумом (≤10) і пагінується до цієї межі.

### 7.3. Паралельність і деградація

- `search.max_concurrent` (типово 2) — кількість пошукових запитів, що
  одночасно виконуються; окремо від download-черги.
- Усередині одного запиту провайдери опитуються паралельно (якщо
  `parallel_search`), кожен з тайм-аутом `search.timeout`.
- Провайдер із `health=quota_exhausted`/`auth_required`/вимкнений пропускається
  з warning (не чекаємо тайм-аут).
- Результати дедуплікуються за `dedupe_key`; провайдерський rank зберігається
  для трасування, але глобальний порядок визначає matching/ranking.
- Квоту не витрачаємо на всі `default_limit` запити одразу: спершу один
  основний варіант запиту; додаткові — лише якщо мало кандидатів і budget
  провайдера дозволяє. Для YouTube/SoundCloud кеш обов’язковий.

## 8. Track Matching Engine

### 8.1. Пайплайн

`Normalizer` → `VersionAnalyzer` → `CriterionScorer` (ISRC, title, artist,
duration, album) → `WeightedAggregator` → `VersionPolicy` → `VerdictPolicy` →
`Ranker` → `Explain`.

Вхід: `TrackMetadata target` (Spotify), `ProviderCandidate` (нормалізований).
Вихід: `MatchEvaluation` з `base_score`, `total_score`, `coverage`,
`subscores`, `version_relation`, `flags`, `verdict`, `algorithm_version`.
Оцінки детерміновані для тих самих вхідних даних/конфігу (жодних
випадковостей); кешуємо за хешем нормалізованих ознак у межах запиту.

### 8.2. Нормалізація

- Unicode NFKC, обрізання, згортання пробілів/пунктуації, `casefold()`;
  лапки/тире уніфікуються; діакритика знімається для порівняння з
  збереженням оригіналу для запису в теги. Транслітерацію не «вгадуємо» як
  єдину істину; кирилиця/латиниця порівнюються в межах наявних рядків.
- Назва: виділяємо базову назву (без `feat.`/`ft.`/`with` у дужках і без
  version-суфіксів) і окремий список версійних маркерів; `(Official Video)`,
  `[Audio]`, `- Single` не робимо версією (це маркетингові суфікси, які
  знімаються нормалізатором як шум). `feat.` входить у множину виконавців, а
  не в назву.
- Виконавці: множина нормалізованих імен; порівнюємо кожного target-виконавця
  з найкращим кандидатом, не караємо за додаткових featured-виконавців;
  порядок/роздільники `, & x feat.` нормалізуються. Порожній список → критерій
  N/A.
- Альбом: нормалізована назва (без `(Deluxe Edition)` тощо як окремої
  версійної ознаки; дужкові reissue-маркери не роблять трек іншим).
- Тривалість: порівнюємо `duration_ms`; якщо в кандидата немає — N/A.
- ISRC: uppercase, прибрати дефіси/пробіли; валідний формат (12 символів,
  структура ISO 3901) — інакше N/A. Відсутність не штрафуємо.
- Інші ознаки: explicit, рік/release_date, track/disc number (лише для
  контексту альбому), мова/скрипт (якщо є), бітрейт/формат (як tie-breaker
  якості, не впливає на «відповідність»). Жодних висновків про мову за
  випадковим набором літер; мова — лише явне поле провайдера.

### 8.3. Критерії та формула

Початкові ваги (сума 100): ISRC 40, назва 20, виконавець 20, тривалість 15,
альбом 5 — усі в `[matching]` і можуть бути змінені. Для кожного критерію
`raw_i ∈ [0,1]` або N/A:

| Критерій | `raw=1` | `raw=0` / проміжок | N/A коли |
|---|---|---|---|
| ISRC (0.40) | обидва валідні й рівні | обидва валідні й різні → 0 (`isrc_mismatch`) | хоч один відсутній/невалідний |
| Назва (0.20) | нормалізовані базові назви збігаються | `rapidfuzz` ratio нормалізованих рядків; додатково береться максимум із ratio та token-set зважання, обмежений 1.0 | назва відсутня в кандидата |
| Виконавець (0.20) | усі target-виконавці точно/майже точно знайдені | середнє best-match ratio по target-виконавцях; штраф за «зовсім інших» лише через naturally низький raw | у кандидата немає виконавця |
| Тривалість (0.15) | `delta ≤ duration_free_ms` (1500 мс) | лінійно спадає до 0 на `duration_tolerance_ms` (10 000 мс); понад — 0 | тривалість відсутня в будь-кого |
| Альбом (0.05) | нормалізовані назви збігаються/дуже близькі | ratio рядків; якщо обидві присутні й різні альбоми (інші видання) — низький бал, не N/A | альбом відсутній у кандидата (сінгл/провайдер не дав) |

```
applicable = критерії з raw != N/A
coverage   = sum(weight_i для applicable) / sum(all weights)      # 0..1
base_score = sum(weight_i * raw_i для applicable) / sum(weight_i для applicable)
```

Тобто відсутні поля не дають ані бонусу, ані автоматичного штрафу, але
зменшують `coverage`. Це навмисно: без ISRC/тривалості не можна отримати
впевненість лише з назвою. Ваги не обов’язково дорівнюють 100; ділиться на
фактичну суму. `subscores` зберігає `raw`, `applicable`, `weight`, `points`.

### 8.4. Версії

Класи: `original`, `live`, `remix`, `remastered`, `acoustic`, `instrumental`,
`cover`, `extended`; додатково прапор `other_derivative` (наприклад nightcore,
slowed, sped up, 8D, karaoke, preview/snippet) — не входить у вісім класів, але
робить кандидата підозрілим. Класифікація — з нормалізованих version-маркерів
у назві та явних полів провайдера; лексикон (англійські/поширені українські
маркери) — у `matching/version_tags.py`, версія лексикону в
`algorithm_version`. «Original» = жодного іншого відомого маркера; це
припущення, а не доказ (flag `version_inferred` не блокує auto сам по собі).
Маркери `remaster(s|ed)` розпізнаються окремо; рік у дужках біля remaster не
вважаємо іншою версією.

| Target \ Candidate | original | remastered | live/remix/cover/acoustic/instrumental/extended | other_derivative |
|---|---|---|---|---|
| original | same | `remaster_compatible` (penalty, flag) | **incompatible** | suspicious |
| remastered | `remaster_compatible` | same | **incompatible** | suspicious |
| live/remix/… | **incompatible** | incompatible (якщо в candidate інший клас) | same → same; різні класи → **incompatible** | suspicious |
| невідомо/кілька класів | порівнюємо множини; зайвий клас → incompatible, відсутній → incompatible | | | |

Правила: однакові множини → `same` (raw-штрафу немає). Різниця лише
`original ↔ remastered` → `remaster_compatible`, штраф
`remaster_penalty` (0.03) до `total_score`, `flags += remastered_variant`, не
блокує auto, якщо інші умови виконані. Будь-яка інша розбіжність класів
(включно з target=original проти live/remix/cover/…) → `incompatible`,
`total_score = min(total_score, version_conflict_cap=0.49)`, `flags +=
version_conflict`; такий матч ніколи не auto. Якщо обидві сторони мають кілька
класів (наприклад «Live Remastered») — порівнюємо множини без `original`.
`other_derivative` → `flags += derivative_variant`, verdict не вище
`needs_confirmation`, score не вище `version_conflict_cap`.

### 8.5. Підозрілі результати (flags)

- `isrc_mismatch` — обидва ISRC є, але різні (сильний конфлікт; auto заборонено).
- `duration_mismatch` — тривалість є в обох, але `delta >
  matching.suspicious_duration_delta_ms` (15 000 мс) → підозра; `raw=0` за
  критерієм.
- `short_duration` / `preview_like` — тривалість < `min_track_duration_ms`
  (30 000 мс), або назва/метадані містять `preview`, `snippet`, `sample`, `teaser`.
- `explicit_conflict` — explicit-прапорці явно різні (підозра, не auto).
- `album_conflict` — обидва альбоми задані й не схожі (не блокує auto, але
  знижує бал; див. критерій).
- `remastered_variant`, `version_conflict`, `derivative_variant`,
  `isrc_unavailable`, `duration_unavailable`, `artist_missing`,
  `metadata_incomplete`, `user_selected_weak` (явний вибір слабкого матчу —
  фіксується, не блокує, бо це вибір користувача).
- `explicit` невідомий не штрафується.

### 8.6. Пороги, verdict і автовибір

Типові значення (усі конфігуровані в `[matching]`):

| Параметр | Default | Сенс |
|---|---:|---|
| `auto_select_score` | 0.92 | мінімальний `total_score` для auto |
| `auto_select_coverage` | 0.60 | мінімальне покриття ваг (доказова база) |
| `auto_select_margin` | 0.08 | відрив top від другого auto-претендента |
| `review_score` | 0.65 | нижня межа `needs_confirmation` |
| `weak_score` | 0.45 | нижня межа `weak`; нижче — `rejected` |
| `duration_free_ms` | 1500 | без штрафу до цієї дельти |
| `duration_tolerance_ms` | 10000 | далі score → 0 |
| `remaster_penalty` | 0.03 | штраф за remaster-варіант |
| `version_conflict_cap` | 0.49 | стеля для несумісної версії |
| `min_track_duration_ms` | 30000 | підозра на preview |
| `suspicious_duration_delta_ms` | 15000 | підозра на інший запис |
| `duration_delta_hard_fail_ms` | 15000 | фактична тривалість після Audio Inspector не приймається, якщо більша за цю дельту |

Алгоритм verdict для кандидата:
`rejected` якщо `total_score < weak_score`; інакше `needs_confirmation`, якщо
`total_score < review_score` або є будь-який блокуючий flag; `auto_eligible` —
якщо `total_score ≥ auto_select_score`, `coverage ≥ auto_select_coverage`, немає
блокуючих flags (`version_conflict`, `isrc_mismatch`, `derivative_variant`,
`preview_like`, `short_duration`, `explicit_conflict`, `duration_mismatch`,
`duration_delta_hard_fail`…), `availability` не `unavailable`. `weak` — нижче
`review_score` але ≥ `weak_score`; такі не показуються за замовчуванням як
рекомендації, але доступні для перегляду.

**Автоматичний вибір** (для запиту з `auto_select=true`, зокрема batch):
- Для кожного target беремо кандидатів із `auto_eligible`, відсортованих за
  `(total_score, coverage, quality_tiebreak, provider_priority)`.
- Створюємо задачу лише якщо є рівно один «безпечний» лідер: його
  `total_score ≥ auto_select_score`, а відрив від наступного auto-претендента
  ≥ `auto_select_margin` (або наступного немає). Якщо два матчі однаково
  сильні — жодного auto: `needs_selection`.
- Немає auto-eligible → item `needs_selection` (якщо є `review`/`weak`) або
  `no_match` (усі rejected). Ніколи не вибираємо випадковий/найдешевший
  результат.
- **Завжди потрібне підтвердження користувача:** будь-яка невпевненість
  (score/coverage/невідомість версії, конфлікт, preview), відсутність
  унікального лідера, явний вибір `weak`, а також випадки, коли провайдер не
  підтверджує доступність. Користувач може примусово вибрати будь-який
  не-rejected матч зі свого пошуку; це фіксується `user_selected_weak`.
- Перед створенням auto-задачі повторно перевіряється `availability`; після
  Audio Inspector фактична тривалість перевіряється проти target
  (`duration_delta_hard_fail_ms`). Розбіжність → `failed` з
  `audio_duration_mismatch`, не автоімпорт.

Ranking: для кожного target — порядок за `total_score DESC`, далі `coverage
DESC`, якість (кращий бітрейт/формат як tie-breaker), пріоритет провайдера.
`rank` зберігається; `TrackMatch` незмінний після оцінки (перерахунок —
нова транзакція з тим самим algorithm_version/weights snapshot).

## 9. Download Engine, черга, стани та відновлення

### 9.1. Склад

| Компонент | Відповідальність |
|---|---|
| `downloads/service.py` | Команди API: створити задачу з матчу/URL, pause/resume/cancel/retry, soft-delete; перевірка ownership/стану; запис у БД. Не виконує HTTP-завантаження. |
| `downloads/states.py` | Перелік станів, таблиця переходів, дозволені дії, мапінг на події outbox. Єдине місце, де описано FSM. |
| `downloads/engine.py` | Виконує одну задачу: послідовно `downloading → validating → processing → importing → completed`, перевіряє flags паузи/скасування між етапами; використовує fetcher, inspector, metadata processor, importer. |
| `downloads/fetcher.py` | HTTP(S) streaming, Range/If-Range, перевірка `Content-Range`, запис у staging, контроль ліміту, хешування, частковий checkpoint. Провайдер-специфічні плани отримує через `ProviderManager`. |
| `downloads/retry.py` | Класифікація помилок (`RetryDecision`: retryable, delay, reset_partial, code, safe_message), backoff з jitter, читання Retry-After. |
| `downloads/checkpoint.py` | Атомарні оновлення прогресу/валідаторів із fencing (`lease_token`), тротлінг прогресу, звірка фактичного розміру staging-файлу з БД. |
| `downloads/models.py`, `errors.py` | DTO, `DownloadPlan`, `DownloadStream`, `DownloadError`-ієрархія. |
| `queue/manager.py` | Claim/передача вільних слотів, глобальний ліміт, вибір за priority/next_attempt_at, оренди, лічильники. |
| `queue/worker.py` | `WorkerPool` — набір asyncio-корутин; отримує claim-нуті задачі, запускає `DownloadEngine`, heartbeat, обробляє скасування/зупинку. |
| `queue/lease.py` | Видача/продовження/перевірка fencing-токена; heartbeat-політика. |
| `queue/recovery.py` | Повернення прострочених оренд у роботу, обробка `pause_requested_at`/`cancel_requested_at`, узгодження temp-файлів; викликається на старті та періодично. |

### 9.2. Стани

| Стан | Значення | Оренда | Дозволені виходи |
|---|---|---|---|
| `queued` | Готова або чекає retry (`next_attempt_at`). У `paused` не входить. | немає | `downloading`, `paused` (якщо queued), `cancelled` |
| `downloading` | Активне завантаження або докачування Range. | так | `paused`, `validating`, `queued` (retry), `failed`, `cancelled` |
| `paused` | Користувач поставив на паузу; checkpoint збережено, слот звільнено. | немає | `queued` (resume), `cancelled` |
| `validating` | Перевірка цілісності/формату/тривалості. | так | `processing`, `queued` (retry з нуля), `failed`, `cancelled` |
| `processing` | Запис тегів і обкладинки у staging-копію. | так | `importing`, `failed`, `cancelled` |
| `importing` | Виклик Library Gateway (ідемпотентний). | так | `completed`, `failed` |
| `completed` | Термінально: файл імпортовано **або** свідомо пропущено як дублікат (`import_outcome`). | немає | — |
| `failed` | Термінально: вичерпано спроби або невідновна помилка. | немає | `queued` лише через ручний retry |
| `cancelled` | Термінально: скасовано. | немає | — |

Активні стани (`downloading`, `validating`, `processing`, `importing`) завжди
мають `lease_token`/`lease_expires_at`; термінальні та `queued`/`paused` — ні.
`pause_requested_at`/`cancel_requested_at` не додають нових статусів: запит
фіксується прапорцем і обробляється worker-ом або recovery. Це уникає станів
«pause_cancelled_retrying» і дає просту перевірку авторитетного статусу.

### 9.3. Таблиця переходів

| З → До | Тригер / умова | Побічні дії та подія |
|---|---|---|
| — → `queued` | `POST /downloads` валідний | `row_version=1`, outbox `download.created` |
| `queued` → `downloading` | claim; `next_attempt_at ≤ now()`; слот вільний | `attempt_count += 1`; lease; `started` |
| `queued` → `paused` | `pause` для queued | `pause_requested_at` не потрібен; подія `download.paused` |
| `paused` → `queued` | `resume` | очистити pause-прапорці; подія `download.resumed` (`reason=user_resume`) |
| `downloading` → `paused` | worker побачив `pause_requested_at` і зберіг checkpoint | закрити потік, записати bytes/validators, lease=NULL, event `paused` |
| `downloading` → `validating` | отримано повний файл; size/hash збігаються з очікуваними; lease ще дійсна | перехід у тій самій транзакції; event `validating` |
| `downloading` → `queued` | retryable помилка, `attempt_count < max_attempts` | `next_attempt_at=now+delay`, lease=NULL; event `download.failed` (`final=false`, `will_retry=true`, `state="queued"`) |
| `downloading` → `failed` | permanent або `attempt_count ≥ max_attempts` | очистити lease, history( failed ), event `download.failed` (`final=true`) |
| `downloading` → `cancelled` | отримано `cancel_requested_at` | закрити потік, cleanup за `cleanup_on_cancel`, history, event `cancelled` |
| `validating` → `processing` | успішна перевірка | зберегти `audio_info`; event `processing` |
| `validating` → `queued` | пошкодження/розбіжність хешу/тривалості, ще є спроби | скинути partial (bytes=0, validators=null), видалити staging; event `failed` non-final |
| `validating` → `failed` | невідновна розбіжність (напр. формат не підтримується) або спроби вичерпано | history, event final `failed` |
| `validating` → `cancelled` | cancel-прапорець на межі перевірки | cleanup/history/event |
| `processing` → `importing` | теги й artwork оброблено; `final_sha256` записано | event `importing` |
| `processing` → `failed` | помилка запису тегів/артефакту | history, event final `failed`; ручний retry можливий |
| `processing` → `cancelled` | cancel-прапорець до початку імпорту | cleanup/history/event |
| `importing` → `completed` | імпорт успішний або `skipped_duplicate` | записати `library_track_id`/`import_outcome`, history, event `completed`; cleanup_on_success |
| `importing` → `failed` | `ImportFailed` (після idempotent-перевірки) | history, event final `failed` |
| `failed` → `queued` | `POST /downloads/{id}/retry` | скинути помилку, `attempt_count=0`, видалити старі staging-артефакти; event `download.resumed` (`reason=manual_retry`) |
| `paused`/`queued` → `cancelled` | `cancel` API | іммедіатний перехід; cleanup/history/event `cancelled` |
| `downloading`/`validating`/`processing` | `cancel` API | лише `cancel_requested_at=now()` (202); фактичний перехід — worker-ом |
| `importing` | `cancel` API | **409 `not_cancellable`**: імпорт уже може змінювати Library; скасувати його атомарно означало б ризикувати цілісністю |
| `paused` → `processing…` | неможливо | щоб продовжити — спершу `resume` у `queued` |

Дії, заборонені з поточного стану, повертають 409 (див. API-документ).
Ідемпотентні повторні `pause`/`resume`/`cancel` (уже в цільовому стані) — 200
без нової події. `DELETE` не є переходом FSM: лише soft-delete термінальної
задачі.

### 9.4. Черга, пріоритети, глобальний ліміт

- `queue.max_concurrent` — **глобальний** ліміт активних download-задач, 1…10.
  Один слот займають стани `downloading/validating/processing/importing` з
  чинною орендою. `paused` і `queued` слот не займають.
- Claim виконується в короткій транзакції під рядковим lock-ом
  `sounddl_queue_control`: підрахувати активні слоти → вибрати до N вільних
  задач (`queued` із `next_attempt_at ≤ now`, а також reclaim прострочених
  активних оренд) → видати новий `lease_token`, збільшити `attempt_count`,
  оновити стан/lease → outbox → commit. Запити `SELECT … FOR UPDATE SKIP
  LOCKED` використовуються там, де діалект це підтримує; логіка не залежить
  від конкретного діалекту. Це дає ліміт 10 на весь застосунок, навіть якщо
  запущено кілька процесів хоста.
- Порядок: якщо `priority_enabled=true` — `priority DESC`, далі
  `next_attempt_at/created_at ASC`, `id` як детермінований tie-break. Більше
  число `priority` (0…100, default 50) — раніше. Якщо `priority_enabled=false`
  — FIFO за `created_at`. Черга завжди перечитується з БД; у пам’яті лише
  кешуються wake-up сигнали.
- `next_attempt_at` — не «сон» процесу: просто фільтр eligible задач. Ніяких
  втрат черги при перезапуску.
- WorkerPool — `asyncio`-корутини в межах процесу хоста. Після старту
  `SoundDLRuntime.start()` виконує recovery, запускає scheduler-loop, що
  періодично добирає задачі до вільного ліміту; після створення задачі
  сервіс сигналить локальний event для негайного пробудження. Інші процеси
  побачать задачу на наступному poll-і (≤1 с).
- Heartbeat: окрема корутина кожного активного worker-а кожні
  `heartbeat_interval_seconds` (10 с) поновлює `lease_expires_at =
  now + lease_ttl_seconds` (45 с) умовним UPDATE за `lease_token`. Якщо
  UPDATE не оновив рядок, задача скасовується локально; старі записи не
  проходять fencing. Усі UPDATE прогресу/переходів мають
  `WHERE id=:id AND lease_token=:token AND status=:expected`.

### 9.5. Помилки, retry, backoff

`attempt_count` збільшується при кожному claim (включно з reclaim після
падіння). Максимум — `max_attempts` (з `queue.retry_attempts`, default 3).
Retryable-помилки повертають задачу в `queued` з `next_attempt_at = now +
min(retry_max_delay, retry_delay * retry_backoff^(attempt-1))` та jitter
±10 %; якщо є `Retry-After` — беремо його, але не вище `retry_max_delay` (для
довших очікувань лишаємо задачу в черзі). Це видимий невдалий attempt:
подія `download.failed` із `final=false`; потім буде новий `download.started`.
Після вичерпання — термінальний `failed` і history.

| Категорія | Приклади | Політика |
|---|---|---|
| Мережа/timeout | connect/read timeout, DNS тимч. збій, reset, TLS handshake timeout | retryable, backoff, Range-resume |
| HTTP 408/425/429 (rate limit)/500/502/503/504 | див. заголовки | retryable; `Retry-After`; 429 QUOTA_EXCEEDED — **без retry**, failed `quota_exceeded` |
| 401/403 через авторизацію | прострочений токен, відсутній доступ | provider adapter може один раз оновити токен; далі permanent `access_denied` |
| 404/410 | ресурс видалено/недоступний | permanent `source_unavailable` |
| 416 | Range не задоволено | якщо start == відомий total → фіналізувати; інакше один restart з нуля, далі failed |
| redirect на заборонену адресу/схему | SSRF policy | permanent `blocked_url` (ніколи не слідувати) |
| Content-Type/формат | не аудіо, непідтримуваний контейнер/кодек, відсутній audio stream | permanent `unsupported_format` |
| Розмір | `Content-Length`/фактичні байти > ліміту | permanent `file_too_large`, перервати |
| Диск | ENOSPC, немає місця, перевищено квоту temp | permanent `insufficient_storage`; коректно закрити файл, не імпортувати |
| Цілісність | hash mismatch, source changed (ETag), decode error, duration mismatch | reset partial і retryable з нуля (якщо спроби лишились); інакше failed з `content_corrupt`/`duration_mismatch` |
| Обробка тегів | mutagen error, read-only FS | failed `metadata_write_failed`; не імпортувати частково змінений файл |
| Library | conflict/ImportFailed | failed `library_import_failed` або `duplicate` outcome; idempotency перевіряється до повтору |
| Скасування | CancelledError | не рахувати як помилку; перехід `cancelled` після cleanup |

`safe_message` для API/логу очищається від URL query/token, Authorization,
шляхів до чужих файлів; повний traceback — лише в лог із redaction.

### 9.6. Fetcher: Range, checkpoints, цілісність

1. `DownloadProvider.prepare(selection, context)` повертає `DownloadPlan`:
   дозволений URL/заголовки (без логування), очікувані розмір/тип, чи
   підтримується Range. Для Direct — `UrlGuard` перевіряє кожен URL/redirect
   (§16). Підписаний URL не пишеться в логи/БД; для Direct із чутливими
   query-параметрами він лежить у `SecretStore` (`source_ref`).
2. Перед стартом: перевірити дисковий простір (`min_free_space_mb` + очікуваний
   розмір), перевірити `temp_path` у межах `temporary_dir`, відкрити файл у
   `rb+` або створити з режимом 0600. Після reclaim звірити `stat.size` із
   `downloaded_bytes`: більший хвіст обрізати до checkpoint, менший — брати
   start з фактичного безпечного мінімуму або почати з нуля. БД — джерело
   істини, файл — похідний.
3. Якщо `download.resume` і `download.http_range` увімкнені та
   `downloaded_bytes > 0` й `resumable != false`: надіслати
   `Range: bytes=<offset>-` та `If-Range: <etag|last-modified>` (якщо є).
   Очікувати `206 Partial Content` із `Content-Range: bytes start-end/total`,
   де `start == offset`; `Content-Range` перевіряється повністю. `200 OK`
   означає, що сервер не підтримав Range/валідатор змінився: **обрізати файл
   до 0**, почати з нуля, оновити validators. `416`: якщо offset дорівнює
   відомій повній довжині — завершити; інакше один restart з нуля.
   `206` із невідповідним start/end/total → протокольна помилка (не
   дописувати в чужий файл).
4. Писати chunk-ами (`chunk_size_kb`); `Accept-Encoding: identity`; не вірити
   `Content-Length` як єдиному джерелу ліміту — рахувати фактичні байти.
   `total_bytes` беремо з валідного Content-Range/Length, якщо є. Після
   запису chunk — flush/оновлення `downloaded_bytes` у пам’яті; у БД
   checkpoint і outbox `download.progress` не частіше
   `progress_emit_interval_ms` (щоб не робити тисяч транзакцій), але
   **перед** переходом у `validating`/паузою/терміналом — обов’язково.
   `progress` містить `downloaded_bytes`, `total_bytes`, `percent` (nullable),
   `bytes_per_second`, `eta_seconds` (лише якщо можна чесно оцінити).
5. Після завершення: перевірити очікуваний розмір (якщо відомий), обчислити
   SHA-256 потоку (hash оновлюється по мірі запису; для resume доцільно
   перерахувати повний файл на диску — узгодити з продуктивністю). Записати
   `source_sha256`, перейти в `validating`. Невідповідність → retry з нуля за
   таблицею помилок.
6. Скасування/пауза переривають потік кооперативно; дані, записані між
   checkpoint-ами, звіряються з `stat.size` при наступному старті. На
   Windows/Linux відкриті файли закриваються в `finally`; temp не потрапляє в
   Library.

### 9.7. Відновлення після перезапуску / краху

Recovery запускається при `SoundDLRuntime.start()` і періодично (кожен
scheduler-цикл) для прострочених оренд:

- `paused`/`queued` не мають оренд — їх просто підхоплює звичайний scheduler.
- **downloading із простроченою орендою:** новий worker бере новий lease,
  збільшує attempt_count. Якщо `pause_requested_at`/`cancel_requested_at`
  стоять — спочатку перехід у `paused`/`cancelled` без нових байт. Інакше
  Range-resume з checkpoint; якщо staging відсутній/пошкоджений — з нуля.
- **validating/processing:** новий worker повторює перевірку/обробку з
  наявних staging-копій. Запис тегів відбувається в окрему working-копію й
  атомарно підміняє її, тому повтор не пошкоджує джерело. Якщо файл
  відсутній — задача перевідкривається з нуля (в межах спроб) або failed.
- **importing:** перед повтором обов’язково
  `LibraryGateway.find_import(idempotency_key=task_id)`. Знайдено — завершити
  `completed` без повторного імпорту; не знайдено — повторити ідемпотентний
  виклик. Це закриває race «імпорт відбувся, процес упав до commit».
- **Термінальні** стани не змінюються. `pause/cancel`, що надійшли під час
  падіння, зберігаються в прапорцях і застосовуються до відновлення.
- Після вичерпання `max_attempts` при reclaim — `failed` із `retry_exhausted`
  (щоб «вічний» збій не крутив задачу нескінченно).
- Graceful shutdown: перестати брати нові; активним — signal cancellation,
  дочекатися checkpoint/закрити потоки; стан лишається активним із орендою до
  її закінчення (або звільняється без термінальної події). Після повторного
  старту recovery обробить задачу як описано. Головне — не втратити
  checkpoint і не лишити задачу без власника назавжди.

## 10. Album і Playlist Processing

### 10.1. Резолв і порядок

`POST /downloads` для `spotify_album`/`spotify_playlist` створює
`DownloadBatch(status=resolving)` і повертає 202. `BatchProcessor` атомарно
бере її lease-ом (як worker задачі; `lease_owner`, `lease_token`,
`lease_expires_at` у таблиці batch), резолвить колекцію через Spotify
Resolver:

- **album:** metadata альбому + усі сторінки `/albums/{id}/tracks`; для
  кожного треку зберігаємо `disc_number`, `track_number`, ID, duration, ISRC,
  назву, виконавців, artwork; порядок — як у Spotify (disc, track, позиція).
- **playlist:** metadata + усі сторінки `/playlists/{id}/items` (до кінця або
  розумної межі, конфігурованої як `max_tracks_per_batch`, default 500 —
  перевищення → 422); зберігаємо `position` 0-based, `snapshot_id`, порядок
  входжень. Null/unavailable/local елементи пропускаємо у `metadata.skipped`
  з причиною; вони не створюють фальшивих target-ів.
- **дедуплікація target-ів:** один target на унікальний `spotify_track_id` у
  межах пошуку (перше входження). Кожен item зберігає власну позицію; для
  повторного входження вже наявного треку item створюється зі
  `selection_status=skipped_duplicate`, `duplicate_of_item_id` → перший item,
  без нової задачі. Це зберігає порядок і повтори, але не завантажує той самий
  трек двічі.
- **уже імпортоване:** до створення задач запит до `LibraryGateway.find_duplicate`
  (Spotify ID / ISRC / SHA-256, якщо доступний) та перевірка попереднього
  `DownloadHistory` того ж owner. Знайдено — item `skipped_duplicate` (або
  `completed` з `import_outcome=skipped_duplicate`), причина й ID існуючого
  запису фіксуються. `skip_duplicates=false` дозволяє імпорт (рішення хоста,
  не SoundDL).
- Після створення targets — один pinned `SearchQuery` (owner, options,
  `search_id` у batch) і перехід до search/matching (той самий `SearchRunner`,
  без дублювання логіки пошуку). `BatchProcessor` після завершення пошуку
  робить auto-selection: створює задачі для auto-eligible item-ів та ставить
  `needs_selection`/`no_match` для решти. Резолв, пошук і завантаження —
  асинхронні та переживають перезапуск (lease + ідемпотентні upsert).

### 10.2. Незалежність item-ів

- Кожен item має власний `selection_status`; кожна задача — власний
  `DownloadTask` та незалежний FSM. Помилка/повалення одного треку не
  переводить batch у failed і не скасовує інші задачі. Глобальний ліміт
  одночасних завантажень спільний (10).
- `BatchProcessor` не запускає окремий пул завантажень; він лише створює
  задачі. Прогрес пакета — агрегація станів item-ів/задач у транзакції зміни.
- `needs_selection` item: `POST /batches/{id}/items/{item_id}/select` з
  `match_id` → перевірка, що матч належить search-у пакета/доступний власнику;
  створення задачі (як `source.kind=match`) + `selection_status=selected`.
  Якщо користувач вибирає rejected-матч — 409/422; weak — приймаємо з
  `user_selected_weak` (явний вибір).
- `retry failed`: `POST /batches/{id}/retry-failed` перебирає лише термінально
  `failed` задачі батьківського batch-а (незалежно, скільки їх), скидає їх у
  `queued` за правилами ручного retry; item-и з `selection_status=failed`
  повертаються в `needs_selection`/`pending` для повторного матчингу, якщо
  задачі не було. Успішні/завершені item-и не зачіпаються.
- `cancel batch`: у одній транзакції `cancel_requested_at=now()`. Усі
  `queued`/`paused` задачі пакета → `cancelled` одразу; активні отримують
  `cancel_requested_at` (крім `importing`, які вже не скасовуються — вони
  завершаться); item-и `pending/matching/needs_selection/no_match` → cancelled.
  Нові задачі для пакета не створюються. Batch стає `cancelled`, коли всі
  дочірні задачі термінальні; уже завершені item-и лишаються completed у
  підсумку. Повторний cancel — ідемпотентний.
- Зміна вже налаштованого плейлиста не мутує поточний batch: ми працюємо зі
  знімком на момент резолву. `snapshot_id` дає змогу показати користувачу, що
  джерело змінилося.

### 10.3. Статус пакета (похідний, матеріалізований)

| Умова | `status` |
|---|---|
| Ще триває резолв/метадані/пошук | `resolving` |
| Є активні задачі (`queued/downloading/validating/processing/importing`) | `active` |
| Немає активних задач, але є `pending/matching/needs_selection/no_match` | `awaiting_confirmation` |
| Усі item-и `completed` / `skipped_duplicate` / `selected` з completed | `completed` |
| Є ≥1 completed і ≥1 failed (немає активних/очікувальних) | `completed_with_errors` |
| Усі завершені як failed (або фатальний резолв) | `failed` |
| Скасування зафіксовано і немає активних | `cancelled` |

Лічильники (`total_items`, `selected_items`, `completed_items`,
`failed_items`, `cancelled_items`, `skipped_items`) оновлюються в одній
транзакції з переходом стану item/задачі; `awaiting_selection_count` можна
порахувати як `total - …` або похідний запит. Прогрес для UI:
`completed_items/total_items` та `completed_bytes/total_bytes` (якщо сума
відома); процент — не єдине джерело істини. Окремих WS-подій `batch.*` не
вводимо: кожна подія дитини містить `data.batch` зі знімком; клієнт завжди
може перепитати `GET /batches/{id}`.

## 11. Audio Inspector

### 11.1. Формати та інструменти

Множина форматів, які реально обробляє Soundage, на Етапі 1 невідома. У v1
пропонуємо базу `[audio].allowed_formats = mp3, flac, m4a, ogg, opus, wav`
(контейнери/кодеки: MP3, FLAC, MP4/M4A з AAC/ALAC, Ogg Vorbis, Ogg Opus, WAV
PCM). Остаточно її звужує/підтверджує хост-адаптер (можливість Library
приймати формат). Якщо Library не підтримує формат — кандидат позначається
`unsupported_format` до завантаження (якщо формат відомий) або failed після
інспекції; не перекодовуємо.

Інспектор викликає **FFprobe** як `asyncio`-subprocess із фіксованим списком
аргументів, без shell, з тайм-аутом `[audio].probe_timeout_seconds` і
обмеженням обсягу stderr. У жодному разі не передається ім’я файлу як
shell-команда. FFprobe повертає JSON (`-print_format json -show_format
-show_streams -v error`); парсимо лише потрібні поля. Для перевірки
цілісності при `audio.detect_corruption=true` додатково виконується
**декодування без перекодування**: FFmpeg із `-v error -nostdin` читає
аудіопотік і спрямовує у null-muxer (`-f null -`); ненульовий exit code або
помилка означають пошкодження. Це не змінює файл і не створює аудіо-вихід.
Тайм-аут `[audio].decode_timeout_seconds`; процес убивається при скасуванні.

### 11.2. Що визначаємо і перевіряємо

| Поле/перевірка | Джерело | Правило |
|---|---|---|
| Формат/контейнер | FFprobe `format.format_name`, magic bytes | мусить належати `allowed_formats`; розширення файлу не є доказом |
| Наявність аудіопотоку | `streams[codec_type=audio]` | рівно один придатний аудіопотік (для v1); інакше `no_audio_stream`/`unsupported_format` |
| Кодек | `codec_name` | має бути сумісним із контейнером і Library; невідомий → unsupported |
| Тривалість | `format.duration` (fallback — audio stream) | > 0; якщо є target — `abs(actual − target) ≤ duration_delta_hard_fail_ms` |
| Бітрейт | `format.bit_rate` або stream `bit_rate` | записується, якщо присутній; не є доказом якості |
| Sample rate | audio stream `sample_rate` | ціле > 0 |
| Канали | audio stream `channels` | ціле > 0; layout — якщо є |
| Бітів на семпл | `bits_per_sample`/`bits_per_raw_sample` | якщо є |
| Пошкодження | FFprobe exit/parse + FFmpeg decode | помилка → `content_corrupt` |
| Розмір | фактичний `stat.size` | > 0; відповідає `downloaded_bytes`/ліміту |
| SHA-256 | потокове читання байтів | `source_sha256` до тегування, `final_sha256` — після |
| Претензії target | duration target | фактична невідповідність → failed `audio_duration_mismatch`; не імпортуємо |

`AudioInspection` зберігається в `DownloadTask.audio_info` і history. Якщо
метаданих target немає (Direct URL), перевірка тривалості пропускається;
інші інваріанти діють. Формат не визначаємо «на око» за URL. Після
інспекції оригінальні байти не змінюються; подальше тегування працює з
окремою working-копією.

## 12. Metadata Processor і Artwork Manager

### 12.1. Модель тегів

`CanonicalTags`: `title`, `artist[]`, `album`, `album_artist`, `track_number`,
`track_total`, `disc_number`, `disc_total`, `release_date`, `genre[]`, `isrc`,
`artwork`, `comment?` (лише якщо свідомо формуємо), `copyright?` (якщо є в
target; необов’язково). `title/artist/album` беруться з target Spotify для
потоку Spotify; для Direct цільові метадані — лише явно надані користувачем
поля або наявні теги файлу. Не вигадуємо genre: Spotify artist genres може
бути порожнім/недоступним — тоді поле не записуємо. `release_date`
зберігаємо з точністю, яку дав провайдер (`YYYY[-MM[-DD]]`).

### 12.2. Політика merge (не затирати без потреби)

Читаємо наявні теги Mutagen. Для кожного керованого поля:

| Ситуація | `preserve_existing=true` (default) | `preserve_existing=false` |
|---|---|---|
| Поле порожнє, target має значення | записати значення target | записати значення target |
| Поле непорожнє, збігається | не змінювати (no-op) | перезаписати тим самим (no-op) |
| Поле непорожнє, відрізняється від target | **зберегти наявне**, додати warning `metadata_conflict:<field>` | замінити кероване поле на target |
| Невідоме/некероване поле (lyrics, replaygain, mood, custom) | завжди зберігати | завжди зберігати |
| Наявна обкладинка | зберегти; не додавати другу | замінити/додати target artwork |

`metadata.enabled=false` → Metadata Processor не запускається; файл
імпортується як є (якщо `write_tags=true`, це суперечність — валідатор
конфігу має пояснити або трактувати enabled=false як вимкнення всього
блоку). `metadata.write_tags=false` → жодних змін тегів; `artwork` окремо
може бути false/true, але вбудовування обкладинки без запису тегів
неможливе для контейнерів, де вона всередині тег-блоку — тоді пропускаємо з
warning. Для `enabled=true` поля з target, відсутні в кандидата, не є
обов’язковими; відсутність ISRC не ламає імпорт. Ми не видаляємо наявні
теги й не «нормалізуємо» жанри/дати на власний розсуд.

### 12.3. Запис форматів

| Формат | Бібліотека / механізм | Типове відображення |
|---|---|---|
| MP3 | Mutagen `ID3` (ID3v2.3/2.4; зберегти наявну major version, де можливо) | `TIT2`, `TPE1`, `TALB`, `TPE2`, `TRCK`, `TPOS`, `TDRC`, `TCON`, `TSRC`, `APIC`; невідомі frames лишаються |
| FLAC | Mutagen `FLAC` (Vorbis comments + Picture blocks) | `TITLE`, `ARTIST`, `ALBUM`, `ALBUMARTIST`, `TRACKNUMBER/TOTAL`, `DISCNUMBER/TOTAL`, `DATE`, `GENRE`, `ISRC`, `METADATA_BLOCK_PICTURE`/Picture; vendor/other comments зберігаються |
| MP4/M4A | Mutagen `MP4` | `©nam`, `©ART`, `©alb`, `aART`, `trkn`, `disk`, `©day`, `©gen` (або узгоджено з наявним), `covr`, freeform `----:com.apple.iTunes:ISRC` |
| Ogg Vorbis/Opus | Mutagen `OggVorbis`/`OggOpus` | Vorbis comments; обкладинка `METADATA_BLOCK_PICTURE` (base64) лише якщо контейнер це підтримує |
| WAV | Mutagen ID3/RIFF chunk, якщо версія Mutagen це підтримує | ID3-теги в chunk; інакше — warning і файл без тегування не імпортується, якщо `write_tags=true` |

Перед записом: працюємо з **окремою working-копією** перевіреного джерела
(`working.<ext>`), оригінал (`source.bin`) лишається недоторканим до успіху.
Після тегування — перевірка цілісності (повторний FFprobe/декодування, обсяг,
`final_sha256`), потім атомарне перейменування в межах тієї самої файлової
системи. Помилка Mutagen/запису → видаляємо working-копію, оригінал
лишається; задача `failed` (`metadata_write_failed`). Ми не робимо transcodу,
не змінюємо sample rate/бітрейт/канали/аудіопотік. `audio.transcode=true` чи
`audio.normalize=true` у v1 — помилка конфігурації (потрібна окрема
архітектура/погодження; за замовчуванням false).

### 12.4. Artwork Manager

- Джерела: масив `images` Spotify-об’єкта (різні розміри) та обкладинка
  кандидата, якщо провайдер її надав. Вибираємо найближчий до
  `metadata.preferred_artwork_size` (default 640), не збільшуючи менше
  зображення; для Spotify використовуємо офіційно надані URL.
- Завантаження: async HTTP із окремими тайм-аутами, лише HTTPS, дотримання
  redirect-політики, ліміт `metadata.max_artwork_bytes` (default 10 MiB).
  Перевірка MIME + сигнатури JPEG/PNG/WebP; без декодування/ресайзу
  (Pillow не потрібен). Не виконуємо запити до довільних доменів: URL має
  походити з довіреного metadata-джерела (Spotify CDN або власний
  provider response), схема https; для таких відповідей працює той самий
  `UrlGuard` із дозволом лише публічних адрес.
- Кеш обкладинок: in-memory TTL/LRU за URL + розміром (не в БД; не окрема
  система); обмежений обсяг. Невдача завантаження/валідації artwork —
  non-fatal warning, metadata-імпорт триває (якщо інший обов’язковий тег не
  зламано). `metadata.artwork=false` → не чіпаємо artwork.
- Вбудовування — у `writers` відповідного формату (Mutagen Picture/APIC/covr).
  Дублікати обкладинок не створюємо; при `preserve_existing=true` наявне
  зображення лишається. Хеш/розміри зображення фіксуються в `warnings`/лозі
  (без бінарних даних).

## 13. Storage Manager і Library Integration

### 13.1. Staging-сховище

- `temporary_dir` (default `/data/sounddl/temp`) — єдине місце, куди пише
  SoundDL. Шлях має бути абсолютним, не в Library-каталозі, доступним для
  запису; перевіряється під час старту. Створюється з мінімальними правами.
- Структура: `<temporary_dir>/<task_uuid>/` — `source.part` (докачування),
  після повного завантаження — `source.bin` (недоторканий оригінал),
  `working.<ext>` (результат тегування), службові тимчасові файли.
  Імена генерує сервер із UUID/format; жодного користувацького тексту в
  шляху. Заборонені `..`, абсолютні шляхи з метаданих, symlink/hardlink-
  ескалація: перевірка `resolve().is_relative_to(temporary_dir.resolve())`,
  відкриття без слідування за посиланнями (де платформа дозволяє), `O_NOFOLLOW`.
- Ліміт розміру файлу — `[download].max_file_size_mb` (default 500). Перед
  початком — перевірка вільного місця (`min_free_space_mb` + очікуваний
  розмір, якщо відомий); під час запису ENOSPC → failed
  `insufficient_storage` без часткового імпорту. Ліміт квоти temp можна
  задати політикою хоста.
- Cleanup: `cleanup_on_success=true` — видалити staging після підтвердженого
  імпорту/дубліката; `cleanup_on_cancel=true` — після скасування;
  `cleanup_on_failure=false` (default) — лишити для діагностики/ручного
  retry; `OrphanCleaner` видаляє каталоги, що не належать жодній активній
  задачі, старші за `orphan_grace_hours`, а також обрізає «хвіст» partial-
  файлу до checkpoint. Очищення ніколи не видаляє Library-файли.

### 13.2. Library Gateway та дублікати

SoundDL не має власної музичної бібліотеки/таблиці треків. Фінальний шлях
і запис у Library створює хост через `LibraryGateway` (HIC, §3.4).

Послідовність імпорту:

1. **До завантаження (дешева перевірка):** за наявності Spotify track ID /
   нормалізованого ISRC / назви+виконавця+тривалості — `find_duplicate` від
   хоста; плюс власна історія `sounddl_download_history` для того ж
   `owner_id` з `library_track_id IS NOT NULL`. Якщо `[library].skip_duplicates`
   true і збіг є — задача не створюється (для batch item — skipped). Якщо
   історія вказує на трек, якого вже немає в Library, хост має повідомити
   `stale`; тоді не пропускаємо.
2. **Після обробки (авторитетна перевірка):** `find_duplicate` за
   `final_sha256` (точний дублікат вмісту) та metadata-політикою хоста. Для
   Spotify-цілі — також за track ID/ISRC, якщо хост зберігає ці external
   IDs. Хост повертає рішення й ID існуючого запису. Дублікат:
   `import_outcome=skipped_duplicate`, `status=completed`, history outcome
   `completed`, cleanup temp, WS `download.completed`.
3. **Імпорт:** формуємо `ImportRequest {idempotency_key: task_id,
   owner_id, source_path: working-absolute-path (у staging), original/
   final sha256, canonical metadata snapshot, target/selection snapshots,
   audio_info, source provider}`. Gateway виконує атомарний для себе
   copy/move у Library + створення запису Library. SoundDL не обчислює
   library-шляхи й не змінює Library-таблиці.
4. **Після успіху:** у транзакції SoundDL фіксуємо `library_track_id`,
   `import_outcome=imported`, `status=completed`, history, outbox. Якщо хост
   і SoundDL в одній БД і gateway транзакційний — об’єднати з кроком 3;
   інакше idempotency key гарантує повтор. Cleanup — після commit (файл уже
   в Library; повторне видалення staging безпечне).
5. **Помилка:** `ImportFailed(retryable)` → `failed` з безпечним кодом;
   частково створений запис Library хост зобов’язаний відкотити/не
   фіксувати; SoundDL ніколи не видаляє Library-записи самостійно.

`[main].auto_import` є загальним дефолтом для нових задач, `[library].auto_import`
— додатковий модульний вимикач; ефективний автоімпорт = обидва true.
Якщо ефективний auto_import=false: задача після `processing` переходить у
`completed` із `import_outcome=not_requested` (файл лишається у staging з
міткиним retention; `cleanup_on_success` у цьому режимі не видаляє
неімпортований файл, доки хост/адміністратор не прибере його). Це свідомий
ручний режим; для звичайної роботи обидва прапорці true.

### 13.3. Формати та якість

Ми не перекодовуємо і не змінюємо аудіо: `preserve_original=true`,
`transcode=false`, `normalize=false` (v1). Тегування Mutagen не повинно
змінювати аудіопотік; після нього повторний FFprobe/перевірка цілісності.
Втрата оригіналу не допускається: `source_sha256` зберігається до і після;
робоча копія створюється так, щоб будь-який збій не пошкодив уже
завантажений оригінал. `hash_algorithm` у v1 — лише `sha256`.

## 14. REST і WebSocket — огляд

Повна специфікація — у [SOUNDDL_API.md](SOUNDDL_API.md). Ключові рішення:

- Базовий префікс `/api/v1/sounddl`; WS `/ws/v1/sounddl`. Обидва монтуються
  в роутер хоста; **окремого HTTP-сервера немає**. Усі маршрути проходять
  через `HostAuth`; ресурси перевіряються на `owner_id`.
- Обов’язкові маршрути ТЗ: `GET /search`, `GET /search/{id}`,
  `GET /providers`, `GET /providers/{id}`, `GET /providers/{id}/status`,
  `POST /downloads`, `GET /downloads`, `GET /downloads/{id}`,
  `POST /downloads/{id}/pause`, `…/resume`, `…/cancel`,
  `DELETE /downloads/{id}`, `GET /downloads/history`. Додано необхідні для
  повного сценарію: `…/retry`, `/search/{id}/targets`,
  `/search/{id}/targets/{target_id}/matches`, `/batches` (list/detail/cancel/
  retry-failed/select item), `/queue`. Вони не дублюють обов’язкові.
- Пошук асинхронний: `GET /search` створює `SearchQuery` (202 Accepted,
  `Location`) або віддає кеш (200); клієнт опитує `GET /search/{id}`. GET
  використано для створення пошуку, бо це вимога ТЗ; операція ідемпотентна
  за змістом, але має побічний ефект запису кешу. Це задокументовано.
- `POST /downloads` приймає `match` (уже оцінений кандидат), `spotify_album`,
  `spotify_playlist` або `direct_url`. Автоматичний вибір для одного треку
  виконує клієнт з `GET /search` (бере `auto_eligible` top-1), для
  колекцій — `auto_select=true` у batch; сервер ніколи не «вгадує» вибір
  поза правилами §8.6.
- **WebSocket:** один endpoint; JSON-конверт
  `{type, event_id, occurred_at, data}`; лише 11 доменних типів
  `download.*`; після connect — `connection.ready` (protocol), heartbeat
  ping/pong, опційна підписка за id/batch. DB — джерело істини. Події
  пишуться в outbox у тій самій транзакції, що й стан. Dispatcher кожного
  процесу читає outbox за курсором і розсилає локальним WS-клієнтам
  (at-least-once; дублікати можливі — клієнт дедуплікує за event_id /
  (task_id, revision)). При перепідключенні клієнт передає
  `Last-Event-ID`/`since`; сервер відтворює доступні події власника з
  outbox; якщо курсор старіший за retention — `resync.required` + REST
  snapshot. Порядок у межах одного клієнта — за `id` outbox. Повільний
  клієнт не блокує інших: обмежена черга, пропуск progress-подій із
  подальшим `resync.required`.
- Прогрес у WS — не єдине джерело: завжди можна отримати актуальний
  `GET /downloads/{id}`. `download.progress` тротлиться
  (`progress_emit_interval_ms`, default 1000), щонайменше на 1% або 1 MiB
  зміни; `download.failed` з `final=false` — невдала спроба з майбутнім
  retry (статус у БД `queued`); термінальний `failed` має `final=true`.

## 15. Інтеграція з БД і транзакційна модель

Деталі таблиць/індексів/FK — у [SOUNDDL_DATABASE.md](SOUNDDL_DATABASE.md).
Коротко:

- SQLAlchemy-моделі SoundDL на спільних metadata хоста; одна Alembic-гілка;
  усі таблиці з префіксом `sounddl_`; ніколи не створюємо окремий engine.
- `UnitOfWork`/сесія на HTTP-запит або фоновий крок; жодних мережевих I/O
  чи FFmpeg у транзакції. Outbox-подія + зміна стану + history/лічильники —
  атомарно, потім `commit`.
- У активних задачах усі UPDATE перевіряють `lease_token`; API-команди —
  очікуваний статус. Конфлікти → 409, а не «останній перезаписав».
- Для багатопроцесного запуску — глобальний lock-рядок `queue_control` і
  `FOR UPDATE SKIP LOCKED` (де доступне); один процес теж працює. SQLite —
  лише для тестів/однопроцесного dev.
- Soft-delete задачі (`deleted_at`) не видаляє history; query/пошук TTL не
  впливає на задачі завдяки знімкам `target_json`/`selection_json`.

## 16. Безпека

### 16.1. Секрети й доступи

- Кредити провайдерів — окремо від `sounddl.ini`: файл
  `config/sounddl.providers.ini` містить лише посилання на змінні оточення
  (`${SOUNDDL_SPOTIFY_CLIENT_SECRET}`) або ключі `SecretStore`; фактичні
  значення — у env/vault. Приклад без справжніх секретів — §17.2.
- `SecretStore` (HIC) — єдиний інтерфейс для запису/читання OAuth-токенів.
  За відсутності хостового сховища — `FernetVault` (шифрування
  `cryptography`), ключ із env/файлу поза репозиторієм; `EphemeralMemoryVault`
  лише для тестів/dev, не для production. Токени не потрапляють у
  `sounddl_provider_accounts` у відкритому вигляді; в БД лише `secret_ref`.
- `owner_id` береться лише з перевіреного `HostAuth`; клієнт не може задати
  його у тілі. Усі GET/POST/DELETE перевіряють належність ресурсу
  (власник або явний host admin). WS-фільтри застосовуються до кожного
  event-у; replay віддає лише події, чий owner збігається з principal.
- Логи: власний `redaction`-filter (Authorization, Cookie, `client_secret`,
  `access_token`, `refresh_token`, `code`, `state`, query-параметри
  підписаних URL) — ніколи не логувати сирі заголовки; помилки провайдерів
  зберігати як code+status, без повного тіла. Метрики без high-cardinality
  секретів.

### 16.2. URL-політика, SSRF, redirects

`core/url_guard.py` застосовується до кожного `direct_url` і до HTTP-запитів
за URL-ами, отриманими від провайдерів (окрім фіксованих офіційних API
host-ів, для яких задано allowlist):

- Дозволені лише `https` (для локального dev — `http` тільки якщо явно
  `direct.allowed_hosts`/`allow_http` у dev; у production http для
  Direct — 400, якщо не погоджено). URL із userinfo (`user:pass@host`)
  забороняємо. Порт — лише 443 (або явно дозволений у provider config);
  IP-літерали підпадають під ті самі заборони.
- Перевірка hostname перед з’єднанням: DNS-резолв **усіх** адрес; відмова,
  якщо будь-яка належить до loopback, private (RFC 1918/ULA), link-local
  (включно з 169.254.169.254), multicast, unspecified, reserved, CGNAT,
  broadcast, IPv4-mapped IPv6, тощо. DNS rebinding: підключення до
  перевіреної IP-адреси зі збереженням SNI/Host (або еквівалентний
  pinned-resolver transport), повторна перевірка при кожному новому
  з’єднанні. TLS verify обов’язковий (`verify_ssl=true`; вимкнення — явна
  dev-опція з попередженням). За замовчуванням дозволений лише публічний
  інтернет; `direct.allowed_hosts` — опційний allowlist для обмеження,
  `direct.block_private=true` не можна вимикати у production API.
- Redirects обробляються **вручну** (httpx `follow_redirects=false`): не
  більше `download.max_redirects` (default 5); кожен `Location` проходить
  ту саму перевірку схеми/host/DNS; перехід на іншу адресу не успадковує
  небезпечні заголовки/куки; https → http заборонено; loop захист.
  Провайдерські download-ендпоінти, що самі редіректять на CDN, мають
  дозволені офіційно відомі хости у своєму adapter-і, але все одно не
  ходять на приватні адреси.
- `direct_url` не може бути `file:`, `ftp:`, `data:`, `gopher:` тощо. Не
  підтримуємо «URL завантажити будь-що через Soundage» як open proxy.

### 16.3. Файлова безпека

- Шляхи staging генерує сервер (`<temporary_dir>/<uuid>/…`), metadata ніколи
  не впливає на шлях; перевірка containment і symlink/hardlink; фінальний
  шлях призначає Library Gateway хоста. Жодного `..`, абсолютних шляхів,
  UNC/пристроїв, керуючих символів у шляхах.
- Ліміт `max_file_size_mb` застосовано і до невідомого Content-Length
  (лічильник байтів під час потоку), і до staging-файлу. Перевірка
  Content-Type + сигнатури формату; не довіряти розширенню з URL. MIME
  whitelist — провайдер-агностичний (`audio/mpeg`, `audio/flac`, `audio/mp4`,
  `audio/ogg`, `audio/wav` тощо) + sniff/FFprobe.
- Зовнішні зображення — ліміт байтів, magic check, без декодування
  небезпечних форматів; не зберігаємо у Library без перевірки.
- FFprobe/FFmpeg отримують лише локальний staging-файл, без URL/мережі;
  subprocess без shell, фіксовані аргументи, timeout, обмежений stdout/stderr.
  Небезпечні/невідомі формати відхиляються, а не «лікуються».
- Права: temp-каталоги 0700 на POSIX (або ACL хоста), файли 0600;
  Service не працює під root, якщо це не вимога хоста. Після імпорту
  відповідальність за права Library — на хості.

### 16.4. Комплаєнс і добросовісність

- Немає обходу DRM/підписів/пейволів, немає завантаження з Spotify, немає
  stream-ripping SoundCloud/YouTube. `DownloadProvider` існує лише там, де
  офіційний API/ліцензія explicitly дозволяє (на дату — лише Direct URL,
  наданий користувачем). YouTube/SoundCloud — лише пошук (SoundCloud
  забороняє завантаження через API; див. §2).
- Direct URL не перевіряє авторські права автоматично; UI зобов’язаний
  показати, що користувач має право завантажувати файл. Це не юридична
  гарантія; логуємо лише факт явного підтвердження користувача (якщо UI
  його збирає) без зберігання токенів.
- Rate limits, `Retry-After`, квоти й `snapshot` поважаємо; не обходимо
  регіональні/платформні обмеження. Токени/ключі не публікуємо.

### 16.5. Небезпечні дані в API

Pydantic-валідація: URL (довжина/схема), ID (Spotify base62 22), UUID,
enum-и, розміри рядків, limit/cursor. Невідомі поля забороняємо
(`extra="forbid"`) для команд. Помилки не розкривають stack trace/шляхи/
секрети. 404 для чужого ресурсу — не підтверджуємо існування. Rate limit на
API — успішність через хост/зворотний проксі, не власний сервіс.

## 17. Конфігурація

### 17.1. Загальний `config/sounddl.ini`

Формат — INI (stdlib `configparser`), читання з `SOUNDDL_CONFIG` або
`config/sounddl.ini`; застосовуються значення за замовчуванням, потім файл.
Невідомі ключі/секції — помилка старту (щоб не було тихих одруківок).
`${ENV_VAR}`-підстановка підтримується лише для **несекретних** значень;
секрети — лише в provider-конфігу/env/vault. Типи перевіряються Pydantic-
моделями; діапазони — валідаторами. `enabled=false` → `bootstrap` не
монтує роути/не запускає runtime. Нижче фінальний приклад з усіма
початковими ключами (значення з ТЗ збережені) і новими параметрами.

```ini
[main]
enabled = true
auto_import = true
audio_only = true

[search]
enabled = true
parallel_search = true
default_limit = 20
cache_ttl = 300
timeout = 15
max_concurrent = 2
max_tracks_per_batch = 500

[queue]
max_concurrent = 10
priority_enabled = true
persist_queue = true
retry_attempts = 3
retry_delay = 5
retry_backoff = 2.0
retry_max_delay = 300
lease_ttl_seconds = 45
heartbeat_interval_seconds = 10

[download]
quality = original
resume = true
http_range = true
verify_ssl = true
connect_timeout = 15
read_timeout = 60
max_file_size_mb = 500
max_redirects = 5
chunk_size_kb = 256
progress_emit_interval_ms = 1000

[audio]
validate = true
preserve_original = true
transcode = false
normalize = false
detect_corruption = true
allowed_formats = mp3,flac,m4a,ogg,opus,wav
ffprobe_path = ffprobe
ffmpeg_path = ffmpeg
probe_timeout_seconds = 30
decode_timeout_seconds = 600
duration_delta_hard_fail_ms = 15000

[metadata]
enabled = true
write_tags = true
artwork = true
preserve_existing = true
preferred_artwork_size = 640
max_artwork_bytes = 10485760

[storage]
temporary_dir = /data/sounddl/temp
cleanup_on_success = true
cleanup_on_cancel = true
cleanup_on_failure = false
orphan_grace_hours = 24
min_free_space_mb = 256

[library]
auto_import = true
skip_duplicates = true
hash_algorithm = sha256

[matching]
weight_isrc = 40
weight_title = 20
weight_artist = 20
weight_duration = 15
weight_album = 5
auto_select_score = 0.92
auto_select_coverage = 0.60
auto_select_margin = 0.08
review_score = 0.65
weak_score = 0.45
duration_free_ms = 1500
duration_tolerance_ms = 10000
remaster_penalty = 0.03
version_conflict_cap = 0.49
min_track_duration_ms = 30000
suspicious_duration_delta_ms = 15000

[websocket]
enabled = true
poll_interval_ms = 250
replay_limit = 500
retention_hours = 24
heartbeat_seconds = 30
```

| Ключ | Тип | Допустиме / перевірка | Default | Сенс |
|---|---|---|---|---|
| `main.enabled` | bool | true/false | true | Модуль активний |
| `main.auto_import` | bool | true/false | true | Дефолт автоімпорту; ефективний = AND із `library.auto_import` |
| `main.audio_only` | bool | лише `true` у v1 | true | false → помилка валідації (відео не обробляємо) |
| `search.enabled` | bool | true/false | true | Вмикає search-маршрути/runner |
| `search.parallel_search` | bool | true/false | true | Паралельно опитувати провайдерів |
| `search.default_limit` | int | 1…50 | 20 | Максимум кандидатів на target |
| `search.cache_ttl` | int | 0…86400 с | 300 | TTL кешу пошуку; 0 = вимкнено |
| `search.timeout` | int | 1…120 с | 15 | Тайм-аут одного провайдерського пошуку |
| `search.max_concurrent` | int | 1…10 | 2 | Одночасні пошукові запити |
| `search.max_tracks_per_batch` | int | 1…5000 | 500 | Максимум унікальних треків в альбомі/плейлисті; перевищення → 422 `batch_too_large` |
| `queue.max_concurrent` | int | 1…10 (жорсткий максимум 10) | 10 | Глобальні активні download-слоти |
| `queue.priority_enabled` | bool | true/false | true | Враховувати priority |
| `queue.persist_queue` | bool | true/false | true | false — не відновлювати чергу автоматично після старту (лише аварійний dev; БД-записи не видаляються) |
| `queue.retry_attempts` | int | 0…10 | 3 | Максимум спроб |
| `queue.retry_delay` | int | 0…3600 с | 5 | Базова затримка backoff |
| `queue.retry_backoff` | float | 1.0…10.0 | 2.0 | Множник |
| `queue.retry_max_delay` | int | 0…86400 с | 300 | Стеля затримки |
| `queue.lease_ttl_seconds` | int | 15…600 | 45 | TTL оренди |
| `queue.heartbeat_interval_seconds` | int | 1…300 та < lease_ttl/2 | 10 | Період heartbeat |
| `download.quality` | enum | лише `original` у v1 | original | Вибір якості (перекодування немає) |
| `download.resume` | bool | true/false | true | Дозволяти докачування |
| `download.http_range` | bool | true/false | true | Використовувати Range |
| `download.verify_ssl` | bool | true/false | true | TLS verify; false — лише explicit dev |
| `download.connect_timeout` | int | 1…120 с | 15 | Connect timeout |
| `download.read_timeout` | int | 1…600 с | 60 | Read timeout |
| `download.max_file_size_mb` | int | 1…10240 | 500 | Ліміт одного аудіофайлу |
| `download.max_redirects` | int | 0…10 | 5 | Ручні redirect-и |
| `download.chunk_size_kb` | int | 8…4096 | 256 | Розмір chunk-у |
| `download.progress_emit_interval_ms` | int | 250…10000 | 1000 | Мінімальний інтервал progress-подій |
| `audio.validate` | bool | true/false | true | Запускати Audio Inspector (false — лише для довіреного dev; у production false заборонено) |
| `audio.preserve_original` | bool | лише `true` у v1 | true | Оригінальна якість/байти |
| `audio.transcode` | bool | лише `false` у v1 | false | true → помилка конфігурації |
| `audio.normalize` | bool | лише `false` у v1 | false | true → помилка конфігурації |
| `audio.detect_corruption` | bool | true/false | true | Повне декодування FFmpeg |
| `audio.allowed_formats` | CSV enum | непорожня підмножина `mp3,flac,m4a,ogg,opus,wav`; host може звузити | усі шість | Дозволені формати |
| `audio.ffprobe_path`, `audio.ffmpeg_path` | path/exe name | існує/запускається; не shell | ffprobe/ffmpeg | Інструменти |
| `audio.probe_timeout_seconds` | int | 1…300 | 30 | Тайм-аут FFprobe |
| `audio.decode_timeout_seconds` | int | 1…3600 | 600 | Тайм-аут перевірочного декодування |
| `audio.duration_delta_hard_fail_ms` | int | 0…120000 | 15000 | Жорсткий допуск фактичної тривалості до target |
| `metadata.enabled` | bool | true/false | true | Metadata Processor |
| `metadata.write_tags` | bool | true/false | true | Записувати теги |
| `metadata.artwork` | bool | true/false | true | Завантажувати/вбудовувати обкладинку |
| `metadata.preserve_existing` | bool | true/false | true | Не затирати наявні теги |
| `metadata.preferred_artwork_size` | int | 64…3000 px | 640 | Бажаний розмір artwork (не апскейл) |
| `metadata.max_artwork_bytes` | int | 1024…52428800 | 10485760 | Ліміт зображення |
| `storage.temporary_dir` | absolute path | абсолютний, існує/створюється, writable, не Library, без symlink-виходу | `/data/sounddl/temp` | Staging |
| `storage.cleanup_on_success` | bool | true/false | true | Прибирати staging після успіху/дубліката |
| `storage.cleanup_on_cancel` | bool | true/false | true | Прибирати після cancel |
| `storage.cleanup_on_failure` | bool | true/false | false | Прибирати після failed (false — лишити для діагностики) |
| `storage.orphan_grace_hours` | int | 1…720 | 24 | Вік «сиріт» для прибирання |
| `storage.min_free_space_mb` | int | 0…102400 | 256 | Резерв вільного місця |
| `library.auto_import` | bool | true/false | true | Другий вимикач автоімпорту (AND з main) |
| `library.skip_duplicates` | bool | true/false | true | Пропускати дублікати (рішення хоста) |
| `library.hash_algorithm` | enum | лише `sha256` у v1 | sha256 | Хеш |
| `matching.weight_*` | int | 0…100; сума > 0 | 40/20/20/15/5 | Ваги; частки нормалізуються |
| `matching.auto_select_score` | decimal | 0…1 | 0.92 | Поріг auto |
| `matching.auto_select_coverage` | decimal | 0…1 | 0.60 | Поріг evidence coverage |
| `matching.auto_select_margin` | decimal | 0…1 | 0.08 | Відрив від другого |
| `matching.review_score` | decimal | 0…1, ≤ auto | 0.65 | Поріг needs_confirmation |
| `matching.weak_score` | decimal | 0…1, ≤ review | 0.45 | Поріг weak |
| `matching.duration_free_ms` | int | 0…60000 | 1500 | Без штрафу за тривалістю |
| `matching.duration_tolerance_ms` | int | ≥ duration_free_ms | 10000 | Далі бал → 0 |
| `matching.remaster_penalty` | decimal | 0…0.5 | 0.03 | Штраф remaster |
| `matching.version_conflict_cap` | decimal | 0…1 | 0.49 | Стеля для конфлікту версії |
| `matching.min_track_duration_ms` | int | 0…600000 | 30000 | Підозра preview/short |
| `matching.suspicious_duration_delta_ms` | int | 0…600000 | 15000 | Підозра на інший запис |
| `websocket.enabled` | bool | true/false | true | WS endpoint/dispatcher |
| `websocket.poll_interval_ms` | int | 50…5000 | 250 | Період читання outbox |
| `websocket.replay_limit` | int | 0…5000 | 500 | Максимум подій за один replay-запит |
| `websocket.retention_hours` | int | 1…720 | 24 | Retention outbox |
| `websocket.heartbeat_seconds` | int | 10…120 | 30 | Ping-інтервал |

Додаткова перевірка: якщо `enabled=false`, не запускаємо runtime; якщо
`search.enabled=false` — search-маршрути повертають 503; `queue.persist_queue=false`
не видаляє дані, але startup recovery не підхоплює старі задачі (не
рекомендовано). Якщо `main.auto_import` та `library.auto_import` різні,
ефективний автоімпорт false (жодних помилок, але warning у лог). Якщо
`metadata.enabled=false` → весь metadata-блок (теги/artwork) пропускається
незалежно від інших прапорців. `audio.validate=false` не дозволений у
production-профілі; допускаємо лише explicit dev-режим у тестах/локально.

### 17.2. `config/sounddl.providers.ini` (окремо від загальних налаштувань)

```ini
# Значення ${VAR} підставляються з оточення; справжні секрети не комітити.
[spotify]
enabled = true
client_id = ${SOUNDDL_SPOTIFY_CLIENT_ID}
client_secret = ${SOUNDDL_SPOTIFY_CLIENT_SECRET}
user_authentication = false
redirect_uri = ${SOUNDDL_SPOTIFY_REDIRECT_URI}
scopes = playlist-read-private
market =
api_base_url = https://api.spotify.com/v1
accounts_base_url = https://accounts.spotify.com
connect_timeout_seconds = 10
read_timeout_seconds = 20
max_rate_limit_retries = 3
cache_ttl_seconds = 300
cache_max_entries = 2048

[direct]
enabled = true
allow_http = false
allowed_hosts =
allow_private_networks = false

[youtube]
enabled = false
api_key = ${SOUNDDL_YOUTUBE_API_KEY}
region_code = US
relevance_language = en
max_results = 10

[soundcloud]
enabled = false
client_id = ${SOUNDDL_SOUNDCLOUD_CLIENT_ID}
client_secret = ${SOUNDDL_SOUNDCLOUD_CLIENT_SECRET}
search_only = true
```

- Кожна секція має власну Pydantic-модель; невідомі ключі/секції — помилка
  старту. Відсутні env-змінні при `enabled=true` → провайдер `misconfigured`
  (не валимо решту модуля) і чіткий warning без значень секретів.
- `spotify.user_authentication=true` вмикає Authorization Code OAuth
  callback-и (монтуються в роутер хоста, захищені state/PKCE, якщо
  застосовно). Scopes — лише необхідні; не додаємо write-scopes.
  `spotify.market` — необов’язковий код країни; порожнє = не передавати
  параметр. Значення змінних — лише приклади імен, не справжні секрети.
- `direct.allowed_hosts`: порожньо = будь-який публічний HTTPS-хост (з
  SSRF-захистом); список — додаткове обмеження. `allow_http`/private — лише
  для локального dev; у production API їх не можна увімкнути без явного
  адміністративного профілю.
- `youtube` використовує лише офіційний Data API (search.list); ключ
  Google Cloud API. `soundcloud.search_only=true` — лише SearchProvider,
  без downloader. `[bandcamp]` секції немає, доки немає офіційного API;
  додається без зміни ядра, коли буде погоджений адаптер.
- Секрети не зберігаємо в `sounddl.ini`, не логуємо при старті; приклади
  `.env.example` не містять реальних значень.

## 18. Тестування (архітектура)

Детальний перелік тестів/фаз — у [SOUNDDL_IMPLEMENTATION_PLAN.md](SOUNDDL_IMPLEMENTATION_PLAN.md).
Огляд:

| Рівень | Що перевіряємо | Як ізолюємо зовнішній світ |
|---|---|---|
| Unit | config/validation, state machine, retry/backoff, URL guard, normalizers, matching criteria/version/verdicts, tag merge, path policy, redaction, pagination | чисті функції, `FakeClock`; без мережі/БД |
| DB | міграції, constraints, FK, optimistic/lease updates, outbox atomicity, history invariants, `skipped_duplicate`, cleanup | SQLite in-memory (для швидких) + PostgreSQL CI (реальний діалект, SKIP LOCKED, partial unique) |
| Provider contract | кожен адаптер реалізує лише свої capabilities, коректно мапить помилки/тайм-аути/429/QUOTA, не повертає вигадані поля | `httpx.MockTransport`/`respx` не обов’язково: вбудований `MockTransport`; збережені санітизовані JSON-фікстури; без реальних ключів |
| Spotify | URL parser, track/album/playlist/artist resolvers, pagination, null/unavailable items, scopes/401 refresh, quota distinction, cache TTL, private playlist auth denial | mock Web API + окремі opt-in live contract tests (не в CI за замовчуванням) |
| Matching | золоті набори: exact ISRC, missing ISRC, wrong version, remaster, duration mismatch, transliteration/Unicode, featured artists, suspicious preview, thresholds/margins, auto/manual verdicts | table-driven fixtures; property tests для симетрії/меж |
| Search | паралельний пошук, часткові збої, timeout, dedupe, ranking, кеш, pinned batch, повторний запуск | mock provider-и з керованими затримками/помилками + тестова БД |
| Download | Range/206/200/416, ETag/If-Range, обрив/resume, restart on validator change, ліміт байтів, hash mismatch, disk full (fake FS/exception), pause/cancel boundaries | fake HTTP stream (регульований), fake FS/clock, real temp dir у tmp; без зовнішньої мережі |
| Queue | max 10 глобально, priority/FIFO, leases, heartbeat, reclaim, retries/backoff, кілька worker-ів, crash-restart, outbox | SQLite/in-memory + Postgres; дві конкуруючі корутини/процеси; fault injection |
| Batch | album/playlist повний перелік, порядок/disc, дублікати, незалежні збої, retry failed, cancel, restart, awaiting_confirmation | fake Spotify resolvers + fake providers + real БД/worker |
| Library/metadata | merge policy, ID3/FLAC/MP4/Vorbis round-trip, artwork embed, idempotent import/cresh-after-import, duplicates | створені тестові аудіо-файли (тонові, без copyrighted музики) + Mutagen; fake Library; FFmpeg для перевірки |
| API | усі маршрути/коди/пагінація/ownership/помилки/валідація; контракт JSON | FastAPI ASGI test transport; dependency override auth; реальна тестова БД |
| WebSocket | auth, формат, 11 типів, порядок/replay, Last-Event-ID, resync, дублікати, owner isolation, slow client | Starlette WebSocket test client або ASGI WS-клієнт; outbox у тестовій БД |
| Security/regression | SSRF (localhost, 169.254.x, IPv6-mapped, DNS rebinding через fake resolver), redirect attacks, path traversal, oversized/malformed audio, token leakage у логах | окремі unit/integration тести; жодних реальних зловмисних цілей |

Правило: жоден CI-тест не залежить від реального Spotify/YouTube/SoundCloud.
Реальні провайдерські прогони — окремі opt-in smoke tests з ключами
розробника, ніколи не в CI за замовчуванням. Тестові аудіофайли генеруються
локально FFmpeg або створюються маленькими фікстурами; не комітимо музику.

## 19. Рішення, що потребують погодження (перед Phase 0/1)

| ID | Рішення | Рекомендація |
|---|---|---|
| D-1 | **Хост відсутній.** Де реальний Soundage / чи створювати хост з нуля? | Надати реальний репозиторій і повторити Stage 1. Без нього інтеграція лишається «контрактною», а не фактичною. |
| D-2 | Базовий стек і залежності: FastAPI + SQLAlchemy 2 + Alembic + Pydantic + httpx + Mutagen + rapidfuzz; чи є вже інші? | Погодити перед встановленням; використати наявне в хості, не дублювати. Перевірити сумісність із Python 3.14.7. |
| D-3 | Spotify tier: Personal (власник Premium + до 5 users, некомерційно) чи Business (публічний продукт)? Чи потрібен user OAuth для приватних playlist-ів? | Personal — лише якщо Soundage персональний/сімейний; інакше Business. User OAuth — окремою фазою після базового app-token. |
| D-4 | SoundCloud download неможливий за чинними API Terms (навіть із дозволом автора); Bandcamp без офіційного API пошуку. Приймаємо capability-матрицю без SoundCloud DownloadProvider і без Bandcamp пошуку до офіційного доступу? | Так: Search-only SoundCloud (опційно), Bandcamp — Direct URL/майбутній офіційний адаптер. Інше — письмова домовленість із провайдером. |
| D-5 | Дозволені формати `mp3/flac/m4a/ogg/opus/wav` (база) і `transcode/normalize=false` у v1; чи потрібні інші формати/перекодування? | Підтвердити перелік за можливостями Library; перекодування — окреме рішення, не в першій фазі. |
| D-6 | Дефолти matching/порогів auto-selection (§8.6), зокрема `auto_select_score=0.92`, `coverage=0.60`, `margin=0.08`, `review=0.65`, `weak=0.45` | Прийняти як початкові; калібрувати golden-тестами на реальних кейсах до production. |
| D-7 | Семантика `main.auto_import=false`/`library.auto_import=false` (режим manual-import `completed` + `not_requested`) та `queue.persist_queue=false` | Підтвердити; дефолти true. Можливо, заборонити false у production. |
| D-8 | Кредити й секрети: хто надає Spotify/YouTube/SoundCloud credentials; чи є Vault хоста; чи можна використовувати `cryptography` для `FernetVault`? | Не зберігати в репозиторії; використати Vault хоста, локальний Fernet — fallback з окремим ключем. |
| D-9 | Реалізовувати одразу YouTube/SoundCloud SearchProvider, чи спочатку ядро + Spotify + Direct? | Рекомендовано спочатку ядро+Spotify+Direct, потім опційні search-адаптери (менше зовнішніх ризиків). |
| D-10 | Чи додавати FK від `library_track_id` до таблиць Library і який тип ID? | Після появи реальної схеми Library; до того — непрозорий `VARCHAR(255)` без FK. |

**Джерела Spotify (перевірено 2026-12-23):** [Authorization](https://developer.spotify.com/personal/documentation/web-api/concepts/authorization) ·
[Client Credentials](https://developer.spotify.com/personal/documentation/web-api/concepts/client-credentials-flow) ·
[Access tiers](https://developer.spotify.com/personal/documentation/web-api/concepts/access-tiers) ·
[Quotas & Rate Limits](https://developer.spotify.com/personal/documentation/web-api/concepts/rate-limits-personal) ·
[Changelog Feb 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/february-2026) ·
[Mar 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/march-2026) ·
[Dec 2026](https://developer.spotify.com/personal/documentation/web-api/references/changes/december-2026) ·
[Scopes](https://developer.spotify.com/personal/documentation/web-api/concepts/scopes) ·
[Blog 2026-12-08](https://developer.spotify.com/blog/2026-12-08-updates-to-spotify-for-developers).
**SoundCloud:** [API Guide](https://developers.soundcloud.com/docs) ·
[API Terms](https://developers.soundcloud.com/docs/api/terms-of-use) · [Public APIs policy](https://help.soundcloud.com/hc/en-us/articles/115003446727-SoundCloud-Public-APIs).
**YouTube:** [search.list](https://developers.google.com/youtube/v3/docs/search/list) · [quota cost](https://developers.google.com/youtube/data/determine_quota_cost).
**Bandcamp:** [офіційний сайт](https://bandcamp.com/) (публічної API-документації пошуку не знайдено).
