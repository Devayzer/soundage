# SoundDL — модель даних і інтеграція з базою Soundage

- Версія документа: 1.0 (Етап 2, 2026-12-23)
- Статус: проєктна специфікація; реалізації ще немає.
- Пов’язані документи: [Архітектура](SOUNDDL_ARCHITECTURE.md), [REST API та WebSocket](SOUNDDL_API.md), [Структура файлів](SOUNDDL_FILE_STRUCTURE.md), [План реалізації](SOUNDDL_IMPLEMENTATION_PLAN.md).

> **Важлива умова.** У репозиторії Soundage на Етапі 1 не знайдено ні коду, ні
> ORM, ні міграцій. Нижче наведена **цільова модель**, розрахована на основну
> БД Soundage. Конкретний діалект, назва metadata/Alembic-гілки, тип первинних
> ключів бібліотеки та спосіб відкриття сесій мають бути підтверджені
> контрактом хоста до Phase 2 плану реалізації. Жодна таблиця не створює
> окремої БД або другої системи зберігання музики.

## 1. Принципи

1. **Одна база.** Усі таблиці SoundDL мають префікс `sounddl_` і живуть у
   тій самій БД, із тими самими metadata та Alembic-гілкою, що й Soundage.
   `Base` хоста є авторитетним джерелом для metadata. SoundDL не має власного
   `Base`, власного Alembic-конфігу чи окремого engine.
2. **Транзакції.** Зміна стану завдання і подія WebSocket (outbox-запис)
   записуються в одній короткій транзакції. Мережеві виклики, декодування
   аудіо та файлові операції ніколи не виконуються всередині транзакції.
3. **Знімки для довгоживучих завдань.** Рядки пошуку мають TTL. Тому
   `DownloadTask` і `DownloadBatchItem` зберігають незмінні JSON-знімки
   метаданих/вибору. Видалення старих пошукових даних не пошкоджує чергу,
   історію або бібліотеку.
4. **Історія не залежить від задачі.** `DownloadHistory` — незмінний журнал
   завершень. `DELETE /downloads/{id}` лише позначає задачу видаленою
   (`deleted_at`) і прибирає її тимчасові артефакти; історія й аудіо в
   бібліотеці лишаються.
5. **Тільки Soundage володіє Library.** Немає таблиці `sounddl_tracks` і
   немає копії каталогу музики. Посилання `library_track_id` — непрозоре
   посилання на запис Soundage Library. Поки фактична схема Library невідома,
   це `VARCHAR(255)` без SQL-FK; після підтвердження контракту хост може
   додати FK у своїй міграції.
6. **Переносимість.** Логічні типи: `uuid`, `varchar(n)`, `text`, `smallint`,
   `integer`, `bigint`, `boolean`, `numeric(5,4)`, `timestamptz`, `json`.
   У SQLAlchemy: `Uuid(as_uuid=True)`, `String`, `Text`, `SmallInteger`,
   `Integer`, `BigInteger`, `Boolean`, `Numeric(5,4)`, `DateTime(timezone=True)`,
   `JSON`. Для PostgreSQL рекомендовано JSON через `JSONB`-варіант типу.
   Переліки зберігаються як `VARCHAR` + `CHECK`, не як нативні DB enum.
7. **Час.** Усі `TIMESTAMPTZ` — UTC; застосунок передає timezone-aware datetime.
   `created_at`/`updated_at` заповнюються застосунком (єдиний `Clock`-порт),
   щоб тести могли керувати часом.

Іменування індексів: `ix_sounddl_<таблиця>_<зміст>`, унікальних —
`uq_sounddl_<таблиця>_<зміст>`, обмежень — `ck_sounddl_<таблиця>_<зміст>`.
Імена обмежень мають бути явно задані для сумісності з Alembic.

## 2. ER-огляд

```mermaid
erDiagram
  sounddl_providers ||--o{ sounddl_provider_accounts : has
  sounddl_providers ||--o{ sounddl_search_results : provides
  sounddl_providers ||--o{ sounddl_download_tasks : selected_from
  sounddl_providers ||--o{ sounddl_download_batches : collection_source

  sounddl_search_queries ||--o{ sounddl_search_targets : contains
  sounddl_search_queries ||--o{ sounddl_search_results : yields
  sounddl_search_targets ||--o{ sounddl_search_results : candidates
  sounddl_search_targets ||--o{ sounddl_track_matches : scored
  sounddl_search_results ||--o{ sounddl_track_matches : evaluated_as
  sounddl_search_queries ||--o{ sounddl_download_batches : collection_resolution
  sounddl_search_queries ||--o{ sounddl_download_tasks : audit_reference

  sounddl_download_batches ||--|{ sounddl_download_batch_items : ordered_items
  sounddl_search_targets ||--o{ sounddl_download_batch_items : target
  sounddl_download_batch_items ||--o| sounddl_download_tasks : current_task
  sounddl_download_batches ||--o{ sounddl_download_tasks : owns
  sounddl_download_tasks ||--o{ sounddl_download_history : terminal_events
```

Кардинальності: `DownloadTask` може належати до пакета або створюватися
поодиноко з `match_id` чи direct URL. `DownloadBatchItem` може не мати задачі,
поки очікує вибору користувача. Один item має щонайбільше одну поточну
задачу; повторна спроба перевикористовує ту саму задачу.

## 3. Таблиці

### 3.1. `sounddl_providers`

