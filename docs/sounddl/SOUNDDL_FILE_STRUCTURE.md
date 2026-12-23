# SoundDL — цільова структура каталогів і файлів

- Версія: 1.0 (Етап 2), 2026-12-23. **Це проєкт, а не перелік уже створених файлів.**
- Пов’язані документи: [Архітектура](SOUNDDL_ARCHITECTURE.md) · [База даних](SOUNDDL_DATABASE.md) · [REST API та WebSocket](SOUNDDL_API.md) · [План реалізації](SOUNDDL_IMPLEMENTATION_PLAN.md)

Позначки: `[P1]`, `[P2]`… — орієнтовна фаза реалізації з плану; `[host]` —
адаптер, який остаточно оформлюється після появи реального Soundage; `[gated]`
— створюється лише після відповідного рішення/офіційного доступу. Кожна
директорія-пакет Python має порожній або суто реекспортний `__init__.py`
(відповідальність: публічний API пакета; залежності: лише власні модулі);
окремо нижче вони не перелічені. Усі production-файли мають відповідати
напрямку залежностей §3.3 архітектури: presentation → application → domain
→ adapters; заборона зворотних імпортів.

## 1. Дерево (цільове)

```text
soundage/
├─ config/
│  ├─ sounddl.ini
│  └─ sounddl.providers.ini
├─ docs/sounddl/
│  ├─ SOUNDDL_ARCHITECTURE.md
│  ├─ SOUNDDL_FILE_STRUCTURE.md
│  ├─ SOUNDDL_DATABASE.md
│  ├─ SOUNDDL_API.md
│  ├─ SOUNDDL_IMPLEMENTATION_PLAN.md
│  └─ STAGE1_COMPATIBILITY_REPORT.md        (уже існує; не змінюється)
├─ modules/sounddl/
│  ├─ __init__.py
│  ├─ bootstrap.py
│  ├─ runtime.py
│  ├─ config/
│  │  ├─ __init__.py
│  │  ├─ settings.py
│  │  ├─ provider_settings.py
│  │  └─ loader.py
│  ├─ core/
│  │  ├─ __init__.py
│  │  ├─ clock.py
│  │  ├─ ids.py
│  │  ├─ errors.py
│  │  ├─ events.py
│  │  ├─ host.py
│  │  ├─ logging.py
│  │  ├─ pagination.py
│  │  ├─ redaction.py
│  │  ├─ secret_store.py
│  │  └─ url_guard.py
│  ├─ persistence/
│  │  ├─ __init__.py
│  │  ├─ base.py
│  │  ├─ models.py
│  │  ├─ session.py
│  │  ├─ repositories.py
│  │  └─ migrations/
│  │     ├─ __init__.py
│  │     └─ versions/
│  │        └─ 0001_sounddl_initial.py
│  ├─ spotify/
│  │  ├─ __init__.py
│  │  ├─ auth.py
│  │  ├─ cache.py
│  │  ├─ client.py
│  │  ├─ errors.py
│  │  ├─ models.py
│  │  ├─ normalizer.py
│  │  ├─ provider.py
│  │  ├─ rate_limit.py
│  │  ├─ url_parser.py
│  │  └─ resolvers/
│  │     ├─ __init__.py
│  │     ├─ albums.py
│  │     ├─ artists.py
│  │     ├─ playlists.py
│  │     └─ tracks.py
│  ├─ providers/
│  │  ├─ __init__.py
│  │  ├─ contracts.py
│  │  ├─ models.py
│  │  ├─ registry.py
│  │  ├─ manager.py
│  │  ├─ direct/
│  │  │  ├─ __init__.py
│  │  │  └─ provider.py
│  │  ├─ youtube/
│  │  │  ├─ __init__.py
│  │  │  ├─ provider.py
│  │  │  ├─ client.py
│  │  │  └─ normalizer.py
│  │  └─ soundcloud/
│  │     ├─ __init__.py
│  │     ├─ provider.py
│  │     ├─ client.py
│  │     └─ normalizer.py
│  ├─ search/
│  │  ├─ __init__.py
│  │  ├─ models.py
│  │  ├─ service.py
│  │  ├─ runner.py
│  │  ├─ engine.py
│  │  ├─ query_builder.py
│  │  ├─ dedupe.py
│  │  └─ cache.py
│  ├─ matching/
│  │  ├─ __init__.py
│  │  ├─ models.py
│  │  ├─ normalize.py
│  │  ├─ version_tags.py
│  │  ├─ scorer.py
│  │  ├─ policy.py
│  │  ├─ ranker.py
│  │  └─ explain.py
│  ├─ queue/
│  │  ├─ __init__.py
│  │  ├─ manager.py
│  │  ├─ worker.py
│  │  ├─ lease.py
│  │  └─ recovery.py
│  ├─ downloads/
│  │  ├─ __init__.py
│  │  ├─ service.py
│  │  ├─ engine.py
│  │  ├─ fetcher.py
│  │  ├─ retry.py
│  │  ├─ checkpoint.py
│  │  ├─ states.py
│  │  ├─ models.py
│  │  └─ errors.py
│  ├─ batches/
│  │  ├─ __init__.py
│  │  ├─ service.py
│  │  ├─ processor.py
│  │  ├─ progress.py
│  │  └─ models.py
│  ├─ audio/
│  │  ├─ __init__.py
│  │  ├─ inspector.py
│  │  ├─ ffprobe.py
│  │  ├─ decode_check.py
│  │  ├─ formats.py
│  │  ├─ hashing.py
│  │  ├─ models.py
│  │  └─ errors.py
│  ├─ metadata/
│  │  ├─ __init__.py
│  │  ├─ processor.py
│  │  ├─ reader.py
│  │  ├─ merger.py
│  │  ├─ mapping.py
│  │  ├─ models.py
│  │  └─ writers/
│  │     ├─ __init__.py
│  │     ├─ base.py
│  │     ├─ id3.py
│  │     ├─ flac.py
│  │     ├─ mp4.py
│  │     ├─ vorbis.py
│  │     └─ wav_id3.py
│  ├─ artwork/
│  │  ├─ __init__.py
│  │  ├─ manager.py
│  │  ├─ fetcher.py
│  │  ├─ validator.py
│  │  └─ models.py
│  ├─ storage/
│  │  ├─ __init__.py
│  │  ├─ manager.py
│  │  ├─ staging.py
│  │  ├─ paths.py
│  │  ├─ space.py
│  │  ├─ cleanup.py
│  │  └─ errors.py
│  ├─ library/
│  │  ├─ __init__.py
│  │  ├─ contracts.py
│  │  ├─ models.py
│  │  ├─ importer.py
│  │  ├─ duplicate.py
│  │  └─ host_adapter.py                    [host]
│  ├─ api/
│  │  ├─ __init__.py
│  │  ├─ router.py
│  │  ├─ dependencies.py
│  │  ├─ errors.py
│  │  ├─ schemas.py
│  │  └─ routes/
│  │     ├─ __init__.py
│  │     ├─ search.py
│  │     ├─ providers.py
│  │     ├─ downloads.py
│  │     ├─ batches.py
│  │     ├─ history.py
│  │     └─ queue.py
│  └─ ws/
│     ├─ __init__.py
│     ├─ endpoint.py
│     ├─ protocol.py
│     ├─ auth.py
│     ├─ connections.py
│     ├─ hub.py
│     ├─ dispatcher.py
│     └─ replay.py
└─ tests/sounddl/
   ├─ conftest.py
   ├─ support/ (див. §3)
   ├─ fixtures/ (див. §4)
   ├─ unit/ (див. §5)
   ├─ integration/ (див. §5)
   ├─ providers/ (див. §5)
   ├─ api/ (див. §5)
   └─ ws/ (див. §5)
```

