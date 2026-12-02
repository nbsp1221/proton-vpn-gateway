"""Short-lived adapter to Proton's official Linux client library."""

import asyncio
import getpass
import ipaddress
import json
import os
import secrets
import sys
import tempfile
import time
from contextlib import suppress
from pathlib import Path

from proton.sso import ProtonSSO
from proton.vpn.core.session_holder import ClientTypeMetadata, SessionHolder
from proton.vpn.session import VPNSession
from proton.vpn.session.certificates import Certificate, ExtName
from proton.vpn.session.credentials import VPNSecrets
from proton.vpn.session.servers.types import ServerFeatureEnum as Feature

os.umask(0o077)
KEYS = Path("/state/keys")
API = "/vpn/v1/certificate"


def write(path, data):
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as tmp:
        json.dump(data, tmp)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


async def session(login=False):
    holder = SessionHolder(ClientTypeMetadata(type="cli"))
    s = holder.session
    if login and not s.logged_in:
        username = input("Proton account: ").strip()
        s = holder.get_session_for(username)
        auth = await s.login(username, getpass.getpass("Proton password: "))
        if not auth.authenticated:
            raise ValueError("Login declined")
        if (
            auth.twofa_required
            and not (
                await s.provide_2fa_code(getpass.getpass("Authenticator code: "))
            ).success
        ):
            raise ValueError("Second factor declined")
    if not s.logged_in:
        raise ValueError("Proton sign-in required")
    if not s.vpn_account:
        await s.fetch_session_data()
    return s


async def browser_signin(form):
    holder = SessionHolder(ClientTypeMetadata(type="cli"))
    username = form["username"].strip()
    s = holder.get_session_for(username)
    if not s.logged_in and not (s.authenticated and s.needs_twofa):
        auth = await s.login(username, form["password"])
        if not auth.authenticated:
            return "declined"
    if s.needs_twofa:
        code = form.get("code", "").strip()
        if not code or not (await s.provide_2fa_code(code)).success:
            return "twofa"
    if not s.logged_in:
        return "declined"
    if not s.vpn_account:
        await s.fetch_session_data()
    write(ACCOUNT, s.AccountName)
    return "ready"


async def catalog(s):
    if not s.server_list or s.server_list.expired:
        await s.fetch_server_list()
    servers = await s.update_server_loads()
    rows = []
    for logical in servers:
        load = logical.data.get("Load")
        if (
            not logical.enabled
            or logical.tier > s.vpn_account.max_tier
            or (s.vpn_account.max_tier > 0 and logical.tier == 0)
            or type(load) is not int
            or not 0 <= load <= 100
            or Feature.IPV6 not in logical.features
            or any(f in logical.features for f in (Feature.SECURE_CORE, Feature.TOR))
        ):
            continue
        for peer in logical.physical_servers:
            if not (peer.enabled and peer.x25519_pk and peer.entry_ip):
                continue
            rows.append(
                {
                    "name": logical.name,
                    "country": logical.exit_country,
                    "city": logical.data.get("City", ""),
                    "load": load,
                    "endpoint": str(ipaddress.IPv4Address(peer.entry_ip)),
                    "public_key": peer.x25519_pk,
                    "label": str(peer.label or ""),
                }
            )
    if not rows:
        raise ValueError("No eligible servers")
    return rows


