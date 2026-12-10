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


async def test_health_check_closes_both_ingresses_while_api_waits(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    gw = gateway.Gateway(SimpleNamespace(session=None), asyncio.Lock())
    gw.policy = gateway.Policy(mode="vpn", country="JP", server="JP#1", proxy=True)
    gw.active_profile = tmp_path
    gw.process = Mock(returncode=None, wait=AsyncMock())
    gw.phase = "vpn"
    gw.refresh_at = time()
    gw.next_health = float("inf")
    wireguard.write_json(tmp_path / "lease.json", {"expires": time() + 60})

    started = asyncio.Event()
    cancelled = asyncio.Event()

    async def pending_refresh(*args: object) -> None:
        started.set()
        try:
            await asyncio.Future()
        finally:
            cancelled.set()

    monkeypatch.setattr(gateway, "refresh_profile", pending_refresh)
    monkeypatch.setattr(gateway, "CONFIG", tmp_path / "engine.json")
    verify = AsyncMock(side_effect=RuntimeError("tunnel down"))
    monkeypatch.setattr(gateway, "verify_ipv4", verify)
    guard = AsyncMock()
    monkeypatch.setattr(gateway, "guard", guard)

    async with asyncio.timeout(2):
        await gw._run_watch_cycle()
        await started.wait()
        assert gw.phase == "vpn"
        assert gw.refresh_task is not None and not gw.refresh_task.done()

        gw.next_health = 0
        await gw._run_watch_cycle()

    assert verify.await_count == 2
    assert all(call.args == (False, True) for call in guard.await_args_list)
    assert guard.await_count == 2
    assert cancelled.is_set()
    assert gw.refresh_task is None and gw.process is None
    assert gw.phase == "blocked"


@pytest.mark.parametrize("firewall_fails", [False, True])
async def test_denied_background_renewal_closes_route_and_clears_verified_profile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, firewall_fails: bool
) -> None:
    class AccessDenied(Exception):
        http_code = 401

    gw = gateway.Gateway(SimpleNamespace(session=None), asyncio.Lock())
    gw.policy = gateway.Policy(mode="vpn", proxy=True)
    process = Mock(returncode=None, wait=AsyncMock())
    gw.process = process
    gw.phase = "vpn"
    gw.active_profile = tmp_path
    gw.schedule_certificate({"refresh": time(), "expires": time() + 60})
    gw.next_health = float("inf")
    verified = tmp_path / "verified.json"
    wireguard.write_json(tmp_path / "lease.json", {"expires": time() + 60})
    wireguard.write_json(verified, {})
    monkeypatch.setattr(gateway, "ROOT", tmp_path)
    monkeypatch.setattr(gateway, "CONFIG", tmp_path / "engine.json")
    monkeypatch.setattr(gateway, "ProtonAPIError", AccessDenied)
    monkeypatch.setattr(gateway, "refresh_profile", AsyncMock(side_effect=AccessDenied()))
    guard = AsyncMock(side_effect=[RuntimeError("nft failed") if firewall_fails else None, None])
    monkeypatch.setattr(gateway, "guard", guard)

    def terminate_process() -> None:
        guard.assert_not_awaited()
        assert not verified.exists()
        if not firewall_fails:
            process.returncode = 0

    def kill_process() -> None:
        guard.assert_awaited_once_with(False, True)
        process.returncode = -9

    process.terminate.side_effect = terminate_process
    process.kill.side_effect = kill_process

    async with gw.lock:
        await gw._run_watch_cycle()
        assert gw.refresh_task is not None
        await asyncio.wait({gw.refresh_task})
        process.terminate.assert_called_once_with()
        if firewall_fails:
            process.kill.assert_called_once_with()
        else:
            process.kill.assert_not_called()
            assert gw.expiry_timer is None
        assert not verified.exists() and gw.status()["phase"] == "blocked"
    assert gw._next_watch_delay() == 0
    with pytest.raises(AccessDenied):
        await gw._run_watch_cycle()

    assert not verified.exists()
    assert gw.phase == "blocked"
    assert guard.await_count == 2
    assert all(call.args == (False, True) for call in guard.await_args_list)


async def test_denial_from_an_old_engine_cannot_stop_its_replacement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class AccessDenied(Exception):
        http_code = 403

    started = asyncio.Event()
    release = asyncio.Event()

    async def reject(*args: object) -> None:
        started.set()
        await release.wait()
        raise AccessDenied

    old_profile = tmp_path / "old"
    old_profile.mkdir()
    wireguard.write_json(old_profile / "lease.json", {})
    verified = tmp_path / "verified.json"
    wireguard.write_json(verified, {"folder": "new"})
    old_engine = Mock(returncode=None)
    new_engine = Mock(returncode=None)
    gw = gateway.Gateway(SimpleNamespace(session=None), asyncio.Lock())
    gw.active_profile = old_profile
    gw.process = old_engine
    gw.phase = "vpn"
    monkeypatch.setattr(gateway, "ROOT", tmp_path)
    monkeypatch.setattr(gateway, "ProtonAPIError", AccessDenied)
    monkeypatch.setattr(gateway, "refresh_profile", reject)

    async with asyncio.timeout(2):
        refresh = asyncio.create_task(gw.refresh_certificate())
        await started.wait()
        gw.process = new_engine
        gw.active_profile = tmp_path / "new"
        release.set()
        await refresh

    old_engine.kill.assert_not_called()
    new_engine.kill.assert_not_called()
    old_engine.terminate.assert_not_called()
    new_engine.terminate.assert_not_called()
    assert gw.status()["phase"] == "vpn"
    assert verified.exists()


async def test_denial_stops_engine_before_an_in_flight_firewall_update_finishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class AccessDenied(Exception):
        http_code = 403

    gw = gateway.Gateway(SimpleNamespace(session=None), asyncio.Lock())
    gw.process = Mock(returncode=None, wait=AsyncMock())
    gw.active_profile = tmp_path
    wireguard.write_json(tmp_path / "lease.json", {})
    monkeypatch.setattr(gateway, "ROOT", tmp_path)
    monkeypatch.setattr(gateway, "ProtonAPIError", AccessDenied)
    monkeypatch.setattr(gateway, "refresh_profile", AsyncMock(side_effect=AccessDenied()))

    opening = asyncio.Event()
    release = asyncio.Event()
    writes = []

    async def guard(ready: bool = False, proxy: bool = False) -> None:
        if ready:
            opening.set()
            await release.wait()
        writes.append(ready)

    monkeypatch.setattr(gateway, "guard", guard)

    async with asyncio.timeout(2):
        update = asyncio.create_task(gw._set_route_phase("vpn"))
        await opening.wait()
        renewal = asyncio.create_task(gw.refresh_certificate())
        await asyncio.sleep(0)
        assert gw.denied_process is gw.process
        gw.process.terminate.assert_called_once_with()
        release.set()
        with pytest.raises(RuntimeError, match="before it could open"):
            await update
        with pytest.raises(AccessDenied):
            await renewal

    assert writes == [True, False, False]
    assert gw.phase == "blocked"
    gw.process.terminate.assert_called_once_with()