Поза цільовим деревом не створюємо власного `alembic.ini`, engine, окремого
FastAPI app/uvicorn, `config/sounddl.secrets.ini`, `sounddl.db`, власної
таблиці треків Library. `main.py` та інші наявні файли Soundage не
змінюються цим етапом; підключення `bootstrap.register()` у composition root
хоста — окрема інтеграційна зміна в межах Host Integration Contract після
погодження.

## 2. Production-файли: призначення, відповідальність, залежності

### 2.1. Точка інтеграції, runtime, конфігурація

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `modules/sounddl/__init__.py` | Версія модуля; реекспорт єдиної публічної функції реєстрації (без побічних ефектів при import). | `bootstrap` (ліниво/реекспорт) |
| `bootstrap.py` | `[P1]` Composition root: приймає `HostServices` (router, auth, DB, lifecycle, Library, secret store, clock), вантажить і валідує конфіг, будує ProviderManager, `SoundDLRuntime`, монтує `api.router` і `ws.endpoint`, реєструє start/stop. Не містить бізнес-логіки; не створює app/сервер. | `config.loader`, `runtime`, `api.router`, `ws.endpoint`, `core.host`, `providers.registry`, `persistence.session` |
| `runtime.py` | `SoundDLRuntime`: створення/зупинка фонових корутин (SearchRunner, WorkerPool, BatchProcessor, OutboxDispatcher, OrphanCleaner/recovery), спільні `asyncio.Event` пробудження, graceful shutdown, один екземпляр на застосунок. | `queue.worker`, `search.runner`, `batches.processor`, `ws.dispatcher`, `storage.cleanup`, `queue.recovery`, `persistence.session` |
| `config/settings.py` | `[P1]` Pydantic-моделі всіх секцій `sounddl.ini`, дефолти, діапазони/крос-валідатори (§17 архітектури), незмінні typed-налаштування. | `pydantic` |
| `config/provider_settings.py` | `[P1]` Моделі секцій `spotify/direct/youtube/soundcloud` (`sounddl.providers.ini`), типи, межі, `SecretStr`, перевірка `${ENV}`-посилань без логування значень. | `pydantic`, `core.secret_store` (типи) |
| `config/loader.py` | `[P1]` Читання INI через `configparser`, env-підстановка, невідомі ключі → помилка, збір `Settings`+`ProviderSettings`; шляхи від `SOUNDDL_CONFIG`/`config/`. Не читає секрети у відкритому вигляді в логи. | `config.settings`, `config.provider_settings`, `core.errors` |
| `core/clock.py` | `[P1]` Протокол `Clock` (`now() -> datetime` UTC) + `SystemClock`; тестовий `FakeClock` у tests. | stdlib |
| `core/ids.py` | `[P1]` Генерація UUID, нормалізація/валідація UUID-рядків, хеш-ключі для cache/dedupe. | stdlib |
| `core/errors.py` | `[P1]` Базова ієрархія помилок SoundDL: `SoundDLError(code, safe_message, details)`; коди для API/провайдерів/домену; без прив’язки до HTTP. | stdlib |
| `core/events.py` | `[P2]` Перелік 11 доменних типів, структура event-payload, побудова outbox-записів (event_id/type/owner/batch/revision), без IO. | `core.errors`, `core.ids` |
| `core/host.py` | `[P1]` Протоколи/датакласи HIC: `HostServices`, `HostAuth`→`Principal`, `HostRouter`, `HostLifecycle`, посилання на `LibraryGateway`/`SecretStore` (через type-checking import, без циклів). | stdlib typing, `library.contracts` (TYPE_CHECKING) |
| `core/logging.py` | `[P1]` Фабрика логерів `sounddl.*`, адаптер до логера хоста, structured-поля (task_id, provider_id, error_code); ніколи не логує payload секретів. | `core.redaction` |
| `core/redaction.py` | `[P1]` Фільтр/функції редагування Authorization/Cookie/токенів/query-підписів/секретних ключів у рядках і dict; використовується логуванням і API-помилками. | stdlib |
| `core/pagination.py` | `[P2]` Keyset cursor encode/decode (base64url+JSON або HMAC-підпис), перевірка sort-полів, побудова `Page`; без БД-залежностей. | `core.errors` |
| `core/secret_store.py` | `[P2]` `SecretStore` протокол (get/put/delete), `EnvSecretStore`, `FernetVault` (умовна `cryptography`), `EphemeralMemoryVault` (лише dev/test). Шифрує refresh-токени/підписані URL; не повертає їх у repr/log. | stdlib, `cryptography` (optional), `core.errors` |
| `core/url_guard.py` | `[P2, P7]` Політика URL: схема/порт/userinfo, DNS-резолв усіх адрес, класифікація private/loopback/link-local/IPv6-mapped тощо, pinned-IP transport, ручний redirect-checker, ліміт стрибків. Використовується Direct, artwork, провайдерами. | stdlib `ipaddress/socket/urllib`, `httpx` (транспорт), `core.errors` |
| `persistence/base.py` | `[P2]` `SoundDLBaseMixin` (іменування обмежень/table args, `sounddl_`-префікс), generic helpers для metadata/типів; інтегрується з `Base` хоста через HIC, не створює власний Base. | SQLAlchemy, HIC DB |
| `persistence/models.py` | `[P2]` Усі ORM-моделі з [SOUNDDL_DATABASE.md](SOUNDDL_DATABASE.md): providers, accounts, search queries/targets/results/matches, batches/items, tasks, history, outbox, queue_control. CHECK/унікальності/індекси/FK; без бізнес-методів із IO. | `persistence.base`, SQLAlchemy |
| `persistence/session.py` | `[P2]` `DatabasePort`/`SessionScope`: отримання сесії хоста, `async with transaction()`, налаштування row-lock/dialect capability (SKIP LOCKED/partial index), event hooks; без створення engine. | SQLAlchemy, HIC DB, `core.clock` |
| `persistence/repositories.py` | `[P2]` Репозиторії/запити: Providers, ProviderAccounts, SearchQueries/Targets/Results/Matches, DownloadTasks, Batches/Items, History, Outbox, QueueControl. Інкапсулює SQL/ORM, повертає DTO/моделі; методи claim/оновлення стану з `lease_token`/`row_version`; не виконує мережу. | `persistence.models`, `persistence.session`, SQLAlchemy |
| `persistence/migrations/versions/0001_sounddl_initial.py` | `[P2]` Alembic-ревізія початкової схеми SoundDL у спільній гілці хоста; лише `sounddl_*`; downgrade не чіпає хост-таблиці. Реальний `env.py` належить хосту. | Alembic, metadata SoundDL, HIC DB |