Проєкція реєстру провайдерів і стану здоров’я. **Не** джерело істини про
capabilities: вони оголошуються кодом (незмінний `ProviderDescriptor`);
рядок оновлюється під час старту з коду та provider-конфігурації. Кредитів
тут немає.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | varchar(32) | PK | Стабільний slug: `spotify`, `direct`, `youtube`, `soundcloud` |
| `display_name` | varchar(100) | NOT NULL | Назва для UI |
| `capabilities` | json | NOT NULL | Масив `search`, `metadata`, `download`; проєкція коду |
| `enabled` | boolean | NOT NULL, false | Ефективне значення з provider-конфігурації |
| `priority` | smallint | NOT NULL, 50 | Пріоритет джерела для впорядкування/тай-брейків, 0…100 |
| `health_status` | varchar(24) | NOT NULL, `unknown` | `unknown`, `healthy`, `degraded`, `rate_limited`, `quota_exhausted`, `auth_required`, `misconfigured`, `disabled` |
| `health_reason` | varchar(255) | NULL | Безпечне для показу пояснення; без секретів і тіл чужих відповідей |
| `cooldown_until` | timestamptz | NULL | До якого часу не робити нових викликів |
| `last_checked_at` | timestamptz | NULL | Остання перевірка/оновлення стану |
| `last_success_at` | timestamptz | NULL | Останній успішний виклик |
| `created_at`, `updated_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`.
- Індекс: `ix_sounddl_providers_enabled_priority (enabled, priority DESC)`.
- Зміна health під час worker-виклику — окремою короткою транзакцією.
- Рядок не видаляється при вимкненні провайдера; `DELETE` провайдера
  заборонено зовнішніми ключами (використовуйте `enabled=false`).

### 3.2. `sounddl_provider_accounts`

Підключені облікові записи провайдера (наприклад, SoundCloud OAuth-акаунт
користувача). Застосункові ключі Spotify/YouTube/SoundCloud зберігаються у
vault провайдера і не обов’язково мають рядок тут. **Токени у відкритому
вигляді не зберігаються ніколи.**

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор акаунта |
| `provider_id` | varchar(32) | NOT NULL, FK → `sounddl_providers.id` | Провайдер |
| `owner_id` | varchar(128) | NOT NULL | Прозорий principal хоста; для інсталяційного акаунта — службовий principal |
| `label` | varchar(100) | NOT NULL | Людська назва |
| `external_account_id` | varchar(255) | NULL | ID/account_id/permalink у провайдера, якщо є |
| `secret_ref` | varchar(255) | NOT NULL | Ключ запису в `SecretStore`; сам по собі не секрет |
| `scopes` | json | NOT NULL, `[]` | Надані scopes |
| `status` | varchar(16) | NOT NULL, `connected` | `connected`, `reauth_required`, `disabled`, `error` |
| `token_expires_at` | timestamptz | NULL | Час до якого access token придатний |
| `last_refreshed_at` | timestamptz | NULL | Останнє успішне оновлення |
| `last_error_code` | varchar(64) | NULL | Безпечний код останньої помилки |
| `created_at`, `updated_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`. Унікальність: `uq_sounddl_provider_accounts_owner_external (provider_id, owner_id, external_account_id)` для непорожніх `external_account_id` (partial unique index; на діалектах без partial index — еквівалентна перевірка в транзакції); `uq_sounddl_provider_accounts_owner_label (provider_id, owner_id, label)`.
- Індекси: `(owner_id)`, `(provider_id, status)`.
- FK `provider_id` → providers `ON DELETE CASCADE`; перед видаленням провайдера сервіс видаляє секрети у vault.
- Оновлення токенів серіалізується блокуванням рядка (наприклад `SELECT … FOR UPDATE`) — особливо важливо для одноразових refresh token SoundCloud.

### 3.3. `sounddl_search_queries`

Один запит користувача до агрегованого пошуку (текст, URL/URI/ID Spotify).
Для колекцій це також «корінь» резолву, який використовує batch.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор пошуку |
| `owner_id` | varchar(128) | NOT NULL | Власник (principal хоста) |
| `input_kind` | varchar(24) | NOT NULL | `text`, `spotify_track`, `spotify_album`, `spotify_playlist`, `spotify_artist` |
| `raw_input` | text | NOT NULL | Оригінальний ввід; для URL — канонікалізований Spotify URL без query |
| `normalized_input` | text | NOT NULL | Нормалізований текст або канонікальний Spotify URI |
| `input_hash` | varchar(64) | NOT NULL | SHA-256 від `input_kind + "\n" + normalized_input` |
| `cache_key` | varchar(64) | NOT NULL | SHA-256 канонічного набору: owner, input_hash, options, `registry_fingerprint` |
| `status` | varchar(16) | NOT NULL, `queued` | `queued`, `running`, `partial`, `completed`, `failed`, `expired` |
| `options` | json | NOT NULL, `{}` | `limit`, `providers`, `refresh`, інші нормалізовані опції |
| `resolved` | json | NULL | Нормалізований підсумок резолву: колекція, власник, snapshot_id, `catalog` (для text), попередження |
| `pinned` | boolean | NOT NULL, false | true, поки на пошук посилається незавершений batch |
| `expires_at` | timestamptz | NULL | Кінець TTL. Для непінованого пошуку встановлюється при створенні (`created_at + cache_ttl`) і оновлюється після завершення. NULL лише коли `pinned=true` |
| `error_code` | varchar(64) | NULL | Код фатальної помилки пошуку |
| `error_message` | varchar(500) | NULL | Безпечне повідомлення |
| `target_count` | integer | NOT NULL, 0 | Кількість target-рядків |
| `result_count` | integer | NOT NULL, 0 | Кількість кандидатів |
| `lease_owner` | varchar(128) | NULL | Worker, який виконує пошук |
| `lease_expires_at` | timestamptz | NULL | Оренада пошукової задачі |
| `attempt_count` | smallint | NOT NULL, 0 | Кількість спроб виконання |
| `created_at`, `updated_at`, `started_at`, `completed_at` | timestamptz | NOT NULL / NULL | Аудит |

