"""Spotify OAuth, token caching, refresh and PKCE flow tests (mocked HTTP)."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from modules.sounddl.spotify.auth import (
    SpotifyAuthManager,
    SpotifyTokenManager,
    create_pkce_challenge,
    create_pkce_verifier,
)
from modules.sounddl.spotify.errors import (
    SpotifyAuthStateError,
    SpotifyAuthenticationRequiredError,
    SpotifyConfigurationError,
    SpotifyInvalidClientError,
    SpotifyInvalidResponseError,
    SpotifyNetworkError,
    SpotifyQuotaExceededError,
    SpotifyRateLimitedError,
    SpotifyReauthenticationRequiredError,
    SpotifyUnavailableError,
)
from tests.sounddl.support.host import FakeClock
from tests.sounddl.support.secret_store import InMemorySecretStore
from tests.sounddl.support.spotify import (
    basic_auth_credentials,
    json_response,
    make_spotify_settings,
    make_spotify_stack,
    parse_form,
    token_payload,
)

Handler = Callable[[httpx.Request], httpx.Response]


async def test_client_credentials_token_is_fetched_cached_and_refreshed() -> None:
    calls: list[httpx.Request] = []
    counter = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal counter
        calls.append(request)
        counter += 1
        return json_response(token_payload(access_token=f"app-token-{counter}"))

    stack = make_spotify_stack(handler)
    try:
        token = await stack.token_manager.get_app_token()
        again = await stack.token_manager.get_app_token()

        assert token == "app-token-1"
        assert again == "app-token-1"
        assert len(calls) == 1
        request = calls[0]
        assert str(request.url) == "https://accounts.spotify.com/api/token"
        assert request.method == "POST"
        assert parse_form(request) == {"grant_type": "client_credentials"}
        assert basic_auth_credentials(request) == ("test-client-id", "test-client-secret")
        assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"

        stack.clock.advance(3541)
        refreshed = await stack.token_manager.get_app_token()
        assert refreshed == "app-token-2"
        assert len(calls) == 2

        forced = await stack.token_manager.get_app_token(force_refresh=True)
        assert forced == "app-token-3"
        assert len(calls) == 3
    finally:
        await stack.aclose()


async def test_app_token_fetch_is_single_flight_under_concurrency() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response(token_payload(access_token="shared-token"))

    stack = make_spotify_stack(handler)
    try:
        tokens = await asyncio.gather(
            *(stack.token_manager.get_app_token() for _ in range(10))
        )

        assert tokens == ["shared-token"] * 10
        assert calls == 1
    finally:
        await stack.aclose()


async def test_client_credentials_requires_complete_configuration() -> None:
    settings = make_spotify_settings()
    settings_without_secret = settings.model_copy(update={"client_secret": None})
    stack = make_spotify_stack(lambda request: json_response({}), settings=settings_without_secret)
    try:
        with pytest.raises(SpotifyConfigurationError):
            await stack.token_manager.get_app_token()
    finally:
        await stack.aclose()


async def test_invalid_client_is_mapped_and_not_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response(
            {"error": "invalid_client", "error_description": "bad client"},
            status=400,
        )

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(SpotifyInvalidClientError) as caught:
            await stack.token_manager.get_app_token()
        assert caught.value.details["oauth_error"] == "invalid_client"
        assert calls == 1
        assert stack.sleep_calls == []
        assert "test-client-secret" not in str(caught.value)
    finally:
        await stack.aclose()


async def test_token_endpoint_rate_limit_respects_retry_after_then_succeeds() -> None:
    responses = [
        json_response(
            {"error": {"status": 429, "message": "Too many requests"}},
            status=429,
            headers={"Retry-After": "3"},
        ),
        json_response(token_payload(access_token="after-rate-limit")),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        return responses.pop(0)

    stack = make_spotify_stack(handler)
    try:
        token = await stack.token_manager.get_app_token()
        assert token == "after-rate-limit"
        assert stack.sleep_calls == [3.0]
    finally:
        await stack.aclose()


async def test_token_endpoint_rate_limit_exhaustion() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response(
            {"error": {"status": 429, "message": "Too many requests"}},
            status=429,
            headers={"Retry-After": "2"},
        )

    settings = make_spotify_settings(max_rate_limit_retries=2)
    stack = make_spotify_stack(handler, settings=settings)
    try:
        with pytest.raises(SpotifyRateLimitedError) as caught:
            await stack.token_manager.get_app_token()
        assert calls == 3
        assert stack.sleep_calls == [2.0, 2.0]
        assert caught.value.retry_after == 2.0
    finally:
        await stack.aclose()


async def test_quota_exceeded_on_token_endpoint_is_never_retried() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response(
            {
                "error": {
                    "status": 429,
                    "message": "Too many requests",
                    "reason": "QUOTA_EXCEEDED",
                }
            },
            status=429,
            headers={"Retry-After": "60"},
        )

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(SpotifyQuotaExceededError) as caught:
            await stack.token_manager.get_app_token()
        assert calls == 1
        assert stack.sleep_calls == []
        assert caught.value.retry_after == 60.0
    finally:
        await stack.aclose()


async def test_token_endpoint_5xx_and_network_errors_are_retried_with_backoff() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise httpx.ConnectError("offline", request=request)
        if calls == 2:
            return json_response({"error": "unavailable"}, status=503)
        return json_response(token_payload(access_token="recovered"))

    settings = make_spotify_settings(max_rate_limit_retries=3)
    stack = make_spotify_stack(handler, settings=settings)
    try:
        token = await stack.token_manager.get_app_token()
        assert token == "recovered"
        assert calls == 3
        assert len(stack.sleep_calls) == 2
        assert all(delay > 0 for delay in stack.sleep_calls)
        assert stack.sleep_calls[0] <= 0.5
        assert stack.sleep_calls[1] <= 1.0
    finally:
        await stack.aclose()


async def test_token_endpoint_exhausted_512_raises_unavailable() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return json_response({"error": "boom"}, status=512)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=1))
    try:
        with pytest.raises(SpotifyUnavailableError) as caught:
            await stack.token_manager.get_app_token()
        assert calls == 2
        assert caught.value.status_code == 512
    finally:
        await stack.aclose()


async def test_token_endpoint_exhausted_network_raises_network_error() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ReadTimeout("timeout", request=request)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(max_rate_limit_retries=1))
    try:
        with pytest.raises(SpotifyNetworkError):
            await stack.token_manager.get_app_token()
        assert calls == 2
    finally:
        await stack.aclose()


async def test_token_endpoint_invalid_json_or_shape_raises_invalid_response() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="not json")

    stack = make_spotify_stack(handler)
    try:
        with pytest.raises(SpotifyInvalidResponseError):
            await stack.token_manager.get_app_token()
    finally:
        await stack.aclose()


async def test_pkce_authorization_url_and_exchange() -> None:
    store = InMemorySecretStore()
    settings = make_spotify_settings(user_authentication=True)
    token_requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        token_requests.append(request)
        form = parse_form(request)
        if form.get("grant_type") == "authorization_code":
            return json_response(
                token_payload(
                    access_token="user-access-1",
                    refresh_token="user-refresh-1",
                    expires_in=3600,
                    scope="playlist-read-private",
                )
            )
        return json_response(
            token_payload(
                access_token="user-access-2",
                refresh_token="user-refresh-2",
                expires_in=3600,
                scope="playlist-read-private",
            )
        )

    stack = make_spotify_stack(handler, settings=settings, secret_store=store)
    try:
        request = stack.auth_manager.begin_authorization("user-1")

        parsed = urlsplit(request.authorization_url)
        query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        assert (parsed.scheme, parsed.netloc, parsed.path) == (
            "https",
            "accounts.spotify.com",
            "/authorize",
        )
        assert query["client_id"] == "test-client-id"
        assert query["response_type"] == "code"
        assert query["redirect_uri"] == "http://localhost:8080/spotify/callback"
        assert query["state"] == request.state
        assert query["code_challenge_method"] == "S256"
        assert query["code_challenge"] == request.code_challenge
        assert query["scope"] == "playlist-read-private"
        assert "code_verifier" not in query
        assert request.state not in request.authorization_url.replace(query["state"], "", 1)
        assert token_requests == []

        result = await stack.auth_manager.complete_authorization("auth-code-1", request.state)

        assert result.account_key == "user-1"
        assert result.scopes == ("playlist-read-private",)
        assert len(token_requests) == 1
        exchange = token_requests[0]
        form = parse_form(exchange)
        assert form["grant_type"] == "authorization_code"
        assert form["code"] == "auth-code-1"
        assert form["redirect_uri"] == "http://localhost:8080/spotify/callback"
        assert form["client_id"] == "test-client-id"
        assert "client_secret" not in form
        assert "authorization" not in exchange.headers
        assert create_pkce_challenge(form["code_verifier"]) == request.code_challenge
        assert 43 <= len(form["code_verifier"]) <= 128
        assert len(store.values) == 1
        stored_blob = next(iter(store.values.values()))
        assert "user-access-1" in stored_blob
        assert "user-refresh-1" in stored_blob
        assert "test-client-secret" not in stored_blob

        token = await stack.auth_manager.get_access_token(account_key="user-1")
        assert token == "user-access-1"

        with pytest.raises(SpotifyAuthStateError):
            await stack.auth_manager.complete_authorization("auth-code-1", request.state)

        stack.clock.advance(3541)
        refreshed = await stack.auth_manager.get_access_token(account_key="user-1")
        assert refreshed == "user-access-2"
        assert len(token_requests) == 2
        refresh_request = token_requests[1]
        refresh_form = parse_form(refresh_request)
        assert refresh_form == {
            "grant_type": "refresh_token",
            "refresh_token": "user-refresh-1",
            "client_id": "test-client-id",
        }
        assert "authorization" not in refresh_request.headers
        assert "client_secret" not in refresh_request.content.decode("utf-8")
        stored_after = next(iter(store.values.values()))
        assert "user-access-2" in stored_after
        assert "user-refresh-2" in stored_after
    finally:
        await stack.aclose()


async def test_authorization_state_is_single_use_and_validated() -> None:
    store = InMemorySecretStore()
    settings = make_spotify_settings(user_authentication=True)
    stack = make_spotify_stack(
        lambda request: json_response(token_payload(refresh_token="r", scope="playlist-read-private")),
        settings=settings,
        secret_store=store,
    )
    try:
        request = stack.auth_manager.begin_authorization("user-1")

        with pytest.raises(SpotifyAuthStateError):
            await stack.auth_manager.complete_authorization("code", "wrong-state")

        stack.clock.advance(601)
        with pytest.raises(SpotifyAuthStateError):
            await stack.auth_manager.complete_authorization("code", request.state)
        assert stack.requests == []
    finally:
        await stack.aclose()


async def test_authorization_state_cannot_be_replayed() -> None:
    store = InMemorySecretStore()
    settings = make_spotify_settings(user_authentication=True)
    stack = make_spotify_stack(
        lambda request: json_response(
            token_payload(refresh_token="r", scope="playlist-read-private")
        ),
        settings=settings,
        secret_store=store,
    )
    try:
        request = stack.auth_manager.begin_authorization("user-1")
        await stack.auth_manager.complete_authorization("code", request.state)
        with pytest.raises(SpotifyAuthStateError):
            await stack.auth_manager.complete_authorization("code", request.state)
    finally:
        await stack.aclose()


async def test_pkce_requires_user_authentication_flag_and_secret_store() -> None:
    handler: Handler = lambda request: json_response(token_payload(refresh_token="r"))
    stack = make_spotify_stack(handler, settings=make_spotify_settings(user_authentication=False))
    try:
        with pytest.raises(SpotifyConfigurationError):
            stack.auth_manager.begin_authorization("user-1")
    finally:
        await stack.aclose()

    no_store_settings = make_spotify_settings(user_authentication=True)
    no_store = make_spotify_stack(handler, settings=no_store_settings, secret_store=None)
    try:
        request = no_store.auth_manager.begin_authorization("user-1")
        with pytest.raises(SpotifyConfigurationError):
            await no_store.auth_manager.complete_authorization("code", request.state)
        assert no_store.requests == []
    finally:
        await no_store.aclose()


async def test_missing_user_authorization_requires_reauth() -> None:
    store = InMemorySecretStore()
    stack = make_spotify_stack(
        lambda request: json_response(token_payload()),
        settings=make_spotify_settings(user_authentication=True),
        secret_store=store,
    )
    try:
        with pytest.raises(SpotifyAuthenticationRequiredError):
            await stack.auth_manager.get_access_token(account_key="unknown-user")
        with pytest.raises(SpotifyAuthenticationRequiredError):
            await stack.token_manager.get_user_access_token("")
    finally:
        await stack.aclose()


async def test_refresh_invalid_grant_clears_tokens_and_requires_reauth() -> None:
    store = InMemorySecretStore()
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        form = parse_form(request)
        if form.get("grant_type") == "authorization_code":
            return json_response(
                token_payload(access_token="access-1", refresh_token="refresh-1", scope="playlist-read-private")
            )
        return json_response({"error": "invalid_grant"}, status=400)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(user_authentication=True), secret_store=store)
    try:
        request = stack.auth_manager.begin_authorization("user-1")
        await stack.auth_manager.complete_authorization("code", request.state)
        stack.clock.advance(3541)

        with pytest.raises(SpotifyReauthenticationRequiredError) as caught:
            await stack.auth_manager.get_access_token(account_key="user-1")

        assert caught.value.details["oauth_error"] == "invalid_grant"
        assert store.values == {}
        assert calls == 2
        with pytest.raises(SpotifyAuthenticationRequiredError):
            await stack.auth_manager.get_access_token(account_key="user-1")
    finally:
        await stack.aclose()


async def test_refresh_invalid_client_keeps_stored_tokens() -> None:
    store = InMemorySecretStore()

    def handler(request: httpx.Request) -> httpx.Response:
        form = parse_form(request)
        if form.get("grant_type") == "authorization_code":
            return json_response(
                token_payload(access_token="access-1", refresh_token="refresh-1", scope="playlist-read-private")
            )
        return json_response({"error": "invalid_client"}, status=400)

    stack = make_spotify_stack(handler, settings=make_spotify_settings(user_authentication=True), secret_store=store)
    try:
        request = stack.auth_manager.begin_authorization("user-1")
        await stack.auth_manager.complete_authorization("code", request.state)
        before = dict(store.values)
        stack.clock.advance(3541)

        with pytest.raises(SpotifyInvalidClientError):
            await stack.auth_manager.get_access_token(account_key="user-1")

        assert store.values == before
        assert len(store.deleted) == 0
    finally:
        await stack.aclose()


async def test_refresh_without_new_refresh_token_keeps_old_one() -> None:
    store = InMemorySecretStore()

    def handler(request: httpx.Request) -> httpx.Response:
        form = parse_form(request)
        if form.get("grant_type") == "authorization_code":
            return json_response(
                token_payload(
                    access_token="access-1",
                    refresh_token="stable-refresh",
                    scope="playlist-read-private",
                )
            )
        return json_response(
            token_payload(access_token="access-2", expires_in=3600, scope="playlist-read-private")
        )

    stack = make_spotify_stack(handler, settings=make_spotify_settings(user_authentication=True), secret_store=store)
    try:
        request = stack.auth_manager.begin_authorization("user-1")
        await stack.auth_manager.complete_authorization("code", request.state)
        stack.clock.advance(3541)
        assert await stack.auth_manager.get_access_token(account_key="user-1") == "access-2"

        stack.clock.advance(3541)
        await stack.auth_manager.get_access_token(account_key="user-1")
        refresh_requests = [
            parse_form(req) for req in stack.requests if parse_form(req).get("grant_type") == "refresh_token"
        ]
        assert len(refresh_requests) == 2
        assert refresh_requests[1]["refresh_token"] == "stable-refresh"
    finally:
        await stack.aclose()


async def test_disconnect_removes_tokens_and_pending_requests() -> None:
    store = InMemorySecretStore()
    stack = make_spotify_stack(
        lambda request: json_response(
            token_payload(refresh_token="refresh-1", scope="playlist-read-private")
        ),
        settings=make_spotify_settings(user_authentication=True),
        secret_store=store,
    )
    try:
        flow = stack.auth_manager.begin_authorization("user-1")
        await stack.auth_manager.complete_authorization("code", flow.state)
        assert store.values
        pending = stack.auth_manager.begin_authorization("user-1")

        await stack.auth_manager.disconnect("user-1")

        assert store.values == {}
        with pytest.raises(SpotifyAuthenticationRequiredError):
            await stack.auth_manager.get_access_token(account_key="user-1")
        with pytest.raises(SpotifyAuthStateError):
            await stack.auth_manager.complete_authorization("code", pending.state)
    finally:
        await stack.aclose()


def test_pkce_helpers_produce_valid_values() -> None:
    first = create_pkce_verifier()
    second = create_pkce_verifier()

    assert first != second
    assert 43 <= len(first) <= 128
    challenge = create_pkce_challenge(first)
    assert len(challenge) == 43
    assert "=" not in challenge
    assert "+" not in challenge and "/" not in challenge
    assert challenge == create_pkce_challenge(first)


def test_auth_manager_requires_nonempty_account_key_for_pkce() -> None:
    manager = SpotifyAuthManager(
        make_spotify_settings(user_authentication=True),
        SpotifyTokenManager(make_spotify_settings(user_authentication=True), clock=FakeClock()),
        clock=FakeClock(),
    )
    with pytest.raises(SpotifyAuthStateError):
        manager.begin_authorization("   ")