### 2.2. Spotify Metadata Engine

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `spotify/url_parser.py` | `[P3]` Парсер офіційних Spotify URL/URI/ID; повертає `SpotifyRef(kind,id)` або `InvalidSpotifyRef`; відкидає зайві query/`si`, не робить мережу. | stdlib `urllib`, `core.errors` |
| `spotify/errors.py` | `[P3]` Ієрархія помилок Spotify (`Auth`, `AccessDenied`, `NotFound`, `RateLimited`, `QuotaExceeded`, `Unavailable`, `InvalidResponse`, `Network`) із `retryable`, `retry_after`. | `core.errors` |
| `spotify/models.py` | `[P3]` Pydantic-моделі лише потрібних полів Spotify-відповідей (track/album/artist/playlist/paged), DTO `SpotifyTrack/Album/Playlist/Artist`; без сирих секретів. | `pydantic`, normalizer |
| `spotify/auth.py` | `[P3]` `SpotifyAuthManager`: Client Credentials app-токен, optional Authorization Code user-токени; single-flight refresh, expiry margin, scope validation, 401→one refresh, `invalid_grant`→reauth_required; зберігає/читає токени через SecretStore/ProviderAccount. | `spotify.client`(token endpoint), `core.secret_store`, provider settings, `core.clock` |
| `spotify/client.py` | `[P3]` Тонкий async Web API клієнт: GET-запити, параметри, тайм-аути, Bearer від AuthManager, обробка статусів/Retry-After, заборона raw-body у логах, 401-повтор один раз. Не містить resolver-логіки. | `httpx`, `spotify.auth`, `spotify.errors`, `spotify.rate_limit`, `spotify.cache` |
| `spotify/rate_limit.py` | `[P3]` `SpotifyRateLimiter`: in-process pacing/bucket на credential scope, реєстрація cooldown із 429/Retry-After у Provider health; не вигадує числові квоти Spotify. | `core.clock`, provider settings, `persistence.repositories` (через callback/менеджер) |
| `spotify/cache.py` | `[P3]` In-memory TTL+LRU cache GET-відповідей із single-flight; ключі включають credential scope/account, endpoint, params; обмеження розміру; не зберігає приватні відповіді між власниками. | `core.clock`, stdlib |
| `spotify/normalizer.py` | `[P3]` Перетворення Spotify об’єктів у канонічні `TrackMetadata`/collection DTO; null/optional поля; вибір artwork; жодних вигаданих значень; нормалізація ISRC; `(None)`-безпека. | `spotify.models`, `core.ids` |
| `spotify/provider.py` | `[P3]` Адаптер `MetadataProvider` для Spotify: `fetch_track`, `fetch_album`, `fetch_artist`, `fetch_playlist`, `search_catalog`; capability `metadata` (search каталогу — частина metadata engine); **не реалізує DownloadProvider**. | `spotify.client`, resolvers, normalizer, `providers.contracts` |
| `spotify/resolvers/tracks.py` | `[P3]` `TrackResolver`: `GET /tracks/{id}` → нормалізований target + warning-и. | `spotify.client`, `spotify.normalizer` |
| `spotify/resolvers/albums.py` | `[P3]` `AlbumResolver`: album metadata + усі сторінки `/albums/{id}/tracks`; порядок/диск/номер; пропуск недоступних; список треків. | `spotify.client`, normalizer |
| `spotify/resolvers/artists.py` | `[P3]` `ArtistResolver`: профіль, genres/images, список альбомів (пагінація); не використовує видалений top-tracks; повертає лише доступні поля. | `spotify.client`, normalizer |
| `spotify/resolvers/playlists.py` | `[P3]` `PlaylistResolver`: metadata + пагінація `/playlists/{id}/items`; `snapshot_id`; null/local/недоступні → warnings; доступ/403→типізована помилка; ніколи не використовує видалений `/tracks`. | `spotify.client`, normalizer |

### 2.3. Provider contracts, реєстр та адаптери

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `providers/contracts.py` | `[P1/P4]` `Capability` (search/metadata/download), протоколи `SearchProvider`, `MetadataProvider`, `DownloadProvider`; типи `SearchRequest`, `ProviderContext`, `CredentialHandle`; контракт методів/помилок/скасування. | `typing.Protocol`, provider models, core.errors |
| `providers/models.py` | `[P4]` `ProviderDescriptor`, `ProviderCandidate`, `ProviderMetadata`, `DownloadPlan`, `DownloadStream`, `ProviderHealth`; нормалізовані DTO без ORM. | `pydantic`/dataclasses, spotify.models (типи TrackMetadata винести в core/models? див. примітку нижче) |
| `providers/registry.py` | `[P4]` Явна реєстрація фабрик адаптерів (spotify metadata, direct download, youtube/soundcloud search — за конфігом), порядок, fingerprint реєстру для cache key, перевірка унікальності id/capability; без ORM-запитів. | contracts, models, адаптери, config.provider_settings |
| `providers/manager.py` | `[P4]` `ProviderManager`: валідація enabled/credentials, створення адаптерів, upsert `sounddl_providers`, health/cooldown, вибір провайдерів за capability, паралельний пошук (gather/timeout), доступ до credential handle, оновлення статусу; API-публічні ProviderView. | registry, repositories, contracts, `core.clock`, config |
| `providers/direct/provider.py` | `[P4, P7]` `DirectUrlProvider`: лише `DownloadProvider`; `prepare` валідує URL через url_guard, повертає `DownloadPlan`; не індексує/не шукає; повертає streaming plan; секретні URL→SecretStore. | contracts, models, core.url_guard, config.provider_settings |
| `providers/youtube/client.py` | `[P13]` Тонкий клієнт офіційного YouTube Data API `search.list` із API key, timeout, мапінг помилок/квоти; не виконує download. | `httpx`, support settings, errors |
| `providers/youtube/normalizer.py` | `[P13]` Перетворення YouTube search items у `ProviderCandidate` (video id, title, channel, duration лише якщо є офіційно; availability unknown); без вигадування ISRC. | youtube client, contracts |
| `providers/youtube/provider.py` | `[P13]` `YouTubeSearchProvider` (`SearchProvider` only); вимкнений без API key; не реалізує DownloadProvider; нормалізує квоти/помилки; кешує результати на рівні Search Engine. | contracts, client, normalizer |
| `providers/soundcloud/client.py` | `[P13, gated]` OAuth2.1-клієнт (client credentials; optional rotating refresh tokens), search endpoint; дотримується лімітів; не викликає download/stream-URL. | `httpx`, `spotify.auth`-паттерн або власний TokenManager, `core.secret_store` |
| `providers/soundcloud/normalizer.py` | `[P13, gated]` SoundCloud tracks → `ProviderCandidate` (title, metadata_artist/user, duration, permalink_url, availability); не виставляє `download` capability. | soundcloud client, contracts |
| `providers/soundcloud/provider.py` | `[P13, gated]` `SoundCloudSearchProvider` only; `search_only=true`; **без DownloadProvider** (API Terms §Caching and Downloading); вимкнений за замовчуванням. | contracts, client, normalizer |

> **Примітка до типів.** Щоб уникнути циклу `spotify ↔ providers`,
> канонічні DTO `TrackMetadata`, `ProviderCandidate` тощо виносяться в
> `providers/models.py` (або окремий `core/domain.py` за бажанням
> реалізації); нормалізатор Spotify імпортує їх звідти. Напрямок залежностей:
> `providers.models ← spotify.normalizer`, не навпаки.
>
> `providers/bandcamp/` немає в дереві: офіційного публічного API пошуку не
> підтверджено, а downloader без офіційного інтерфейсу суперечив би §2.4.
> Коли з’явиться офіційний доступ (D-4), додаються
> `providers/bandcamp/{provider,client,normalizer}.py` і секція конфігу без
> змін ядра.