- PK: `id`.
- Індекси: `ix_sounddl_search_queries_cache (owner_id, cache_key, status, expires_at)`; `ix_sounddl_search_queries_claim (status, lease_expires_at, created_at)`; `ix_sounddl_search_queries_expiry (pinned, expires_at)`.
- `CHECK (status IN (...))`; `CHECK (target_count >= 0 AND result_count >= 0)`.
- Кеш-пошук: активний `completed` рядок того самого власника з тим самим `cache_key`
  і `expires_at > now()`. Частковий (`partial`) результат не віддається як
  кеш-відповідь без `refresh=true`.
- При створенні batch відповідний пошук стає `pinned=true`; після термінального
  стану batch `pinned=false`, `expires_at = now() + cache_ttl`, і звичайний
  прибиральник звільняє дані.

### 3.4. `sounddl_search_targets`

Канонічна ціль пошуку — один унікальний трек Spotify у межах пошуку.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор target |
| `search_id` | uuid | NOT NULL, FK → search_queries ON DELETE CASCADE | Пошук |
| `position` | integer | NOT NULL | Порядок першої появи (0…) |
| `spotify_track_id` | varchar(32) | NOT NULL | Spotify track ID |
| `title` | varchar(512) | NOT NULL | Назва з метаданих Spotify |
| `artists` | json | NOT NULL | `[{"id": "...","name": "..."}]` |
| `album_spotify_id` | varchar(32) | NULL | ID альбому |
| `album_name` | varchar(512) | NULL | Назва альбому |
| `duration_ms` | integer | NULL, ≥ 0 | Тривалість цілі |
| `isrc` | varchar(16) | NULL | Нормалізований ISRC (без дефісів, uppercase) або NULL |
| `disc_number` | smallint | NULL | Номер диска |
| `track_number` | smallint | NULL | Номер треку |
| `release_date` | varchar(10) | NULL | Рядок Spotify (`YYYY`, `YYYY-MM`, `YYYY-MM-DD`) |
| `explicit` | boolean | NULL | Explicit-прапорець Spotify |
| `metadata` | json | NOT NULL | Повний нормалізований `TrackMetadata`: назва, виконавці, альбом, тривалість, ISRC, artwork URL, версії тощо |
| `match_status` | varchar(16) | NOT NULL, `pending` | `pending`, `matching`, `matched`, `no_match`, `failed` |
| `created_at`, `updated_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`.
- Унікальності: `uq_sounddl_search_targets_search_position (search_id, position)`, `uq_sounddl_search_targets_search_spotify (search_id, spotify_track_id)`. Дублікати одного треку в плейлисті представлені одним target; порядок і повтори зберігає `DownloadBatchItem`.
- Індекси: `(spotify_track_id)`, `(search_id, position)`.
- `CHECK (duration_ms IS NULL OR duration_ms >= 0)`.

### 3.5. `sounddl_search_results`

Один кандидат від `SearchProvider` для конкретного `target`.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор результату |
| `search_id` | uuid | NOT NULL, FK → search_queries ON DELETE CASCADE | Пошук (для зручних запитів) |
| `target_id` | uuid | NOT NULL, FK → search_targets ON DELETE CASCADE | Для якого треку знайдено |
| `provider_id` | varchar(32) | NOT NULL, FK → providers ON DELETE RESTRICT | Джерело |
| `provider_account_id` | uuid | NULL, FK → provider_accounts ON DELETE SET NULL | Акаунт, під яким отримано (якщо важливо) |
| `external_id` | varchar(255) | NOT NULL | Стабільний ID у провайдера (не підписаний URL) |
| `canonical_url` | text | NULL | Стабільне посилання на сторінку/ресурс; без підписаних query-параметрів |
| `title` | varchar(512) | NOT NULL | Назва кандидата |
| `artists` | json | NOT NULL | Масив нормалізованих виконавців: `[{"id": null або "...", "name": "..."}]` |
| `album_name` | varchar(512) | NULL | Альбом кандидата |
| `duration_ms` | integer | NULL, ≥ 0 | Тривалість |
| `isrc` | varchar(16) | NULL | ISRC, якщо провайдер чесно його надав |
| `version_tags` | json | NOT NULL, `[]` | Канонічні класи версії, визначені з назви/полів |
| `availability` | varchar(24) | NOT NULL, `unknown` | `available`, `auth_required`, `unavailable`, `preview_only`, `unknown` |
| `metadata` | json | NOT NULL, `{}` | Нормалізовані додаткові поля: artwork, формат (якщо відомий), uploader, сторінка, drop-причина |
| `dedupe_key` | varchar(64) | NOT NULL | SHA-256 від `provider_id + ":" + external_id` |
| `provider_rank` | integer | NULL | Порядок, який повернув провайдер (до глобального ранжування) |
| `retrieved_at` | timestamptz | NOT NULL | Коли отримано |
| `created_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`.
- Унікальність: `uq_sounddl_search_results_target_provider_external (target_id, provider_id, external_id)` — ідемпотентне upsert під час повторного пошуку.
- Індекси: `(search_id)`, `(dedupe_key)`, `(provider_id, retrieved_at)`.
- `availability` не означає «завантажуване»: це лише придатність кандидата для розгляду. Для провайдера без `DownloadProvider` кандидат може бути знайдений, але не має дії «завантажити».
- URL із короткоживучими токенами (підписані download URL, Bandcamp/SoundCloud auth-посилання) не потрапляють у JSON. Для них використовується `SecretStore`, а на кандидата посилається стабільний `external_id`.

