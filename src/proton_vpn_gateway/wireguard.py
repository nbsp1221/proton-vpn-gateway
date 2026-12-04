"""Issue and revoke Proton WireGuard certificates for sing-box."""

from __future__ import annotations

import ipaddress
import json
import logging
import os
import random
from collections.abc import Collection
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from proton.vpn.session.certificates import Certificate, ExtName
from proton.vpn.session.credentials import VPNSecrets
from proton.vpn.session.servers.types import ServerFeatureEnum

log = logging.getLogger(__name__)

CERTIFICATES = "/vpn/v1/certificate"
_CERT_PAGE_LIMIT = 50


def write_json(path: Path, value: Any) -> None:
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(value))
    temporary.replace(path)


def session_account(session: Any) -> str | None:
    account = getattr(session, "AccountName", None)
    if isinstance(account, str):
        normalized = account.strip().lower()
        if normalized:
            return normalized
    return None


def certificate_lease(
    issued: dict[str, Any],
    request: dict[str, Any],
    fingerprint: str,
) -> dict[str, Any]:
    cert = Certificate(cert_pem=issued["Certificate"])
    label = cert.proton_extensions.get(ExtName.BOUNCING)
    expires = cert.validity_date.timestamp()
    refresh = issued["RefreshTime"]

    if (
        not cert.has_valid_date
        or not fingerprint
        or cert.proton_fingerprint != fingerprint
        or (label.value_as_str if label else "") != request["Features"].get("Bouncing", "")
        or expires != issued["ExpirationTime"]
        or not cert.issued_date.timestamp() <= refresh < expires
    ):
        raise ValueError("Unexpected Proton certificate identity, peer label or lifetime")

    return {
        "name": request["Features"]["peerName"],
        "refresh": refresh,
        "expires": expires,
        "request": request,
        "fingerprint": fingerprint,
    }


def endpoint_config(key: Any, peer: Any, ipv6: bool) -> dict[str, Any]:
    addresses = ["10.2.0.2/32"]
    if ipv6:
        addresses.append("2a07:b944::2:2/128")

    return {
        "type": "wireguard",
        "tag": "proton",
        "address": addresses,
        "private_key": key.wireguard_privatekey,
        "peers": [
            {
                "address": str(ipaddress.ip_address(peer.entry_ip)),
                "port": 51820,
                "public_key": peer.x25519_pk,
                "allowed_ips": ["0.0.0.0/0", "::/0"],
                "persistent_keepalive_interval": 25,
            }
        ],
    }


def available_peers(server: Any, excluded: Collection[str]) -> list[Any]:
    return [
        peer for peer in server.physical_servers if peer.enabled and peer.entry_ip not in excluded
    ]


def _select_peer(server: Any, excluded: Collection[str]) -> Any:
    if excluded:
        peers = available_peers(server, excluded)
        if not peers:
            raise ValueError("No available WireGuard peer for this server")
        peer = random.choice(peers)
    else:
        peer = server.get_random_physical_server()

    if not peer.enabled or not peer.x25519_pk or not peer.entry_ip:
        raise ValueError("Selected peer is not available for WireGuard")

    return peer


async def issue(
    session: Any,
    folder: Path,
    name: str,
    catalog: Any = None,
    *,
    scope: list[str],
    excluded: Collection[str] = frozenset(),
) -> None:
    if catalog is None:
        catalog = await session.fetch_server_list()

    server = catalog.get_by_name(name)
    if not server.enabled or server.tier > catalog.user_tier:
        raise ValueError("Server unavailable for this account")

    peer = _select_peer(server, excluded)

    folder.mkdir(mode=0o700, exist_ok=False)
    key = VPNSecrets()

    # Save requester ownership and revocation handle before the request,
    # including for lost responses.
    owner: dict[str, Any] = {"session": scope[0]}
    account = session_account(session)
    if account:
        owner["account"] = account
    write_json(folder / "owner.json", owner)
    handle = folder / "revoke.json"
    handle.write_text(json.dumps({"ClientPublicKey": key.ed25519_pk_pem}))

    features: dict[str, Any] = {
        "peerName": server.name,
        "peerIp": peer.entry_ip,
        "peerPublicKey": peer.x25519_pk,
        "platform": "Linux",
    }
    if peer.label:
        features["Bouncing"] = peer.label

    request: dict[str, Any] = {
        "ClientPublicKey": key.ed25519_pk_pem,
        "Mode": "persistent",
        "DeviceName": "proton-vpn-gateway-" + os.urandom(6).hex(),
        "Features": features,
    }

    issued = await session.async_api_request(CERTIFICATES, method="POST", jsondata=request)
    lease = certificate_lease(issued, request, key.proton_fingerprint_from_x25519_pk)
    lease["session"] = scope[0]
    if account:
        lease["account"] = account
    lease["pending"] = scope

    config = {
        "endpoints": [endpoint_config(key, peer, ServerFeatureEnum.IPV6 in server.features)],
    }
    (folder / "config.json").write_text(json.dumps(config))
    log.info("Issued certificate for %s (%s)", server.name, peer.entry_ip)
    write_json(folder / "lease.json", lease)