### 2.4. Search Engine і Track Matching

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `search/models.py` | `[P5]` Pydantic/dataclass DTO `SearchRequest`, `SearchOutcome`, `SearchWarning`, `TargetPlan`, статуси, `SearchView` domain (не HTTP-схема). | contracts, pydantic |
| `search/cache.py` | `[P5]` Побудова канонічного `cache_key` (owner,input_hash,options,registry fingerprint) і `input_hash`; нормалізація опцій; без IO. | `core.ids`, search.models |
| `search/query_builder.py` | `[P5]` Формування варіантів пошукових запитів із target (назва/артист/ver. суфікси, базові/додаткові, обмеження кількості); провайдер-агностичні suggestion-и, адаптер може уточнити. | search.models, matching.normalize |
| `search/dedupe.py` | `[P5]` Канонікалізація кандидатів, `dedupe_key`, об’єднання/усунення дублікатів у межах target; зберігає різних провайдерів окремо. | contracts, `core.ids` |
| `search/engine.py` | `[P5]` Ядро агрегованого пошуку: Spotify resolve → targets → query planning → ProviderManager.paralell/sequential → normalize/dedupe/persist → matching → persist evaluation → warnings/status; не працює з HTTP-схемами. | spotify.provider, providers.manager, matching, persistence.repositories, search.cache |
| `search/service.py` | `[P6]` Use cases API: створити/отримати пошук з кешем, отримати SearchView/target/matches із перевіркою owner, валідація `providers`/type; створює queued-запис, сигналить runner; не виконує мережу. | repositories, search.cache/models, providers.manager |
| `search/runner.py` | `[P6]` Фоновий обробник: claim SearchQuery за lease, виклик engine, оновлення status/leases/warnings, recovery прострочених; обмеження `search.max_concurrent`; після завершення pinned-batch → викликає BatchProcessor callback. | search.engine, persistence.repositories, queue.manager (lock/slots), `core.clock` |
| `matching/models.py` | `[P5]` Dataclass-и `MatchWeights`, `MatchingConfig`, `CriterionScore`, `MatchEvaluation`, `VersionRelation`, `Verdict`, `MatchFlag`. | pydantic/dataclasses |
| `matching/normalize.py` | `[P5]` Unicode-нормалізація, очищення назв/feat/маркетингових суфіксів, витяг базової назви, нормалізація виконавців/альбомів, кандидатів-токенів; не залежить від HTTP/БД. | stdlib `unicodedata/re`, `rapidfuzz` у scorer |
| `matching/version_tags.py` | `[P5]` Лексикон маркерів версій, класифікація `VersionProfile` (original/live/remix/remastered/acoustic/instrumental/cover/extended/other_derivative), порівняння множин, версія лексикону. | normalize, models |
| `matching/scorer.py` | `[P5]` Обчислення `raw` для ISRC, назви, виконавця, тривалості, альбому; `base_score`, `coverage`, `subscores`; rapidfuzz; жодних змін БД. | normalize, models, weight config |
| `matching/policy.py` | `[P5]` Версійні штрафи/стелі, flags, verdict-правила, auto-selection eligibility, margin/thresholds, перевірка suspicious; детермінована політика. | scorer, models, config |
| `matching/ranker.py` | `[P5]` Сортування кандидатів за (score, coverage, quality tie-break, provider priority), присвоєння rank, вибір top/runner-up для margin. | models, policy, providers.registry |
| `matching/explain.py` | `[P5]` Серіалізація `subscores`/`flags`/`weights_snapshot` для `TrackMatch`/API, людські пояснення кодів без зміни оцінки. | models, policy |

### 2.5. Черга й Download Engine

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `downloads/states.py` | `[P6/P8]` Джерело істини FSM: перелік дев’яти станів, таблиця переходів, дозволені дії для API, мапінг переходів на 11 типів подій, інваріанти lease/terminal. Без IO. | `core.errors` |
| `downloads/errors.py` | `[P6/P8]` `DownloadError`-ієрархія/коди: network, HTTP, unsupported format, insufficient storage, integrity, metadata, library; поля `retryable`, `reset_partial`, `retry_after`. | `core.errors` |
| `downloads/retry.py` | `[P6/P8]` Перетворення винятків/HTTP-статусів у `RetryDecision`, обчислення backoff+jitter, повага до Retry-After, ліміт спроб; ніколи не retry QUOTA_EXCEEDED. | states/errors, `core.clock`, config |
| `downloads/models.py` | `[P6/P8]` DTO задачі/прогресу/SelectionSnapshot; `DownloadPlan/DownloadStream` re-export із providers.models; валідація Snapshots; без ORM. | pydantic/dataclasses, providers.models |
| `downloads/checkpoint.py` | `[P8]` Атомарні checkpoint-оновлення прогресу/валідаторів із fencing `lease_token` і `row_version`; тротлінг; звірка розміру staging-файлу; викликає outbox-побудову; не виконує HTTP. | persistence.repositories, `core.clock`, `core.events` |
| `downloads/fetcher.py` | `[P8]` `Fetcher`: `DownloadProvider.open`/`prepare`, streaming запис chunk-ів, Range/If-Range, перевірка Content-Range/206/200/416, Accept-Encoding identity, ліміт байтів, SHA-256, cancel/pause cooperative, flush/fsync, повертає `FetchResult` або типізовану помилку. | `httpx` (через provider), core.url_guard (для direct), storage.paths, checkpoint, retry, config |
| `downloads/engine.py` | `[P9]` `DownloadEngine.run(task, lease)`: виконує pipeline download→validate→process→import→complete з перевірками flags між етапами, викликає AudioInspector, MetadataProcessor, LibraryImporter; фіналізує стан/history/outbox; кооперативне скасування; не володіє чергою. | fetcher, audio.inspector, metadata.processor, artwork.manager, library.importer, storage.manager, persistence.repositories, `core.events`, states |
| `downloads/service.py` | `[P9/P11]` Use cases API: create_from_match, create_direct, pause/resume/cancel/retry, soft_delete, get/list views; перевірка ownership/state через `states`; пише БД і bump-ить event-wake; не виконує HTTP/файлові операції. | repositories, states, models, `core.events`, `core.pagination` |
| `queue/lease.py` | `[P6/P9]` Видача/оновлення/перевірка lease-token, heartbeat-розклад, fencing-предикати для UPDATE; безплатний від стану черги. | `core.clock`, `core.ids`, repositories |
| `queue/manager.py` | `[P6/P9]` `QueueManager`: atomic claim під `sounddl_queue_control`, глобальний ліміт `max_concurrent`, priority/FIFO/`next_attempt_at`, виділення/звільнення слотів, wake-up події; працює з БД. | persistence.repositories, config, lease, `core.clock` |
| `queue/recovery.py` | `[P9]` Reclaim прострочених оренд, обробка pause/cancel flags перед відновленням, узгодження staging-файлів, скидання лічильників batch, orphan recovery; ідемпотентні операції; не робить HTTP. | repositories, states, storage.manager, `core.clock`, `core.events` |
| `queue/worker.py` | `[P9]` `WorkerPool`: scheduler-loop, локальні `asyncio.Task` на активні задачі, heartbeat tasks, передача в `DownloadEngine`, graceful shutdown, обробка винятків/логування; один worker pool на runtime-процес. | manager, engine, recovery, lease, runtime |

### 2.6. Пакети

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `batches/models.py` | `[P10]` DTO `BatchView`, `BatchItemView`, `BatchCounts`, `BatchProgress`, `SelectionResult`; статуси/переходи як константи; без ORM. | pydantic/dataclasses, downloads.models |
| `batches/progress.py` | `[P10]` Перерахунок похідного статусу/лічильників/progress із item-ів і задач у межах переданої сесії; правило `awaiting_confirmation` vs `active`; узгодження з БД-таблицею. | repositories, models |
| `batches/service.py` | `[P10/P11]` Use cases API: створити batch, list/get/items, select match, retry-failed, cancel; перевірка ownership/state, створення задачі для item, outbox; не резолвить HTTP-колекції самостійно. | repositories, progress, downloads.service, models |
| `batches/processor.py` | `[P10]` `BatchProcessor`: claim resolving-batch за lease; резолв колекції Spotify → pinned SearchQuery/targets/items; після завершення пошуку auto-selection → створення задач; обробка skipped_duplicates/уже імпортованих; recovery/ідемпотентні upsert; не має власного пулу завантажень. | spotify.resolvers, search.service/runner callback, library.duplicate, downloads.service, repositories, lease |