### 3.6. `sounddl_track_matches`

Результат оцінювання одного кандидата щодо одного target. Зберігає
пояснюваність і версію алгоритму.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор зіставлення; його використовує `POST /downloads {match}` |
| `search_id` | uuid | NOT NULL, FK → search_queries ON DELETE CASCADE | Пошук |
| `target_id` | uuid | NOT NULL, FK → search_targets ON DELETE CASCADE | Ціль |
| `result_id` | uuid | NOT NULL, FK → search_results ON DELETE CASCADE | Кандидат |
| `rank` | integer | NOT NULL, ≥ 1 | Порядок серед кандидатів цілі (1 — найкращий) |
| `total_score` | numeric(5,4) | NOT NULL, 0…1 | Підсумкова оцінка після версійних штрафів |
| `base_score` | numeric(5,4) | NOT NULL, 0…1 | Зважена оцінка до версійних правил |
| `coverage` | numeric(5,4) | NOT NULL, 0…1 | Сума ваг доступних критеріїв |
| `version_relation` | varchar(24) | NOT NULL | `same`, `remaster_compatible`, `unknown`, `incompatible` |
| `subscores` | json | NOT NULL | По кожному критерію: `raw`, `applicable`, `weight`, `points`; службові числа |
| `flags` | json | NOT NULL, `[]` | Коди попереджень/конфліктів: `isrc_mismatch`, `version_conflict`, `duration_suspicious`, `preview_like`, `explicit_conflict`, … |
| `verdict` | varchar(20) | NOT NULL | `auto_eligible`, `needs_confirmation`, `weak`, `rejected` |
| `algorithm_version` | varchar(32) | NOT NULL | Наприклад `matching-v1` |
| `weights_snapshot` | json | NOT NULL | Ваги, пороги й версія лексикону на момент оцінювання |
| `created_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`.
- Унікальності: `uq_sounddl_track_matches_target_result (target_id, result_id)`, `uq_sounddl_track_matches_target_rank (target_id, rank)`. Перерахунок виконується в транзакції заміною оцінок target.
- Індекс: `(search_id, target_id, rank)`.
- Check: `total_score BETWEEN 0 AND 1`, `base_score BETWEEN 0 AND 1`, `coverage BETWEEN 0 AND 1`, `rank >= 1`.
- Після створення задачі матч можна прибрати разом із TTL пошуку: задача має власний `selection_json`.

### 3.7. `sounddl_download_batches`

Контейнер пакетної обробки альбому або плейлиста. Стан item-ів незалежний.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор пакета |
| `owner_id` | varchar(128) | NOT NULL | Власник |
| `kind` | varchar(12) | NOT NULL | `album` або `playlist` |
| `provider_id` | varchar(32) | NOT NULL, FK → providers ON DELETE RESTRICT | Джерело колекції (Spotify) |
| `external_id` | varchar(128) | NOT NULL | Spotify album/playlist ID |
| `source_url` | text | NULL | Канонічний URL Spotify без query |
| `title` | varchar(512) | NULL | Заповнюється після резолву |
| `metadata` | json | NOT NULL, `{}` | Нормалізований знімок колекції: виконавці, обкладинка, release_date, власник, snapshot_id, загальна кількість |
| `search_id` | uuid | NULL, FK → search_queries ON DELETE SET NULL | Пов’язаний pinned-пошук із target-ами та матчами |
| `status` | varchar(24) | NOT NULL, `resolving` | `resolving`, `active`, `awaiting_confirmation`, `completed`, `completed_with_errors`, `failed`, `cancelled` |
| `auto_select` | boolean | NOT NULL, true | Чи дозволено автоматично створювати задачі для auto-eligible матчів |
| `cancel_requested_at` | timestamptz | NULL | Кооперативне скасування пакета |
| `total_items` | integer | NOT NULL, 0 | Кількість item-ів після резолву |
| `selected_items` | integer | NOT NULL, 0 | Item-и зі створеною задачею (будь-який стан) |
| `completed_items` | integer | NOT NULL, 0 | Задачі `completed` + `skipped_duplicate` item-и |
| `failed_items` | integer | NOT NULL, 0 | Термінально невдалі item-и |
| `cancelled_items` | integer | NOT NULL, 0 | Скасовані item-и |
| `skipped_items` | integer | NOT NULL, 0 | Пропущені дублікати |
| `last_error_code` | varchar(64) | NULL | Помилка резолву/загальна помилка |
| `lease_owner` | varchar(128) | NULL | Worker резолву |
| `lease_token` | uuid | NULL | Fencing-токен резолву |
| `lease_expires_at` | timestamptz | NULL | Оренада резолву |
| `resolve_attempts` | smallint | NOT NULL, 0 | Спроби резолву |
| `created_at`, `updated_at`, `started_at`, `finished_at` | timestamptz | NOT NULL / NULL | Аудит |

