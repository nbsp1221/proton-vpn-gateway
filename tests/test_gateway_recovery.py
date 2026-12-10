from __future__ import annotations

import asyncio
from dataclasses import replace
from pathlib import Path
from time import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from proton.session.exceptions import ProtonAPINotReachable

from proton_vpn_gateway import gateway as g


@pytest.mark.parametrize(
    ("results", "hosts"),
    [([""], ["1.1.1.1"]), ([RuntimeError("TLS EOF"), ""], ["1.1.1.1", "8.8.8.8"])],
)
async def test_ipv4_verification_probes_only_until_success(
    results: list[str | RuntimeError], hosts: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    probe = AsyncMock(side_effect=results)
    monkeypatch.setattr(g, "proxy_request", probe)
    await g.verify_ipv4()
    assert [call.args[0] for call in probe.await_args_list] == hosts


async def test_failed_ipv4_still_blocks_the_route(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(g, "proxy_request", AsyncMock(side_effect=TimeoutError))
    with pytest.raises(RuntimeError, match="IPv4 HTTPS verification"):
        await g.verify_ipv4()


async def test_vpn_startup_rechecks_after_a_transient_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    probe = AsyncMock(side_effect=[RuntimeError("TLS EOF"), RuntimeError("TLS EOF"), ""])
    monkeypatch.setattr(g, "proxy_request", probe)

    await g.verify_vpn_startup()

    assert [call.args[0] for call in probe.await_args_list] == ["1.1.1.1", "8.8.8.8", "1.1.1.1"]


@pytest.mark.parametrize("winner", ["1.1.1.1", "8.8.8.8"])
async def test_vpn_startup_waits_for_either_probe_and_cancels_the_other(
    winner: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    cancelled: list[str] = []
    fallback_started = asyncio.Event()

    async def probe(host: str, *options: str) -> str:
        calls.append(host)
        if len(calls) <= 2:
            raise RuntimeError("Tunnel is starting")
        if host == "8.8.8.8":
            fallback_started.set()
        if host == winner:
            await fallback_started.wait()
            return ""
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(host)
            raise
        return ""

    monkeypatch.setattr(g, "proxy_request", probe)
    monkeypatch.setattr(g, "_VPN_STARTUP_RETRY_WINDOW", 3)

    await g.verify_vpn_startup()

    assert calls == ["1.1.1.1", "8.8.8.8", "1.1.1.1", "8.8.8.8"]
    assert cancelled == [host for host in ("1.1.1.1", "8.8.8.8") if host != winner]


@pytest.mark.parametrize("winner", ["1.1.1.1", "8.8.8.8"])
async def test_vpn_startup_retries_failed_probe_while_other_is_pending(
    winner: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []

    async def probe(host: str, *options: str) -> str:
        calls.append(host)
        if len(calls) <= 2 or (host == winner and calls.count(host) == 2):
            raise RuntimeError("Tunnel is starting")
        if host != winner:
            await asyncio.Event().wait()
        return ""

    monkeypatch.setattr(g, "proxy_request", probe)
    monkeypatch.setattr(g, "_VPN_STARTUP_RETRY_WINDOW", 4)

    await g.verify_vpn_startup()

    assert calls == ["1.1.1.1", "8.8.8.8", "1.1.1.1", "8.8.8.8", winner]


async def test_vpn_startup_stops_waiting_at_its_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    probe = AsyncMock(side_effect=RuntimeError("TLS EOF"))
    monkeypatch.setattr(g, "verify_ipv4", probe)
    monkeypatch.setattr(g, "_VPN_STARTUP_RETRY_WINDOW", 0.01)

    with pytest.raises(TimeoutError):
        await g.verify_vpn_startup()

    probe.assert_awaited_once_with()


def test_only_last_verified_entitled_profile_can_be_restored(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    session = SimpleNamespace(logged_in=True, UID="session-a")
    gateway = g.Gateway(SimpleNamespace(session=session), asyncio.Lock())
    policy = g.Policy(mode="vpn", country="JP")

    folder = tmp_path / "cert-verified"
    folder.mkdir()
    g.write_json(folder / "lease.json", {"expires": time() + 3600, "name": "JP#1"})
    g.write_json(folder / "config.json", {"endpoints": [{"peers": [{"address": "192.0.2.1"}]}]})

    assert gateway.last_verified_profile(policy, None, set()) is None

    g.write_json(
        tmp_path / "verified.json",
        {
            "folder": folder.name,
            "session": session.UID,
            "country": "JP",
            "server": "",
        },
    )

    assert gateway.last_verified_profile(policy, None, set()) == ("JP#1", folder)
    assert gateway.last_verified_profile(policy, "JP#2", set()) is None
    assert gateway.last_verified_profile(replace(policy, country="NL"), None, set()) is None
    assert gateway.last_verified_profile(replace(policy, server="JP#2"), None, set()) is None

    for failed in ("JP#1", "192.0.2.1"):
        assert gateway.last_verified_profile(policy, None, {failed}) is None

    session.logged_in = False
    assert gateway.last_verified_profile(policy, None, set()) is None

    session.logged_in, session.UID = True, "other-session"
    assert gateway.last_verified_profile(policy, None, set()) is None

    session.UID = "session-a"
    g.write_json(folder / "lease.json", {"expires": time() - 1, "name": "JP#1"})
    assert gateway.last_verified_profile(policy, None, set()) is None


async def test_manual_request_cannot_use_cached_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "CONFIG", tmp_path / "engine.json")
    monkeypatch.setattr(g, "POLICY", tmp_path / "policy.json")
    monkeypatch.setattr(g, "guard", AsyncMock())

    gateway = g.Gateway(None, asyncio.Lock())
    monkeypatch.setattr(gateway, "choose", AsyncMock(side_effect=ProtonAPINotReachable("offline")))

    with pytest.raises(ProtonAPINotReachable):
        await gateway.apply(g.Policy(mode="vpn", country="JP"), save=True)

    assert gateway.phase == "blocked"
    assert not g.CONFIG.exists()


async def test_unverified_credential_is_reused_only_within_its_scope(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    gateway = g.Gateway(
        SimpleNamespace(session=SimpleNamespace(UID="account", AccountName="alice@proton.me")),
        asyncio.Lock(),
    )
    gateway.policy = g.Policy(mode="vpn", country="NL", server="NL#1")

    folder = tmp_path / "cert-pending"
    folder.mkdir()
    meta = folder / "lease.json"
    g.write_json(
        meta,
        {
            "name": "NL#1",
            "expires": time() + 60,
            "session": "account",
            "account": "alice@proton.me",
            "pending": ["account", "NL", "NL#1"],
        },
    )

    candidate = tmp_path / "cert-new"
    assert await gateway.profile(None, "NL#1", candidate, set()) == folder

    # Another account must not touch or delete Alice's pending certificate metadata.
    gateway.holder.session.UID = "another-account"
    gateway.holder.session.AccountName = "bob@proton.me"
    revoke = AsyncMock(side_effect=RuntimeError("offline"))
    monkeypatch.setattr(g, "revoke", revoke)

    await gateway.discard_pending(keep_name="NL#1")

    assert meta.exists()
    revoke.assert_not_awaited()

    # Same session switching server marks the candidate discarded without losing owner metadata.
    gateway.holder.session.UID = "account"
    gateway.holder.session.AccountName = "alice@proton.me"
    await gateway.discard_pending(keep_name="NL#2")

    assert meta.exists()
    updated = g.json.loads(meta.read_text())
    assert updated["discarded"] is True
    assert updated["session"] == "account"
    assert updated["account"] == "alice@proton.me"
    assert "pending" not in updated
    revoke.assert_awaited_once_with(gateway.holder.session, folder, missing_ok=True)

    # Discarded candidate cannot be reused even within the same session.
    issue_mock = AsyncMock()
    monkeypatch.setattr(g, "issue", issue_mock)
    assert await gateway.profile(None, "NL#1", candidate, set()) == candidate
    issue_mock.assert_awaited_once()


async def test_cold_automatic_profile_is_retried_before_selecting_an_alternative(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    gateway = g.Gateway(SimpleNamespace(session=SimpleNamespace(UID="owner")), asyncio.Lock())
    gateway.policy = g.Policy(mode="vpn", country="NL")
    servers = [
        SimpleNamespace(
            name=n,
            features=[g.Feature.IPV6],
            exit_country="NL",
            physical_servers=[SimpleNamespace(enabled=True, entry_ip=ip)],
        )
        for n, ip in [("NL#1", "192.0.2.1"), ("NL#2", "192.0.2.2")]
    ]
    catalog = SimpleNamespace(
        user_tier=2,
        get_available_servers=lambda *_: servers,
        get_fastest_server=lambda eligible: list(eligible)[-1],
    )

    monkeypatch.setattr(gateway, "catalog", AsyncMock(return_value=catalog))
    monkeypatch.setattr(gateway, "stop", AsyncMock())

    cold = tmp_path / "cert-cold"
    cold.mkdir()
    g.write_json(
        cold / "lease.json",
        {"name": "NL#1", "expires": time() + 60, "pending": gateway.profile_scope(gateway.policy)},
    )

    await gateway._cleanup_failed_apply(cold, "NL#1", "192.0.2.1", connectivity_failed=True)
    assert not gateway.failed_targets
    assert (await gateway.choose(gateway.policy, recovering=True))[1] == "NL#1"

    unused = tmp_path / "cert-unused"
    assert await gateway.profile(catalog, "NL#1", unused, set()) == cold

    await gateway._cleanup_failed_apply(unused, "NL#1", "192.0.2.1", connectivity_failed=True)
    assert gateway.failed_targets == {"NL#1", "192.0.2.1"}
    assert (await gateway.choose(gateway.policy, recovering=True, excluded=gateway.failed_targets))[
        1
    ] == "NL#2"


async def test_recovery_preserves_reviewed_loads_until_the_operator_changes_route(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)
    monkeypatch.setattr(g, "POLICY", tmp_path / "policy.json")
    monkeypatch.setattr(g, "guard", AsyncMock())
    monkeypatch.setattr(g, "verify_ipv4", AsyncMock())

    gw = g.Gateway(None, asyncio.Lock())
    gw.policy = g.Policy(mode="vpn", country="NL")
    gw.reviewed_loads_expiration = 123

    monkeypatch.setattr(gw, "stop", AsyncMock())
    monkeypatch.setattr(gw, "_start_engine", AsyncMock())
    gw.process = Mock(returncode=None)
    monkeypatch.setattr(gw, "fetch_addresses", AsyncMock())
    endpoint = {"peers": [{"address": "192.0.2.1"}]}
    monkeypatch.setattr(
        gw, "_resolve_vpn_profile", AsyncMock(return_value=("NL#1", None, endpoint))
    )

    await gw.apply(gw.policy, recovering=True)
    assert gw.address_task is not None
    await gw.address_task
    assert gw.reviewed_loads_expiration == 123

    await gw.apply(g.Policy(mode="blocked"), save=True)
    assert gw.reviewed_loads_expiration is None


async def test_verified_profile_is_not_reused_by_another_proton_account(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    folder = tmp_path / "cert-account-a"
    folder.mkdir()
    g.write_json(
        folder / "lease.json",
        {"name": "JP#1", "expires": time() + 3600, "session": "session-a"},
    )
    g.write_json(folder / "config.json", {"endpoints": [{"peers": [{"address": "192.0.2.1"}]}]})

    session = SimpleNamespace(UID="session-b")
    gw = g.Gateway(SimpleNamespace(session=session), asyncio.Lock())
    gw.policy = g.Policy(mode="vpn", country="JP")

    issue_mock = AsyncMock()
    monkeypatch.setattr(g, "issue", issue_mock)

    candidate = tmp_path / "cert-account-b"
    selected = await gw.profile(None, "JP#1", candidate, set())

    assert selected == candidate
    issue_mock.assert_awaited_once()


async def test_retire_revokes_previous_session_for_same_account_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    same_account = tmp_path / "cert-same-account"
    same_account.mkdir()
    g.write_json(
        same_account / "lease.json",
        {
            "name": "JP#1",
            "expires": time() + 3600,
            "session": "old-session-uid",
            "account": "alice@proton.me",
        },
    )

    other_account = tmp_path / "cert-other-account"
    other_account.mkdir()
    g.write_json(
        other_account / "lease.json",
        {
            "name": "NL#1",
            "expires": time() + 3600,
            "session": "bob-session-uid",
            "account": "bob@proton.me",
        },
    )

    session = SimpleNamespace(UID="new-session-uid", AccountName="Alice@Proton.me")
    gw = g.Gateway(SimpleNamespace(session=session), asyncio.Lock())
    revoke_mock = AsyncMock()
    monkeypatch.setattr(g, "revoke", revoke_mock)

    await gw.retire()

    revoke_mock.assert_awaited_once_with(session, same_account, keep_if_missing=True)


async def test_cross_session_retire_preserves_handle_when_proton_reports_zero_count(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    folder = tmp_path / "cert-reassigned"
    folder.mkdir()
    g.write_json(
        folder / "lease.json",
        {
            "name": "JP#1",
            "expires": time() + 3600,
            "session": "old-uid",
            "account": "ops@example.com",
        },
    )
    g.write_json(folder / "revoke.json", {"ClientPublicKey": "pk-original"})
    g.write_json(folder / "config.json", {"endpoints": []})

    # Reassigned login address under a different account gets Count=0: keep revocation handle.
    other_owner = SimpleNamespace(
        UID="new-uid",
        AccountName="ops@example.com",
        async_api_request=AsyncMock(return_value={"Count": 0}),
    )
    await g.Gateway(SimpleNamespace(session=other_owner), asyncio.Lock()).retire()
    assert (folder / "revoke.json").exists()
    assert (folder / "lease.json").exists()

    # Original account re-logging in gets Count=1: revokes and deletes local folder.
    true_owner = SimpleNamespace(
        UID="returned-uid",
        AccountName="ops@example.com",
        async_api_request=AsyncMock(return_value={"Count": 1}),
    )
    await g.Gateway(SimpleNamespace(session=true_owner), asyncio.Lock()).retire()
    assert not folder.exists()


async def test_last_verified_profile_skips_discarded_lease_after_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(g, "ROOT", tmp_path)

    session = SimpleNamespace(logged_in=True, UID="session-a", AccountName="alice@proton.me")
    policy = g.Policy(mode="vpn", country="NL", server="NL#1")

    folder = tmp_path / "cert-interrupted"
    folder.mkdir()
    g.write_json(
        folder / "lease.json",
        {
            "name": "NL#1",
            "expires": time() + 3600,
            "session": "session-a",
            "account": "alice@proton.me",
            "pending": ["session-a", "NL", "NL#1"],
        },
    )
    g.write_json(folder / "config.json", {"endpoints": [{"peers": [{"address": "192.0.2.1"}]}]})
    g.write_json(
        tmp_path / "verified.json",
        {
            "folder": folder.name,
            "session": "session-a",
            "country": "NL",
            "server": "NL#1",
        },
    )

    gw = g.Gateway(SimpleNamespace(session=session), asyncio.Lock())
    gw.policy = policy
    monkeypatch.setattr(g, "revoke", AsyncMock(side_effect=RuntimeError("offline")))
    await gw.discard_pending(keep_name="NL#2")

    # Simulate gateway restart with the persisted verified.json + discarded lease.json.
    restarted = g.Gateway(SimpleNamespace(session=session), asyncio.Lock())
    assert restarted.last_verified_profile(policy, None, set()) is None


async def test_lost_issue_response_cleans_up_for_same_session_and_preserves_for_other_account(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from proton_vpn_gateway import wireguard as wg

    monkeypatch.setattr(g, "ROOT", tmp_path)

    peer = SimpleNamespace(enabled=True, entry_ip="198.51.100.10", x25519_pk="pubkey==", label="")
    server = SimpleNamespace(
        name="JP#1",
        enabled=True,
        tier=2,
        features=[g.Feature.IPV6],
        physical_servers=[peer],
        get_random_physical_server=lambda: peer,
    )
    catalog = SimpleNamespace(user_tier=2, get_by_name=lambda _name: server)
    monkeypatch.setattr(
        wg,
        "VPNSecrets",
        lambda: SimpleNamespace(
            ed25519_pk_pem="pk-lost-response",
            wireguard_privatekey="priv==",
            proton_fingerprint_from_x25519_pk="fp",
        ),
    )

    session_a = SimpleNamespace(
        UID="uid-a",
        AccountName="alice@proton.me",
        async_api_request=AsyncMock(side_effect=TimeoutError("lost response")),
    )
    candidate = tmp_path / "cert-lost"
    with pytest.raises(TimeoutError):
        await wg.issue(session_a, candidate, "JP#1", catalog, scope=["uid-a", "JP", ""])

    assert (candidate / "revoke.json").exists()
    assert (candidate / "owner.json").exists()
    assert not (candidate / "lease.json").exists()

    # Different account must not touch or delete Account A's revocation handle.
    session_b = SimpleNamespace(
        UID="uid-b",
        AccountName="bob@proton.me",
        async_api_request=AsyncMock(return_value={"Count": 0}),
    )
    await g.Gateway(SimpleNamespace(session=session_b), asyncio.Lock()).retire()
    session_b.async_api_request.assert_not_awaited()
    assert (candidate / "revoke.json").exists()
    assert (candidate / "owner.json").exists()

    # Same session cleans up even when Count=0 (e.g. failed issuance never created a cert).
    session_a.async_api_request = AsyncMock(return_value={"Count": 0})
    await g.Gateway(SimpleNamespace(session=session_a), asyncio.Lock()).retire()
    session_a.async_api_request.assert_awaited_once()
    assert not candidate.exists()
