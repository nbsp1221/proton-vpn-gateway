from __future__ import annotations

import asyncio
import json
from pathlib import Path
from time import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from proton_vpn_gateway import gateway, wireguard


@pytest.mark.parametrize(
    "change",
    [{"RefreshTime": 99}, {"RefreshTime": 200}, {"ExpirationTime": 210}],
)
def test_inconsistent_proton_timestamps_cannot_extend_a_lease(
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, int],
) -> None:
    certificate = SimpleNamespace(
        has_valid_date=True,
        proton_extensions={},
        proton_fingerprint="same-key",
        issued_date=Mock(timestamp=Mock(return_value=100)),
        validity_date=Mock(timestamp=Mock(return_value=200)),
    )
    monkeypatch.setattr(wireguard, "Certificate", Mock(return_value=certificate))

    response = {"Certificate": "test", "RefreshTime": 150, "ExpirationTime": 200, **change}
    with pytest.raises(ValueError, match="lifetime"):
        wireguard.certificate_lease(response, {"Features": {"peerName": "test"}}, "same-key")


async def test_failed_renewal_preserves_lease_and_key_revocation_handle(tmp_path: Path) -> None:
    request = {"Mode": "persistent", "ClientPublicKey": "test-key", "Features": {}}
    lease = {"name": "test", "request": request, "refresh": 1, "expires": 100}

    wireguard.write_json(tmp_path / "lease.json", lease)
    wireguard.write_json(tmp_path / "revoke.json", {"SerialNumber": "old"})

    session = SimpleNamespace(async_api_request=AsyncMock(side_effect=TimeoutError))
    with pytest.raises(TimeoutError):
        await wireguard.refresh_profile(session, tmp_path, lease)

    session.async_api_request.assert_awaited_once_with(
        wireguard.CERTIFICATES,
        method="POST",
        jsondata={**request, "Renew": True},
    )
    assert json.loads((tmp_path / "lease.json").read_text()) == lease
    assert json.loads((tmp_path / "revoke.json").read_text()) == {"ClientPublicKey": "test-key"}


async def test_expiry_terminates_only_its_engine_even_if_gateway_lock_is_busy() -> None:
    gw = gateway.Gateway(None, asyncio.Lock())
    first, second = Mock(returncode=None), Mock(returncode=None)

    gw.process = first
    gw.schedule_certificate({"refresh": time(), "expires": time() + 100})
    previous = gw.expiry_timer

    gw.process = second
    gw.schedule_certificate({"refresh": time(), "expires": time()})

    async with gw.lock:
        await asyncio.sleep(0.01)

    assert previous is not None and previous.cancelled()
    first.kill.assert_not_called()
    second.kill.assert_called_once_with()


async def test_retryable_refresh_uses_sdk_backoff_and_cap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gw = gateway.Gateway(SimpleNamespace(session=None), asyncio.Lock())
    gw.active_profile = tmp_path
    wireguard.write_json(tmp_path / "lease.json", {})

    monkeypatch.setattr(
        gateway,
        "refresh_profile",
        AsyncMock(side_effect=gateway.ProtonAPINotReachable("offline")),
    )
    backoff = Mock(side_effect=[3, 70])
    monkeypatch.setattr(gateway, "generate_backoff_value", backoff)
    monkeypatch.setattr(
        gateway.VPNPubkeyCredentials,
        "get_refresh_interval_in_seconds",
        Mock(return_value=60),
    )

    for attempt, delay in enumerate((3, 60)):
        start = time()
        await gw.refresh_certificate()

        backoff.assert_called_with(attempt)
        assert gw.refresh_at is not None
        assert start + delay <= gw.refresh_at <= time() + delay

    assert gw.failed_refresh_attempts == 2