async def peer(s, row):
    KEYS.mkdir(mode=0o700, exist_ok=True)
    target = [row[k] for k in ("name", "endpoint", "public_key", "label")]
    for f in KEYS.glob("*.json"):
        cached = json.loads(f.read_text())
        if cached["target"] == target and cached.get("expiry", 0) > time.time() + 86400:
            return {
                "private_key": VPNSecrets(cached["seed"]).wireguard_privatekey,
                "expiry": cached["expiry"],
            }
    key = VPNSecrets()
    device = "pvg-" + secrets.token_hex(10)
    f = KEYS / (device + ".json")
    data = {"seed": key.ed25519_privatekey, "target": target}
    write(f, data)
    features = {
        "peerName": row["name"],
        "peerIp": row["endpoint"],
        "peerPublicKey": row["public_key"],
        "platform": "Linux",
    }
    if row["label"]:
        features["Bouncing"] = row["label"]
    res = await s.async_api_request(
        API,
        jsondata={
            "ClientPublicKey": key.ed25519_pk_pem,
            "Mode": "persistent",
            "DeviceName": device,
            "Features": features,
        },
    )
    cert = Certificate(cert_pem=res["Certificate"])
    label = cert.proton_extensions.get(ExtName.BOUNCING)
    if (
        (label.value_as_str if label else "") != row["label"]
        or not cert.has_valid_date
        or cert.proton_fingerprint != key.proton_fingerprint_from_x25519_pk
    ):
        raise ValueError("Certificate identity mismatch")
    data["expiry"] = res["ExpirationTime"]
    write(f, data)
    return {"private_key": key.wireguard_privatekey, "expiry": data["expiry"]}


ACCOUNT = Path("/state/proton-account.json")


def account_info():
    saved = SessionHolder(ClientTypeMetadata(type="cli")).session
    name = saved.AccountName or (
        json.loads(ACCOUNT.read_text()) if ACCOUNT.exists() else ""
    )
    if saved.logged_in and not ACCOUNT.exists():
        write(ACCOUNT, name)
    return {"account": name, "signed_in": saved.logged_in}


async def reconnect(form):
    saved = SessionHolder(ClientTypeMetadata(type="cli")).session
    linked = saved.AccountName or (
        json.loads(ACCOUNT.read_text()) if ACCOUNT.exists() else ""
    )
    username = form["username"].strip()
    if linked and linked.casefold() != username.casefold():
        return "different_account"
    # A failed password or second factor must not replace a working session.
    candidate = VPNSession(saved.appversion, saved.user_agent)
    committed = False
    try:
        result = await candidate.login(linked or username, form["password"])
        if not result.authenticated:
            return "declined"
        if result.twofa_required:
            code = form.get("code", "").strip()
            if not code or not (await candidate.provide_2fa_code(code)).success:
                return "twofa"
        await candidate.fetch_session_data()
        if not candidate.logged_in or not candidate.vpn_account:
            return "declined"
        # Use the SDK's session-persistence observer contract after verification.
        state = candidate.__getstate__()
        store = ProtonSSO(appversion=saved.appversion, user_agent=saved.user_agent)
        store._acquire_session_lock(candidate.AccountName, saved.__getstate__())
        store._release_session_lock(candidate.AccountName, state)
        committed = True
        write(ACCOUNT, candidate.AccountName)
        return "ready"
    finally:
        if not committed and candidate.authenticated:
            # Cleanup must preserve the original sign-in result.
            with suppress(Exception):
                await candidate.logout()


async def main():
    op = sys.argv[1]
    if op == "account":
        print(json.dumps(account_info()))
        return
    if op == "web-reconnect":
        print(json.dumps(await reconnect(json.load(sys.stdin))))
        return
    if op == "web-signin":
        print(json.dumps(await browser_signin(json.load(sys.stdin))))
        return
    s = await session(op == "signin")
    if op == "catalog":
        print(json.dumps(await catalog(s), separators=(",", ":")))
    elif op == "peer":
        print(json.dumps(await peer(s, json.load(sys.stdin))))
    elif op == "prune":
        keep = set(json.load(sys.stdin))
        for path in KEYS.glob("*.json"):
            info = json.loads(path.read_text())
            key = VPNSecrets(info["seed"])
            if key.wireguard_privatekey not in keep:
                await s.async_api_request(
                    API,
                    method="DELETE",
                    jsondata={"ClientPublicKey": key.ed25519_pk_pem},
                )
                path.unlink()
    elif op != "signin":
        raise ValueError("Unknown operation")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:  # noqa: BLE001 - SDK errors can contain account details.
        print("Proton operation failed: " + type(exc).__name__, file=sys.stderr)
        sys.exit(1)