### 2.7. Audio, Metadata, Artwork

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `audio/errors.py` | `[P8]` `AudioInspectionError`/коди: ffprobe_missing, invalid_format, no_audio_stream, decode_failed, duration_mismatch, timeout. | `downloads.errors`/core.errors |
| `audio/models.py` | `[P8]` `AudioInspection`: format, codec, duration_ms, bitrate, sample_rate, channels, bits_per_sample, size_bytes, hashes, warnings; Pydantic dataclass. | pydantic/dataclasses |
| `audio/formats.py` | `[P8]` Таблиця дозволених контейнерів/кодеків/magic-сигнатур, `allowed_formats` з конфігу, перевірка сумісності з Library capabilities; не завантажує нічого. | config, HIC Library capability |
| `audio/ffprobe.py` | `[P8]` Async-запуск FFprobe фіксованими аргументами (без shell), JSON-парсинг потрібних полів, тайм-аут, обмеження stderr, коди помилок. | stdlib asyncio/subprocess, errors/models |
| `audio/decode_check.py` | `[P8]` Повна перевірка декодування FFmpeg у null-muxer без перекодування, тайм-аут/скасування; не змінює файл. | stdlib subprocess, ffprobe, errors |
| `audio/hashing.py` | `[P8]` Потоковий SHA-256 файлу/потоку, порівняння з очікуваним, обчислення `source_sha256`/`final_sha256`; без буферизації всього файлу в пам’ять. | stdlib hashlib, storage.paths |
| `audio/inspector.py` | `[P8]` Оркестрація перевірки: magic/format → ffprobe → (detect_corruption) decode_check → duration vs target → sha256 → `AudioInspection`; повертає типізовані помилки, не пише БД. | ffprobe, decode_check, formats, hashing, models |
| `metadata/models.py` | `[P10]` `CanonicalTags`, `ExistingTags`, `TagMergePlan`, `TagWriteOutcome`, `ArtworkAsset` (без raw bytes у repr/log); Pydantic/dataclass. | pydantic/dataclasses |
| `metadata/reader.py` | `[P10]` Читання наявних тегів Mutagen для підтримуваних форматів → `ExistingTags` (невідомі поля зберігаються як opaque), визначення наявної обкладинки без декодування зайвих даних. | mutagen, models, format detection |
| `metadata/merger.py` | `[P10]` Чиста політика merge з §12.2: preserve_existing, fill-missing, conflicts → warnings, ніколи не видаляє некеровані поля; повертає `TagMergePlan`. | models, config |
| `metadata/mapping.py` | `[P10]` Відображення `CanonicalTags` ↔ поля конкретного формату (ID3 frames, Vorbis comments, MP4 atoms, ISRC freeform, track/disc totals); без IO. | models, writer modules constants |
| `metadata/writers/base.py` | `[P10]` Протокол/базовий клас writer-а: `write(path, merge_plan, artwork?, options) -> outcome`; контракт атомарності/збереження невідомих тегів; реєстр writer-ів. | mutagen, models, metadata.errors (у core.errors) |
| `metadata/writers/id3.py` | `[P10]` Mutagen ID3 writer для MP3: керовані frames, APIC, збереження невідомих frames/наявної major-версії; працює лише з working-копією. | mutagen, mapping, base |
| `metadata/writers/flac.py` | `[P10]` FLAC Vorbis comments + Picture block writer; preserve vendor/unknown comments; no audio touch. | mutagen, mapping, base |
| `metadata/writers/mp4.py` | `[P10]` MP4/M4A atoms/freeform ISRC/covr writer; збереження невідомих atom-ів; працює на working-копії. | mutagen, mapping, base |
| `metadata/writers/vorbis.py` | `[P10]` Ogg Vorbis/Opus Vorbis-comment writer + `METADATA_BLOCK_PICTURE`; зберігає інші comments. | mutagen, mapping, base |
| `metadata/writers/wav_id3.py` | `[P10]` WAV ID3-chunk writer, якщо підтримує встановлений Mutagen; інакше повертає `TagWriteUnsupported` для політики processor-а. | mutagen, mapping, base |
| `metadata/processor.py` | `[P10]` Оркестрація: reader → merge (target/candidate/user hints) → вибір writer за форматом → запис у working-копію → повторна перевірка/хеш → атомарна підміна; повертає `ProcessingResult`/warnings. Не виконує artwork-запитів напряму. | reader, merger, writers, artwork.manager, storage, audio.inspector |
| `artwork/models.py` | `[P10]` `ArtworkCandidate`, `ArtworkAsset` (дані/тип/розмір/url хіба що metadata), `ArtworkFetchResult`; без секретів. | pydantic/dataclasses |
| `artwork/validator.py` | `[P10]` Перевірка MIME/сигнатури JPEG/PNG/WebP, ліміт `max_artwork_bytes`, розумне ім’я; не декодує важкі зображення/Pillow не потрібен. | stdlib, config, errors |
| `artwork/fetcher.py` | `[P10]` Async завантаження artwork через httpx з окремими тайм-аутами, HTTPS-only, ручні redirects/url_guard, обмежений in-memory кеш; не використовує credentials. | httpx, core.url_guard, validator, models, clock |
| `artwork/manager.py` | `[P10]` Вибір кандидата з metadata (найближчий розмір до config), виклик fetcher, повернення `ArtworkAsset` або non-fatal warning; не пише теги сам. | fetcher, validator, config, models |

### 2.8. Storage, Library, API, WebSocket