- PK: `id`.
- Індекси: `(owner_id, created_at DESC)`, `(status, lease_expires_at)`, `(provider_id, external_id)`, `(search_id)`.
- `status` CHECK за наведеним переліком. Лічильники `>= 0`.
- Лічильники — матеріалізований кеш для списків/прогресу; перераховуються в
  тій самій транзакції, що змінює дочірній item/задачу. Істина — стани
  item-ів і задач; фонова звірка може виправляти розбіжності.
- Доки batch не термінальний, його `search_id` має `pinned=true`; після
  завершення пошук розпіновано.

### 3.8. `sounddl_download_batch_items`

Впорядкований елемент колекції. Зберігає позицію та знімок target незалежно
від TTL пошуку.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор item |
| `batch_id` | uuid | NOT NULL, FK → download_batches ON DELETE CASCADE | Пакет |
| `position` | integer | NOT NULL, ≥ 0 | 0-based порядок у колекції (як у Spotify) |
| `disc_number` | smallint | NULL | Номер диска з метаданих |
| `track_number` | smallint | NULL | Номер треку з метаданих |
| `target_id` | uuid | NULL, FK → search_targets ON DELETE SET NULL | Пошукова ціль; після TTL стає NULL |
| `target_json` | json | NOT NULL | Незмінний нормалізований знімок `TrackMetadata` |
| `selection_status` | varchar(24) | NOT NULL, `pending` | `pending`, `needs_selection`, `selected`, `no_match`, `skipped_duplicate`, `failed`, `cancelled` |
| `selected_match_id` | uuid | NULL, FK → track_matches ON DELETE SET NULL | Обраний матч (аудит; після TTL може стати NULL) |
| `duplicate_of_item_id` | uuid | NULL, self-FK ON DELETE SET NULL | Для повтору в плейлисті — перший item того ж треку |
| `created_at`, `updated_at` | timestamptz | NOT NULL | Аудит |

- PK: `id`.
- Унікальність: `uq_sounddl_batch_items_batch_position (batch_id, position)`.
- Індекси: `(batch_id, selection_status)`, `(target_id)`, `(selected_match_id)`, `(duplicate_of_item_id)`.
- `CHECK (position >= 0)`. Унікального `(batch_id, target_id)` немає: повтор у плейлисті має окремий item із `skipped_duplicate`.
- `DownloadTask.batch_item_id` унікальний (nullable), тому один item має щонайбільше одну поточну задачу.

### 3.9. `sounddl_download_tasks`

Центральна таблиця черги й стану завантаження. Містить усе, що потрібно для
відновлення після перезапуску, та незмінні знімки вибору.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор задачі |
| `owner_id` | varchar(128) | NOT NULL | Власник; авторизація API/WS |
| `batch_id` | uuid | NULL, FK → download_batches ON DELETE SET NULL | Пакет (для запитів/групування) |
| `batch_item_id` | uuid | NULL, FK → download_batch_items ON DELETE SET NULL | Item пакета |
| `source_kind` | varchar(16) | NOT NULL | `match`, `direct_url` |
| `provider_id` | varchar(32) | NOT NULL, FK → providers ON DELETE RESTRICT | Провайдер завантаження |
| `provider_account_id` | uuid | NULL, FK → provider_accounts ON DELETE SET NULL | Використаний акаунт |
| `search_id` | uuid | NULL, FK → search_queries ON DELETE SET NULL | Аудит походження |
| `target_id` | uuid | NULL, FK → search_targets ON DELETE SET NULL | Аудит походження |
| `result_id` | uuid | NULL, FK → search_results ON DELETE SET NULL | Аудит походження |
| `match_id` | uuid | NULL, FK → track_matches ON DELETE SET NULL | Аудит походження |
| `target_json` | json | NULL | Знімок `TrackMetadata`; NULL для direct без метаданих |
| `selection_json` | json | NOT NULL | Знімок обраного кандидата: provider, external_id, назва, виконавці, album, duration_ms, isrc, version_tags, canonical_url, форматні підказки |
| `source_ref` | varchar(255) | NULL | Ключ `SecretStore` для підписаного/приватного джерела; не URL у чистому полі |
| `priority` | smallint | NOT NULL, 50 | 0…100; більше — вище (якщо `priority_enabled`) |
| `status` | varchar(24) | NOT NULL, `queued` | Дев’ять станів, див. нижче |
| `pause_requested_at` | timestamptz | NULL | Запит на паузу під час завантаження |
| `cancel_requested_at` | timestamptz | NULL | Запит на скасування |
| `attempt_count` | smallint | NOT NULL, 0 | Кількість початих спроб (включно з reclaim) |
| `max_attempts` | smallint | NOT NULL, 3 | Копія `queue.retry_attempts` на момент створення |
| `next_attempt_at` | timestamptz | NULL | Не раніше цього часу брати задачу з черги |
| `last_error_code` | varchar(64) | NULL | Останній безпечний код |
| `last_error_message` | varchar(1000) | NULL | Очищене повідомлення без URL-токенів |
| `lease_owner` | varchar(128) | NULL | Ідентифікатор worker-а |
| `lease_token` | uuid | NULL | Fencing-токен; усі записи worker-а умовні на нього |
| `lease_expires_at` | timestamptz | NULL | Час закінчення оренди |
| `heartbeat_at` | timestamptz | NULL | Останній heartbeat |
| `row_version` | integer | NOT NULL, 1 | Зростає на кожній зміні; для порядку WS-подій |
| `downloaded_bytes` | bigint | NOT NULL, 0 | Підтверджено записано на диск (checkpoint) |
| `total_bytes` | bigint | NULL | Відомий розмір; NULL якщо невідомий |
| `progress_updated_at` | timestamptz | NULL | Останній checkpoint прогресу |
| `etag` | varchar(512) | NULL | HTTP validator для Range/If-Range |
| `last_modified` | varchar(128) | NULL | HTTP validator |
| `resumable` | boolean | NULL | Чи сервер повідомив `Accept-Ranges`/206 |
| `temp_path` | varchar(1024) | NULL | Відносний шлях staging-файлу в межах `temporary_dir` |
| `audio_info` | json | NULL | Результат Audio Inspector: format, codec, duration_ms, bitrate, sample_rate, channels, bits_per_sample, sha256 тощо |
| `source_sha256` | varchar(64) | NULL | SHA-256 отриманих байтів до запису тегів |
| `final_sha256` | varchar(64) | NULL | SHA-256 файлу, готового до імпорту |
| `import_outcome` | varchar(24) | NULL | `imported`, `skipped_duplicate`, `not_requested` |
| `library_track_id` | varchar(255) | NULL | Непрозорий ID запису Soundage Library |
| `imported_at` | timestamptz | NULL | Час успішного імпорту |
| `warnings` | json | NOT NULL, `[]` | Безпечні попередження (наприклад artwork fetch failed) |
| `created_at`, `updated_at`, `started_at`, `finished_at` | timestamptz | NOT NULL / NULL | Аудит |
| `deleted_at` | timestamptz | NULL | М’яке видалення через DELETE API; не впливає на History чи Library |