async def _find_saved_certificate(
    session: Any,
    field: str,
    value: str,
) -> dict[str, Any]:
    params: dict[str, Any] = {"Mode": "persistent", "Limit": _CERT_PAGE_LIMIT}

    while True:
        page = await session.async_api_request(
            CERTIFICATES + "/all?" + urlencode(params),
            method="GET",
        )
        rows: list[dict[str, Any]] = page["Certificates"]

        # The API can return the same PEM with different whitespace.
        found = next((row for row in rows if row[field].split() == value.split()), None)
        if found:
            return found

        if len(rows) < params["Limit"] or rows[-1]["SerialNumber"] == params.get("BeginID"):
            raise ValueError("Saved Proton certificate was not found")

        params["BeginID"] = rows[-1]["SerialNumber"]


async def _recover_legacy_lease(
    session: Any,
    folder: Path,
    lease: dict[str, Any],
) -> dict[str, Any]:
    # Older profiles stored the serial and expiry only. Recover the original
    # request from the same listing used by Proton's account dashboard.
    handle = json.loads((folder / "revoke.json").read_text())
    if "SerialNumber" in handle:
        field, value = "SerialNumber", handle["SerialNumber"]
    else:
        field, value = "ClientKey", handle["ClientPublicKey"]

    found = await _find_saved_certificate(session, field, value)

    peer = json.loads((folder / "config.json").read_text())["endpoints"][0]["peers"][0]
    features = found["Features"]
    if (features["peerName"], features["peerIp"], features["peerPublicKey"]) != (
        lease["name"],
        peer["address"],
        peer["public_key"],
    ):
        raise ValueError("Saved Proton certificate did not match the active peer")

    request = {
        "Mode": "persistent",
        "ClientPublicKey": found["ClientKey"],
        "DeviceName": found["DeviceName"],
        "Features": features,
    }
    updated = certificate_lease(found, request, found["ClientKeyFingerprint"])
    for key_name in ("session", "account"):
        if key_name in lease:
            updated[key_name] = lease[key_name]
    return updated


async def _renew_existing_lease(
    session: Any,
    folder: Path,
    lease: dict[str, Any],
) -> dict[str, Any]:
    # A lost renewal response can change the serial. The public key still
    # revokes exactly this profile, including profiles saved by older builds.
    write_json(folder / "revoke.json", {"ClientPublicKey": lease["request"]["ClientPublicKey"]})

    issued = await session.async_api_request(
        CERTIFICATES,
        method="POST",
        jsondata={**lease["request"], "Renew": True},
    )
    updated = certificate_lease(issued, lease["request"], lease["fingerprint"])
    if updated["expires"] <= lease["expires"]:
        raise ValueError("Proton did not extend the certificate expiry")

    for key_name in ("session", "account"):
        if key_name in lease:
            updated[key_name] = lease[key_name]
    return updated


async def refresh_profile(
    session: Any,
    folder: Path,
    lease: dict[str, Any],
) -> dict[str, Any]:
    if "refresh" not in lease:
        updated = await _recover_legacy_lease(session, folder, lease)
    else:
        updated = await _renew_existing_lease(session, folder, lease)

    write_json(folder / "lease.json", updated)
    return updated


async def revoke(
    session: Any,
    folder: Path,
    *,
    missing_ok: bool = False,
    keep_if_missing: bool = False,
) -> bool:
    handle = folder / "revoke.json"
    target = json.loads(handle.read_text())

    if set(target) not in ({"SerialNumber"}, {"ClientPublicKey"}) or not all(target.values()):
        raise ValueError("Missing unique revocation handle")

    result = await session.async_api_request(
        CERTIFICATES,
        method="DELETE",
        jsondata=target,
    )
    count = result.get("Count")
    if count == 0 and keep_if_missing:
        return False
    if count != 1 and not (missing_ok and count == 0):
        raise RuntimeError(f"Unexpected revocation count: {count}")

    (folder / "config.json").unlink(missing_ok=True)
    (folder / "lease.json").unlink(missing_ok=True)
    (folder / "owner.json").unlink(missing_ok=True)
    handle.unlink()
    folder.rmdir()

    log.info("Revoked %s certificate(s) in %s", count, folder.name)
    return True