| Файл | Призначення / відповідальність | Залежить від |
|---|---|---|
| `storage/errors.py` | `[P6/P8]` Коди `invalid_temp_dir`, `insufficient_storage`, `path_escape`, `temp_missing`, `cleanup_failed`. | `core.errors` |
| `storage/paths.py` | `[P6/P8]` Чисті функції безпечних відносних шляхів staging (`<uuid>/source.part`, `working.<ext>`), containment/`resolve()`-перевірка, sanitize format-extension, відмова від symlink-шляхів; Library-шляхів не торкається. | pathlib, config, errors |
| `storage/staging.py` | `[P6/P8]` `StagingArea`/`TaskWorkspace`: створення каталогу задачі з правами, atomic rename/flush/fsync helpers, перехід part→source→working, видалення каталогу, звірка `stat.size`; жодних DB-операцій. | paths, stdlib `os/pathlib`, errors |
| `storage/space.py` | `[P6/P8]` Перевірка вільного місця (`shutil.disk_usage`) на temp-томі, резерв `min_free_space_mb`, оцінка потреби; повертає типізований результат. | stdlib, config |
| `storage/cleanup.py` | `[P12]` `OrphanCleaner`: сканування temp-каталогів, видалення сиріт за `orphan_grace_hours` і тих, що належать скасованим/видаленим задачам; ніколи не ходить поза `temporary_dir`; не видаляє Library. | staging, repository, clock, config |
| `storage/manager.py` | `[P6/P8]` Фасад: виділити workspace задачі, перевірити/звірити temp-файл, атомарно підмінити working→source, cleanup on success/cancel/failure за конфігом; викликається engine/processor; не володіє Library-станом. | staging, space, cleanup, paths, config |
| `library/models.py` | `[P10]` `ImportRequest`, `ImportResult`, `DuplicateQuery`, `DuplicateMatch`, `LibraryTrackRef` (непрозорі id), `LibraryCapabilities`; без ORM-моделей Library. | pydantic/dataclasses |
| `library/contracts.py` | `[P10]` `LibraryGateway` Protocol з методами `find_duplicate`, `find_import`, `import_audio`, `capabilities`; опис семантики ідемпотентності/помилок (`DuplicateConflict`, `ImportFailed`, `UnsupportedByLibrary`). | library.models |
| `library/duplicate.py` | `[P10]` Політика дублікатів SoundDL: запит до gateway + перевірка history; вирішення `skip_duplicates`; формування metadata-ключа; не містить SQL-таблиць Library. | contracts/models, repositories(history), config |
| `library/importer.py` | `[P10/P11]` `LibraryImporter`: перед імпортом `find_import(task_id)`; виклик `import_audio` з idempotency key; обробка duplicate/conflict/retryable; повертає `ImportOutcome`; ніколи не пише Library-таблиці чи Library-шляхи. | contracts, models, duplicate |
| `library/host_adapter.py` | `[host, P11]` Реалізація `LibraryGateway` для справжнього Soundage: знаходить Library service хоста, мапить ID/помилки, виконує атомарний імпорт/дублювання. Єдиний файл, який імпортує модулі Library хоста; конкретний код неможливий до появи хоста. | host Library API, library.contracts |
| `api/router.py` | `[P6/P11]` Створює `APIRouter(prefix="/api/v1/sounddl")`, підключає route-модулі, tags/openapi metadata; без бізнес-логіки. | FastAPI, routes.* |
| `api/dependencies.py` | `[P6/P11]` FastAPI dependencies: HostAuth principal, session scope/UoW, сервіси з runtime container; перевірка `owner_id`; ніяких глобальних singleton-сервісів поза composition root. | `core.host`, persistence.session, services |
| `api/errors.py` | `[P6/P11]` Мапінг `SoundDLError`/provider errors → HTTP-статус, стабільний error-envelope, request_id; не розкриває stacktrace/секрети. | FastAPI, core.errors, core.redaction |
| `api/schemas.py` | `[P6/P11]` Pydantic request/response моделі для всіх маршрутів (SearchView, MatchView, DownloadTaskView, BatchView, ProviderView, HistoryView, controls, pagination), `extra=forbid` для команд, alias-и полів. | pydantic, domain DTOs |
| `api/routes/search.py` | `[P6]` `GET /search`, `/search/{id}`, `/targets`, `/targets/{target_id}/matches`; викликає search.service, мапить у SearchView/MatchView. | schemas, dependencies, search.service |
| `api/routes/providers.py` | `[P11]` `GET /providers`, `/providers/{id}`, `/providers/{id}/status`; використовує ProviderManager/репозиторій; не викликає зовнішні API. | provider manager, schemas, dependencies |
| `api/routes/downloads.py` | `[P11]` `POST /downloads` (union match/album/playlist/direct публічне створення), `GET /downloads`, `GET /downloads/{id}`, pause/resume/cancel/retry/DELETE; делегує downloads.service/batches.service; перевірка ownership. | services, schemas, dependencies |
| `api/routes/batches.py` | `[P11]` `GET /batches`, `GET /batches/{id}`, `/items`, select, retry-failed, cancel; делегує batches.service. | batches.service, schemas, dependencies |
| `api/routes/history.py` | `[P11]` `GET /downloads/history` (реєструється до `/downloads/{id}`); читає history repository, cursor/filter, HistoryView. | repositories, schemas, pagination |
| `api/routes/queue.py` | `[P11]` `GET /queue` — поточний знімок ліміту/активних/queued через QueueManager/repository. | queue.manager, repositories, schemas |
| `ws/protocol.py` | `[P11]` Pydantic/JSON-схеми protocol-повідомлень (`connection.ready`, ping/pong, resync.required, error, filter) та event-envelope; валідація клієнтських повідомлень; список 11 типів. | pydantic, core.events |
| `ws/auth.py` | `[P11]` Автентифікація handshake через HostAuth (cookie/header), повернення Principal; жодних query-токенів; close-code політики. | core.host, FastAPI/WebSocket, logging |
| `ws/connections.py` | `[P11]` `Connection`/`ConnectionRegistry`: send-черга з обмеженням, slow-consumer політика, last-seen/heartbeat, фільтри (download_ids/batch_ids), close/cleanup; не читає outbox напряму. | asyncio, protocol |
| `ws/hub.py` | `[P11]` `WebSocketHub`: керування локальними підключеннями, broadcast(event) із ownership/filter, replay-vs-live cursor, надсилання protocol-повідомлень; не має бізнес-логіки. | connections, protocol, time/clock |
| `ws/replay.py` | `[P11]` Вибірка outbox-подій для конкретного з’єднання: `id > since`, owner/filter, limit, перевірка retention; повертає events + cursor/причину resync. | outbox repository, core.events, protocol |
| `ws/dispatcher.py` | `[P11]` `OutboxDispatcher`: періодично читає `sounddl_outbox_events` за локальним cursor-ом кожного процесу, передає в hub, init cursor на MAX(id), обробка помилок/повторів; не робить `published_at` глобально. | repositories, hub, config, clock |
| `ws/endpoint.py` | `[P11]` FastAPI/Starlette WebSocket route `/ws/v1/sounddl`: auth → accept → реєстрація → optional replay → live receive loop (ping/filter) → cleanup; жодної бізнес-логіки. | ws.auth, hub, connections, replay, protocol |

### 2.9. Файли поза пакетом (цільові, ще не створені)

| Файл | Призначення / відповідальність | Залежно від / примітка |
|---|---|---|
| `config/sounddl.ini` | `[P1]` Загальні налаштування за замовчуванням із §17.1 архітектури (копія прикладу в doc). Валідується loader-ом; секретів не містить. | config.loader |
| `config/sounddl.providers.ini` | `[P1]` Провайдер-секції з `${ENV}`-посиланнями; приклад §17.2. Реальні секрети — лише env/vault. | config.provider_settings |
| `docs/sounddl/SOUNDDL_ARCHITECTURE.md` | Архітектура (цей етап). | — |
| `docs/sounddl/SOUNDDL_FILE_STRUCTURE.md` | Цей документ. | — |
| `docs/sounddl/SOUNDDL_DATABASE.md` | Модель даних. | — |
| `docs/sounddl/SOUNDDL_API.md` | REST/WS контракт. | — |
| `docs/sounddl/SOUNDDL_IMPLEMENTATION_PLAN.md` | Фази/тести/критерії виходу. | — |
| `docs/sounddl/STAGE1_COMPATIBILITY_REPORT.md` | Уже створений звіт Етапу 1; не змінюємо. | — |
| `tests/` (root) | `[P1]` Test package для `tests/sounddl/...`; може вже існувати в хості — використати його конвенції. | pytest |
| `migrations/env.py` (хост) | **Не створює SoundDL.** Хост підключає metadata SoundDL/ревізію до своєї Alembic-гілки; це інтеграційна зміна хоста, не дубль міграційної інфраструктури. | Alembic хоста |

## 3. Тестові допоміжні файли (`tests/sounddl/`)