**Статуси:** `queued`, `downloading`, `paused`, `validating`, `processing`,
`importing`, `completed`, `failed`, `cancelled`. Допустимі переходи детально
визначені в [архітектурі, §9](SOUNDDL_ARCHITECTURE.md#9-download-engine-черга-стани-та-відновлення). Перелік також
закріплений `CHECK`-обмеженням.

Обмеження:
- `ck_sounddl_download_tasks_status`.
- `ck_sounddl_download_tasks_priority (priority BETWEEN 0 AND 100)`.
- `ck_sounddl_download_tasks_progress (downloaded_bytes >= 0 AND (total_bytes IS NULL OR total_bytes >= 0))`.
- `ck_sounddl_download_tasks_attempts (attempt_count >= 0 AND max_attempts >= 0)`.
- `uq_sounddl_download_tasks_batch_item (batch_item_id)` — звичайний UNIQUE, NULL-и можуть повторюватися.

Індекси:
- `ix_sounddl_tasks_claim (status, next_attempt_at, priority DESC, created_at, id)` — вибір роботи.
- `ix_sounddl_tasks_lease (status, lease_expires_at)` — reclaim і heartbeat-контроль.
- `ix_sounddl_tasks_owner_created (owner_id, deleted_at, created_at DESC)` — списки.
- `ix_sounddl_tasks_batch (batch_id, status)`.
- `ix_sounddl_tasks_provider (provider_id)`.

Відповідальність за `row_version`: кожна мутація стану/прогресу збільшує його
атомарно, і саме нове значення потрапляє в outbox-подію. `lease_token`
обов’язково перевіряється в `WHERE` під час записів активного worker-а: старий
worker після втрати оренди не може перезаписати стан.

### 3.10. `sounddl_download_history`

Незмінний журнал термінальних завершень (не кожен проміжний стан). Потрібен
для `GET /downloads/history` навіть після TTL пошуку або soft-delete задачі.
Якщо користувач повторно запускає failed-задачу, після нового завершення
з’являється новий рядок із тим самим `task_id`.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | uuid | PK | Ідентифікатор запису |
| `task_id` | uuid | NULL, FK → download_tasks ON DELETE SET NULL | Задача (NULL лише після адмін-очищення) |
| `owner_id` | varchar(128) | NOT NULL | Власник |
| `batch_id` | uuid | NULL, FK → download_batches ON DELETE SET NULL | Пакет |
| `provider_id` | varchar(32) | NOT NULL, FK → providers ON DELETE RESTRICT | Джерело |
| `provider_account_id` | uuid | NULL, FK → provider_accounts ON DELETE SET NULL | Акаунт |
| `outcome` | varchar(16) | NOT NULL | `completed`, `failed`, `cancelled` |
| `import_outcome` | varchar(24) | NULL | `imported`, `skipped_duplicate`, `not_requested`, NULL |
| `target_title` | varchar(512) | NULL | Денормалізована назва для історії/пошуку |
| `target_artists` | json | NOT NULL, `[]` | Виконавці для показу |
| `album_name` | varchar(512) | NULL | Альбом |
| `target_json` | json | NULL | Знімок цільових метаданих |
| `selection_json` | json | NULL | Знімок вибраного джерела |
| `match_score` | numeric(5,4) | NULL | Оцінка вибраного матчу, якщо застосовно |
| `isrc` | varchar(16) | NULL | ISRC |
| `external_id` | varchar(255) | NULL | ID кандидата у провайдера |
| `library_track_id` | varchar(255) | NULL | ID в бібліотеці Soundage |
| `duplicate_of_library_track_id` | varchar(255) | NULL | Існуючий дублікат, якщо пропущено |
| `file_sha256` | varchar(64) | NULL | Фінальний SHA-256 |
| `source_sha256` | varchar(64) | NULL | SHA-256 оригіналу до тегів |
| `file_bytes` | bigint | NULL | Розмір файлу |
| `audio_info` | json | NULL | Знімок результатів аналізу |
| `error_code` | varchar(64) | NULL | Код для failed |
| `error_message` | varchar(1000) | NULL | Очищене повідомлення |
| `finished_at` | timestamptz | NOT NULL | Коли стався термінальний перехід |
| `recorded_at` | timestamptz | NOT NULL | Коли створено history-запис |

- PK: `id`.
- Індекси: `ix_sounddl_history_owner_finished (owner_id, finished_at DESC, id)`;
  `ix_sounddl_history_task (task_id)`; `ix_sounddl_history_batch (batch_id)`; `ix_sounddl_history_library (library_track_id)`;
  `ix_sounddl_history_sha256 (file_sha256)`; `ix_sounddl_history_isrc (isrc)`.
- `CHECK (outcome IN ('completed','failed','cancelled'))`.
- Журнал write-once: оновлення заборонені політикою сервісу; виняток —
  адміністративне прибирання за retention-політикою хоста.

### 3.11. Допоміжні таблиці

#### `sounddl_outbox_events`

Транзакційний outbox для WebSocket. Запис створюється в транзакції зміни
стану і ніколи не змінюється.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | bigint, identity / auto-increment | PK | Монотонний курсор доставки/відтворення |
| `event_id` | uuid | NOT NULL, unique | Стабільний ID події для клієнта |
| `type` | varchar(40) | NOT NULL | Один із 11 типів `download.*` |
| `aggregate_type` | varchar(16) | NOT NULL, `download` | Тип агрегату |
| `aggregate_id` | uuid | NOT NULL | ID задачі |
| `owner_id` | varchar(128) | NOT NULL | Для авторизації replay/фільтрації |
| `batch_id` | uuid | NULL | Для фільтра за пакетом |
| `revision` | integer | NOT NULL | `row_version` задачі після зміни |
| `payload` | json | NOT NULL | Тіло події (без секретів; повний перелік у API-документі) |
| `occurred_at` | timestamptz | NOT NULL | Час події (той самий Clock) |

- PK: `id`. Унікальність: `uq_sounddl_outbox_event_id (event_id)`.
- Індекси: `(owner_id, id)` — replay для власника; `(aggregate_id, id)`; `(occurred_at)` — прибирання.
- `CHECK (type IN ('download.created','download.started','download.progress','download.paused','download.resumed','download.validating','download.processing','download.importing','download.completed','download.failed','download.cancelled'))`.
- FK немає навмисно: подія має пережити soft-delete задачі на час replay.
- `id` видається клієнту як `event_id` (рядок) для `Last-Event-ID`. Прибирання за `retention_hours`; якщо курсор клієнта старіший за збережені дані — сервер надсилає `resync.required`.

#### `sounddl_queue_control`

Однорядкова керуюча таблиця для серіалізації глобального claim-у між
процесами без Redis/окремого брокера.

| Поле | Тип | Null / default | Призначення |
|---|---|---|---|
| `id` | smallint | PK, CHECK `id = 1` | Єдиний рядок |
| `updated_at` | timestamptz | NOT NULL | Оновлюється при кожному claim-циклі |

- Використання: у короткій транзакції `SELECT … FOR UPDATE` цього рядка,
  підрахунок активних задач із не простроченою орендою, вибір чергових задач
  із `FOR UPDATE SKIP LOCKED`, оновлення станів/оренд, outbox і commit.
  Це гарантує **глобальний** ліміт `queue.max_concurrent`, а не «10 на процес».
- Той самий рядок може серіалізувати claim пошукових задач і резолву batch,
  щоб не плодити окремі lock-таблиці.

## 4. Пов’язані інваріанти

1. `DownloadBatchItem.selection_status='selected'` тоді й лише тоді, коли
   існує `DownloadTask` із цим `batch_item_id` (або задачу вже м’яко видалено —
   тоді item не вважається активним).
2. `DownloadTask.batch_id` дорівнює `DownloadBatchItem.batch_id` свого item.
3. `DownloadTask.match_id/result_id/target_id` — лише аудит; авторитетними
   для фактичного завантаження є `selection_json`/`target_json`. Після видалення
   пошуку ці FK стають NULL, задача продовжує працювати.
4. `status='paused'` завжди означає підтверджену паузу, а не просто запит.
   Запит — це `pause_requested_at IS NOT NULL` при `status='downloading'`.
   Аналогічно для `cancel_requested_at`.
5. Термінальні (`completed`, `failed`, `cancelled`) задачі не мають
   `lease_token`, `lease_owner`, `lease_expires_at`. Після кожного термінального
   переходу створюється рівно один history-рядок у тій самій транзакції.
6. `import_outcome='imported'` неможливий без непорожнього `library_track_id`.
7. `search_queries.expires_at IS NULL` тоді й лише тоді, коли `pinned=true`; для unpinned `expires_at` завжди заповнений (при створенні — `created_at + cache_ttl`, після завершення — `completed_at + cache_ttl`). Прибиральник не видаляє `queued`/`running` записи за TTL.
8. `search_queries` з `pinned=true` не видаляються прибиральником. Batch
   термінально завершений → `pinned=false` → TTL → каскадне видалення
   search targets/results/matches; задачі та історія не залежать від них.

## 5. Транзакції, блокування та паралельність

- **Створення задачі.** У одній транзакції: перевірка власника/стану матчу або
  батч-айтема → вставка `DownloadTask(status=queued)` → збільшення лічильників
  batch → outbox `download.created` → history не створюється.
- **Claim.** Див. `sounddl_queue_control`. `attempt_count += 1`, `lease_token =
  uuid4()`, `lease_expires_at = now() + lease_ttl`, `heartbeat_at=now()`,
  `status='downloading'` (або reclaim у поточному активному стані), outbox
  `download.started` для переходу з queued. Claim ніколи не відбувається в
  очікуванні HTTP.
- **Прогрес.** Worker періодично (не частіше `progress_emit_interval_ms`)
  робить коротку транзакцію: `UPDATE … WHERE id=:id AND lease_token=:token`,
  записує checkpoint, інкремент `row_version`, outbox `download.progress`.
  Якщо рядок не оновлено (оренду втрачено) — worker негайно припиняє роботу.
- **Heartbeat.** Окремий таск оновлює `lease_expires_at`/`heartbeat_at` кожні
  `heartbeat_interval_seconds`; якщо оновлення не вдалося, download-корутина
  скасовується.
- **Термінальний перехід.** Стан + історія + outbox + лічильники batch — одна
  транзакція. `completed` для дубліката: `import_outcome='skipped_duplicate'`,
  `library_track_id` може вказувати на існуючий трек.
- **Імпорт у Library.** Якщо бібліотека Soundage в тій самій БД і надає
  транзакційний API — імпорт, `status='completed'`, history та outbox можна
  об’єднати в одну транзакцію. Якщо ні — виклик хоста йде з
  ідемпотентним ключем `task_id`; після успіху окрема транзакція фіксує
  `completed`. Після збою worker перевіряє
  `LibraryGateway.find_import(idempotency_key=task_id)` перед повторним
  імпортом. Це єдиний надійний спосіб не дублювати трек при падінні між
  комітами.
- **Оновлення одного рядка.** Використовуйте `rowcount == 1` як перевірку
  умовного UPDATE. Ніяких read-modify-write станів без умови на очікуваний
  стан/lease.
- **Ізоляція.** Достатньо `READ COMMITTED` за умови явних блокувань/умовних
  UPDATE. `SELECT FOR UPDATE SKIP LOCKED` — для PostgreSQL/MySQL 8; для SQLite
  (лише тести/однопроцесний хост) — серіалізований writer і один process.

## 6. Життєвий цикл даних і прибирання

| Дані | Політика |
|---|---|
| `search_queries/targets/results/matches` | TTL `search.cache_ttl` після завершення; pinned-резолви batch живуть до термінального стану batch. Прибирання батчами; каскад. |
| `download_tasks` | Зберігаються після завершення. `DELETE` API → `deleted_at` (м’яко), тимчасові файли прибираються. Фізичне прибирання — лише окремою retention-політикою хоста; `DownloadHistory` лишається. |
| `download_history` | Append-only; за замовчуванням безстроково, поки хост не налаштує retention. Не залежить від Library (видалення треку з бібліотеки не видаляє історію). |
| `outbox_events` | `websocket.retention_hours`; прибираються за `occurred_at`. |
| `provider_accounts` | Живуть до відключення; секрети видаляються з vault. |
| Тимчасові файли | Прибирає Storage Manager/Orphan Cleaner; БД-задачі лише посилаються на відносний `temp_path`. |
| Провайдери | Не видаляються, лише вимикаються. |

## 7. Міграції

- Одна Alembic-гілка Soundage. SoundDL додає одну початкову ревізію
  (створення всіх `sounddl_*` таблиць та індексів) і подальші ревізії у
  власному каталозі міграцій; підключення до `env.py` хоста виконує власник
  репозиторію Soundage. Окремий `alembic.ini`/engine не створюється.
- Усі імена constraint-ів явні; downgrade видаляє лише об’єкти SoundDL і не
  чіпає таблиці Library.
- Перед створенням FK на Library або хост-таблиці користувачів — перевірка
  фактичного типу PK і naming convention хоста.
- Дані міграції не змінюють наявні таблиці; якщо хост вимагає FK
  `library_track_id`, він додається окремою ревізією після підтвердження.
- У CI: (1) порожня БД → upgrade head → очікувані таблиці/CHECK/FK/індекси;
  (2) БД хоста попередньої версії → upgrade → дані Library цілі; (3) downgrade
  лише SoundDL → хост-таблиці не пошкоджені.

## 8. Що це означає для запитів API

Пагінація списків — keyset/cursor за `(created_at, id)` або `(finished_at, id)`;
деталі див. [SOUNDDL_API.md](SOUNDDL_API.md). У відповідях ніколи не
повертаються `secret_ref`, `lease_owner`, `lease_token`, сирі транспортні
помилки чи чужі `owner_id`. JSON-знімки `target_json`/`selection_json` — це
внутрішні дані; API формує з них стабільні DTO-відображення.
