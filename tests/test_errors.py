"""Error classification: what a failure means, so callers know how to respond."""

from __future__ import annotations

import asyncio
import json
import time
import zlib

import pytest

from pycoolbot import (
    CoolbotAuthError,
    CoolbotClient,
    CoolbotConnectionError,
    CoolbotError,
    CoolbotProtocolError,
)
from pycoolbot.const import (
    CMD_DASH_GZIPPED,
    CMD_LOAD_PROFILE_GZIPPED,
    CMD_LOGIN,
    CMD_RESPONSE,
    STATUS_OK,
)
from pycoolbot.protocol import Frame, decode_frames


class _LoginSocket:
    """Answers the login with a chosen status, and the profile with a chosen body."""

    closed = False

    def __init__(
        self, client: CoolbotClient, login_status: int, profile: bytes | None
    ) -> None:
        self._client = client
        self._login_status = login_status
        self._profile = profile

    async def send_bytes(self, data: bytes) -> None:
        await asyncio.sleep(0)
        for frame in decode_frames(data):
            if frame.cmd == CMD_LOGIN:
                self._client._handle(
                    Frame(cmd=CMD_RESPONSE, msg_id=frame.msg_id, status=self._login_status)
                )
            elif frame.cmd == CMD_LOAD_PROFILE_GZIPPED and self._profile is not None:
                self._client._handle(
                    Frame(cmd=CMD_LOAD_PROFILE_GZIPPED, msg_id=frame.msg_id, body=self._profile)
                )

    async def close(self) -> None:
        self.closed = True


class _Session:
    def __init__(self, socket_factory) -> None:
        self._factory = socket_factory

    async def ws_connect(self, *args, **kwargs):
        return self._factory()

    async def close(self) -> None:
        return None


def _client(login_status: int, profile: bytes | None = None) -> CoolbotClient:
    client = CoolbotClient("user@example.com", "pw", request_timeout=0.5)
    client._session = _Session(lambda: _LoginSocket(client, login_status, profile))  # type: ignore[assignment]
    client._read_loop = _idle  # type: ignore[method-assign]
    return client


async def _idle() -> None:
    await asyncio.Event().wait()


def _connect(client: CoolbotClient) -> None:
    async def scenario() -> None:
        try:
            await client.async_connect()
        finally:
            await client.async_close()

    asyncio.run(scenario())


@pytest.mark.parametrize("status", [5, 6])
def test_refused_credentials_are_an_auth_error(status: int) -> None:
    with pytest.raises(CoolbotAuthError):
        _connect(_client(status))


def test_a_quota_limit_is_a_connection_error() -> None:
    """It clears on its own, so the right response is to retry later."""
    with pytest.raises(CoolbotConnectionError) as info:
        _connect(_client(2))
    assert not isinstance(info.value, CoolbotAuthError)


@pytest.mark.parametrize("status", [3, 10, 999])
def test_a_login_the_server_no_longer_understands_is_a_protocol_error(
    status: int,
) -> None:
    """Asking for the password again would not help: the login itself changed."""
    with pytest.raises(CoolbotProtocolError):
        _connect(_client(status))


@pytest.mark.parametrize(
    "body",
    [
        b"not zlib at all",
        zlib.compress(b"not json"),
        zlib.compress(json.dumps(["a", "list"]).encode()),
    ],
)
def test_an_unreadable_account_profile_is_a_protocol_error(body: bytes) -> None:
    """Reported at once, not after the timeout as if the network had failed."""
    started = time.monotonic()
    with pytest.raises(CoolbotProtocolError):
        _connect(_client(STATUS_OK, profile=body))
    assert time.monotonic() - started < 0.5


def test_protocol_errors_are_still_coolbot_errors() -> None:
    """Callers that catch CoolbotError keep working unchanged."""
    assert issubclass(CoolbotProtocolError, CoolbotError)
    assert not issubclass(CoolbotProtocolError, CoolbotAuthError)
    assert not issubclass(CoolbotProtocolError, CoolbotConnectionError)


def test_an_unreadable_dashboard_fetch_is_ignored() -> None:
    """Only the account profile is load-bearing; a bad per-dashboard frame is not."""
    client = CoolbotClient("user@example.com", "pw")
    client._handle(Frame(cmd=CMD_DASH_GZIPPED, msg_id=1, body=b"garbage"))
    assert client._profile_error is None
    assert not client._profile_ready.is_set()