| Файл | Призначення / відповідальність |
|---|---|
| `conftest.py` | Спільні pytest-фікстури: `Settings`/provider settings для тестів, тимчасова temp-тека, тестова БД (SQLite in-memory; маркер `postgres` для CI), `FakeClock`, тестовий FastAPI app із `bootstrap.register` та dependency overrides, runtime з вимкненими фоновими loop-ами/керованими task-ами, ізоляція між тестами. |
| `support/clock.py` | `FakeClock` (advance/sleep-контроль), допоміжні time-функції. |
| `support/db.py` | Створення engine/sessionmaker, застосування `sounddl`-міграцій, очищення таблиць, утиліти для оздоблення станів; діалект-специфічні перевірки (partial unique/row locks). |
| `support/host.py` | `FakeHostServices`, `FakeAuth` (principal header/overrides), `TestHostApp` (роутер + WS), `FakeLifecycle`; реалізація HIC для тестів. |
| `support/library.py` | `InMemoryLibraryGateway`: реалістичний контракт `find_duplicate`/`find_import`/`import_audio` з idempotency-key, керованими помилками та дублікатами. |
| `support/http.py` | `httpx.MockTransport`-и для Spotify/YouTube/SoundCloud/довільних URL: сторінкові відповіді, 429 Retry-After/QUOTA_EXCEEDED, 401, 403, 5xx, timeout; fake streaming із Range-підтримкою/без неї, ETag/If-Range, обриви, зміна ресурсу; fake DNS resolver для url_guard. |
| `support/audio.py` | Генерація/підготовка тестових аудіо (короткі тонові MP3/FLAC/M4A/OGG/Opus/WAV через FFmpeg), пошкоджені/обрізані варіанти, обчислення очікуваних хешів; не комітить copyrighted музику. |
| `support/factories.py` | Фабрики `TrackMetadata`, `ProviderCandidate`, `DownloadTask`, `DownloadBatch`, `TrackMatch`, опцій із розумними дефолтами, зручні для табличних тестів. |

## 4. Фікстури (`tests/sounddl/fixtures/`)

| Файл | Зміст / призначення |
|---|---|
| `spotify_track.json` | Мінімальна валідна Spotify track-відповідь із ISRC/artists/album/images; окремі варіанти без ISRC — у `test_spotify_normalizer.py`. |
| `spotify_album.json` | Album metadata + tracks-page 1. |
| `spotify_album_tracks_page2.json` | Друга сторінка альбому для пагінації/порядку disc/track. |
| `spotify_playlist.json` | Playlist metadata з `snapshot_id`, owner, images. |
| `spotify_playlist_items_page1.json`, `spotify_playlist_items_page2.json` | Сторінки `/items`; містить нормальний трек, повтор, `null`/недоступний item, local track (щоб тести перевірили пропуск із warnings). |
| `spotify_artist.json` | Artist metadata (лише поля, які повертає API; без припущень про видалені popularity/followers). |
| `spotify_search_text.json` | `GET /search` для text: tracks/albums/playlists/artists. |
| `spotify_errors.json` | Приклади 401/403 insufficient_scope/404/429 rate limit/429 QUOTA_EXCEEDED/5xx; значення Retry-After. |
| `youtube_search.json` | `search.list` відповідь із video snippets. |
| `soundcloud_search.json` | SoundCloud search tracks із access levels (`playable`/`preview`/`blocked`) — лише для SearchProvider. |
| `../../../fixtures/audio/README.md` | Генерація тестових аудіофайлів (`ffmpeg` команди) та політика: жодних захищених/чужозамовлених аудіофайлів у репозиторії. Бінарні зразки генеруються в temp-тека тестів, не комітяться. |

Усі JSON-фікстури — **синтетичні/санітизовані**, не справжні персональні дані
й не повна копія пропрієтарних відповідей. Вони відповідають актуальним на
2026-12-23 офіційним формам (зокрема `/playlists/{id}/items`); тести на
неочікувані поля перевіряють толерантність до майбутніх змін API (зайві поля
ігноруються Pydantic-моделями, обов’язкові — перевіряються).

## 5. Тестові файли: що покривають

Шляхи нижче — від `tests/sounddl/`. Усі unit-тести залежать від pytest і
`support/*`; integration — додатково від тестової БД, `support.host`,
`support.http`; API/WS — від тестового FastAPI app. Конкретні залежності
позначені у призначенні. Усі зовнішні API — через mock-транспорт, **жоден
CI-тест не ходить у реальну мережу**.

### 5.1. `unit/`

| Файл | Що перевіряє |
|---|---|
| `test_config.py` | Дефолти, парсинг INI, діапазони, `extra`-помилки, несумісні комбінації (transcode/normalize/audio_only), ${ENV} для несeкретів, redaction секретів у repr/log. |
| `test_state_machine.py` | Усі дозволені переходи, заборонені дії, термінальні стани, pause/cancel flags, mapping на 11 подій. |
| `test_retry.py` | Класифікація помилок, backoff/jitter, Retry-After, max attempts, QUOTA_EXCEEDED без retry, reset_partial. |
| `test_url_guard.py` | Схеми, userinfo, приватні/loopback/link-local/CGNAT/IPv6-mapped, DNS rebinding, redirects (https→http, private), max redirects, allowlist. |
| `test_redaction.py` | Authorization/Cookie/токени/query-підписи у рядках, dict, винятках. |
| `test_spotify_url_parser.py` | open.spotify.com (у т.ч. /intl-xx/), URI, raw ID, type, query si, невалідні/чужі хости. |
| `test_spotify_normalizer.py` | Track/album/artist/playlist → TrackMetadata, відсутні поля, ISRC, artwork, ніяких вигаданих значень. |
| `test_spotify_auth.py` | Client Credentials token, expiry, single-flight, 401-refresh-once, user OAuth invalid_grant → reauth; секрети не витікають. |
| `test_spotify_client_errors.py` | 429 rate vs QUOTA, Retry-After, 403 scope, 404, 5xx/timeout, malformed JSON; кеш/ліміти. |
| `test_matching_normalize.py` | Unicode NFKC/casefold, feats, version-суфікси, пунктуація, виконавці, альбом, ISRC. |
| `test_matching_versions.py` | Усі 8 класів + other_derivative, комбінації, ремастер, регістри маркерів, лексикон. |
| `test_matching_scorer.py` | Кожен критерій окремо, N/A renormalization, coverage, weights sum, subscores, Symmetry/межі. |
| `test_matching_policy.py` | Verdict-пороги, flags, auto eligibility, margin/ties, blocked flags, `user_selected_weak`, ranking/tie-breakers. |
| `test_metadata_merge.py` | Таблиця §12.2: preserve true/false, fill missing, conflicts→warnings, unknown поля зберігаються. |
| `test_metadata_writers.py` | Round-trip тегових операцій на згенерованих MP3/FLAC/M4A/OGG/Opus/WAV (Mutagen), збереження невідомих тегів; може залежати від FFmpeg-фікстур. |
| `test_artwork.py` | Вибір розміру, MIME/magic, ліміт байтів, невдачі=warning, кеш. |
| `test_storage_paths.py` | Containment, `..`, symlink, заборонені імена, детерміновані шляхи. |
| `test_audio_formats.py` | Таблиця формат/кодек/magic, allowed_formats-перевірка. |
| `test_pagination.py` | Cursor encode/decode, невалідний cursor, межі limit. |

### 5.2. `integration/`

| Файл | Що перевіряє |
|---|---|
| `test_migrations.py` | Upgrade з порожньої БД: усі таблиці/CHECK/FK/індекси; downgrade SoundDL не чіпає хост-таблиці; повторне застосування idempotent. |
| `test_repositories.py` | CRUD, унікальності, FK-каскади/SET NULL, soft-delete vs history, TTL-очищення search, pinned. |
| `test_outbox_atomicity.py` | Rollback стану → немає outbox; успішний перехід → рівно одна подія з правильним revision; порядок id. |
| `test_spotify_resolvers.py` | Повний track/album/playlist/artist-резолв на mock-фікстурах: пагінація, snapshot_id, null/local пропуск, порядок disc/track. |
| `test_search_engine.py` | Текст/URL/ID, кілька провайдерів, паралельність/послідовність, dedupe, ranking, default_limit, partial/failed status, warnings. |
| `test_search_runner_recovery.py` | Claim/lease, прострочений running → queued/re-run, ідемпотентний upsert, повторний запуск не дублює matches; pinned batch. |
| `test_download_direct.py` | Створення direct-задачі, повний pipeline з mock HTTP/FFprobe/Mutagen/fake Library (реальні тимчасові файли). |
| `test_range_resume.py` | Resume після pause/краху: 206, 200-fallback, 416, ETag/If-Range, обрив посередині, пошкоджений partial, resource changed → restart; progress checkpoints. |
| `test_queue_concurrency.py` | Не більше `max_concurrent` глобально (два конкуруючі worker-и), priority/FIFO, `next_attempt_at`, звільнення слоту pause/validate/etc. |
| `test_queue_recovery.py` | Reclaim прострочених lease у downloading/validating/processing/importing, pause/cancel flags перед recovery, max attempts → failed, restart runtime читає чергу з БД. |
| `test_retry_backoff.py` | Повний цикл fail→queued→started, attempts, next_attempt_at, Retry-After, виснаження → failed/history. |
| `test_batch_album.py` | Повний альбом: порядок/disc/track, auto-вибір, незалежні збої, counts/status. |
| `test_batch_playlist.py` | Повний плейлист: повтори→skipped_duplicate, вже імпортовані→skip, порядок, нульові елементи, awaiting_confirmation, select/retry-failed/cancel. |
| `test_batch_recovery.py` | Перезапуск під час resolving/active/awaiting, продовження без дублювання задач/items. |
| `test_audio_inspector.py` | Реальні згенеровані формати: metadata/тривалість/бітрейт; обрізаний/пошкоджений файл, неаудіо, невідповідність тривалості target, cancel/decode timeout. |
| `test_metadata_processor.py` | Наскрізна обробка на файлах: теги/artwork у копії, збереження оригіналу, повторна перевірка, rollback working-копії при помилці. |
| `test_library_import.py` | Idempotency key: успіх, повтор після «падіння» між імпортом і commit, `find_import`, DuplicateConflict, ImportFailed retryable. |
| `test_duplicate_detection.py` | Pre-check за Spotify ID/ISRC/history, post-check за hash, stale history, skip_duplicates false. |
| `test_orphan_cleanup.py` | Заборонені області, grace hours, не видаляє активні/невідомі молоді каталоги, cleanup success/cancel/failure. |
| `test_provider_status.py` | Health transitions/cooldown після 429/quota/auth; providers отримують enabled/priority; невдалий провайдер не валить module. |
| `test_architecture_boundaries.py` | Імпорт-напрямки/цикли (AST/import-linter): domain не залежить від FastAPI/SQLAlchemy; providers не залежать від api; один composition root. |
| `test_runtime_lifecycle.py` | Start/stop runtime, graceful shutdown, скасування фонових loop-ів, відсутність «сирітських» tasks; повторний start заборонений. |

### 5.3. `providers/`

| Файл | Що перевіряє |
|---|---|
| `test_provider_contract.py` | Спільний набір контрактних тестів для адаптерів: capabilities справді реалізовані, лише вони; типи/помилки/тайм-аути/cancel; жодних вигаданих полів; ProviderDescriptor. |
| `test_direct_provider.py` | URL allow/deny, scheme, redirect, streaming plan, Range metadata; не має Search/Metadata capability. |
| `test_youtube_provider.py` | Офіційний search.list-запит/парсинг, квота/помилки, відсутність download-методу, API key не логується. |
| `test_soundcloud_provider.py` | OAuth token client credentials/refresh, search-нормалізація, `downloadable=false`/відсутній DownloadProvider, вимкнений без credentials. |
| `test_spotify_provider.py` | MetadataProvider реалізує лише metadata/catalog; ніколи не оголошує download; помилки доступу. |

### 5.4. `api/` і `ws/`

| Файл | Що перевіряє |
|---|---|
| `api/test_search_api.py` | GET /search кеш/202/400/422/503, Location, GET id/targets/matches, пагінація/refused states, partial. |
| `api/test_providers_api.py` | GET providers/list/detail/status; відсутність секретів/неіснуючі id. |
| `api/test_downloads_api.py` | POST match/album/playlist/direct: коди 201/202, Location, views; GET list/id, фільтри/cursor, history-роут не перехоплюється UUID. |
| `api/test_download_control_api.py` | pause/resume/cancel/retry/delete у всіх станах, 409/202/204/404, ідемпотентність, поля flags, ownership. |
| `api/test_batches_api.py` | list/detail/items, select → 201, already_selected/not_ready, retry-failed/no_failed_items, cancel. |
| `api/test_history_api.py` | history після completed/failed/cancelled/skipped_duplicate, фільтри/час/пагінація, збереження після DELETE. |
| `api/test_queue_api.py` | GET /queue: реальний порядок priority/next_attempt_at/created_at, ліміти. |
| `api/test_validation_and_errors.py` | Усі error-envelope/коди, невідомі поля, invalid UUID/cursor/CSV, max limit, 405/500-приховування. |
| `api/test_auth_ownership.py` | Без auth→401; чужий resource→404 на всіх GET/POST/DELETE; owner isolation search/history/task/batch; admin policy. |
| `ws/test_ws_auth.py` | Відсутня auth→закриття/401; cookie/header principal; відмова токену з query. |
| `ws/test_ws_events.py` | Кожен із 11 типів: конверт, event_id/revision, data-поля, порядок, емісія після commit, однаковий стан у БД. |
| `ws/test_ws_reconnect_replay.py` | since/Last-Event-ID, межі retention, replay_limit→resync, новий клієнт без since, курсор після reconnect, дублікати. |
| `ws/test_ws_authorization.py` | Фільтр не пропускає чужі події; owner_id не підробляється; batch_id-filter; адмінська роль. |
| `ws/test_ws_slow_consumer.py` | Backpressure/overflow: пропуск progress→resync, state-події не губляться без вказівки, повільний клієнт не блокує hub/runtime. |

## 6. Порядок створення й володіння файлами

- У Phase 0 нічого з §2–5 не створюється, крім (за окремим дозволом)
  оновлення цих документів.
- Файли створюються фазами [P…] згідно з [планом](SOUNDDL_IMPLEMENTATION_PLAN.md);
  порожні `__init__.py` — разом із першим модулем пакета.
- `docs/sounddl/STAGE1_COMPATIBILITY_REPORT.md` не змінюється. Інші наявні
  файли проєкту (порожній `main.py`, `.venv`) не змінюються на Етапі 2 і не
  перезаписуються під час реалізації без окремої інтеграційної зміни.
- Після появи реального Soundage: `library/host_adapter.py` та wiring у
  composition root хоста пишуться першими; до того їх замінюють тестові
  адаптери, а не вигадані «універсальні» Library.

## 7. Гігієна імен і заборонені структури

- Ніяких `services.py`-божеств: кожен сервіс має окрему відповідальність і
  залежності, перелічені вище. `persistence/repositories.py` може бути
  розбитий на кілька repository-файлів за бажанням реалізації без зміни
  контрактів — це внутрішня організація, не архітектурна зміна.
- Заборонено: `modules/sounddl/db.py` (окремий engine), власний Alembic
  `env.py`, власний `app = FastAPI()`/uvicorn process, `celery`/`redis`
  клієнти, `yt_dlp`/`spotdl`, таблиці `tracks/albums/artists` у префіксі
  `sounddl_`, прямий імпорт Library-моделей хоста поза `library/host_adapter.py`.
- Доменні DTO не імпортують ORM. API-схеми не повертають ORM-об’єкти
  напряму. Перевірки ownership — на межі сервісу, не лише в UI.
- Тести й документація не містять реальних секретів/персональних даних;
  секрети в прикладах — лише назви env-змінних.
