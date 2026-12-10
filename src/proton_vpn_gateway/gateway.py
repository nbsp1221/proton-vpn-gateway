"""Apply one saved egress policy to the app proxy and forwarded exit traffic."""

from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import os
import secrets
import time
import uuid
from collections.abc import Collection
from contextlib import suppress
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from litestar import get, patch, post
from litestar.exceptions import HTTPException
from litestar.handlers import HTTPRouteHandler
from litestar.params import JSONBody
from proton.session.exceptions import ProtonAPIError, ProtonAPINotAvailable, ProtonAPINotReachable
from proton.vpn.core.refresher.certificate_refresher import generate_backoff_value
from proton.vpn.session.credentials import VPNPubkeyCredentials
from proton.vpn.session.servers.types import ServerFeatureEnum as Feature

from proton_vpn_gateway.firewall import ruleset
from proton_vpn_gateway.wireguard import (
    available_peers,
    issue,
    refresh_profile,
    revoke,
    session_account,
    write_json,
)

log = logging.getLogger(__name__)

ROOT = Path.home() / ".config" / "gateway"
POLICY = ROOT / "policy.json"
CONFIG = ROOT / "sing-box.json"

HEALTH_INTERVAL = 60
ENGINE_STOP_TIMEOUT = 10  # sing-box CLI FatalStopTimeout
_ENGINE_READY_TIMEOUT = 5
_ENGINE_READY_INTERVAL = 0.1
_ENGINE_API_PORT = 17898
_VPN_STARTUP_RETRY_WINDOW = 8
_IPV4_PROBE_TARGETS = ("1.1.1.1", "8.8.8.8")
_OVERLOAD_THRESHOLD = 91
_REBALANCE_MAX_LOAD = 90


class InvalidPolicy(ValueError):
    """The requested settings cannot identify a supported route."""


@dataclass
class Policy:
    mode: str = "blocked"
    country: str = ""
    server: str = ""
    proxy: bool = False
    block_off: bool = False

    def validate(self) -> None:
        if self.mode not in ("blocked", "vpn", "off"):
            raise InvalidPolicy("Unknown connection mode.")

        if type(self.proxy) is not bool or type(self.block_off) is not bool:
            raise InvalidPolicy("Invalid proxy or VPN-off setting.")

        if not isinstance(self.country, str) or not isinstance(self.server, str):
            raise InvalidPolicy("Invalid route selection.")

        if (
            self.mode == "vpn"
            and self.country
            and not (self.country.isascii() and len(self.country) == 2 and self.country.isalpha())
        ):
            raise InvalidPolicy("Invalid country.")

        if self.mode == "vpn" and self.server and not self.country:
            raise InvalidPolicy("Choose a country for the pinned server.")


@dataclass
class Selection:
    country: str
    server: str = ""


def routable(server: Any) -> bool:
    return (
        Feature.IPV6 in server.features
        and Feature.SECURE_CORE not in server.features
        and Feature.TOR not in server.features
    )


async def run(
    *args: str,
    stdin: str | None = None,
    timeout: float = 12,
    env: dict[str, str] | None = None,
    log_failure: bool = True,
) -> str:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.PIPE if stdin else asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )

    try:
        out, err = await asyncio.wait_for(
            proc.communicate(stdin.encode() if stdin else None),
            timeout,
        )
    except BaseException:
        if proc.returncode is None:
            proc.kill()
        await proc.wait()
        raise

    if proc.returncode:
        # Commands receive file paths and fixed probe URLs, never a credential argument.
        if log_failure:
            log.warning(
                "%s exited %d: %s",
                args[0],
                proc.returncode,
                err.decode(errors="replace")[:240],
            )
        raise RuntimeError(f"{args[0]} failed.")

    return out.decode()


async def guard(ready: bool = False, proxy: bool = False) -> None:
    await run("nft", "-f", "-", stdin=ruleset(ready=ready, proxy=proxy))


def terminate_engine(process: asyncio.subprocess.Process) -> None:
    if process.returncode is None:
        with suppress(ProcessLookupError):
            process.terminate()


async def wait_for_engine_stop(process: asyncio.subprocess.Process) -> None:
    if process.returncode is not None:
        return
    try:
        await asyncio.wait_for(process.wait(), ENGINE_STOP_TIMEOUT)
    except TimeoutError:
        with suppress(ProcessLookupError):
            process.kill()
        await process.wait()


def engine_config(endpoint: dict[str, Any] | None) -> dict[str, Any]:
    vpn = endpoint is not None
    tag = "proton" if vpn else "wan"
    resolver = (
        {"type": "udp", "tag": "resolver", "server": "10.2.0.1", "detour": tag}
        if vpn
        else {"type": "local", "tag": "resolver"}
    )

    rules: list[dict[str, Any]] = [
        {"inbound": "exit-dns", "action": "hijack-dns"},
        {"inbound": "app", "action": "resolve", "server": "resolver"},
    ]
    if vpn:
        rules.append(
            {
                "inbound": "exit",
                "ip_cidr": ["10.2.0.1/32"],
                "port": [53],
                "action": "route",
                "outbound": tag,
            }
        )
    rules.append({"inbound": ["app", "exit"], "ip_is_private": True, "action": "reject"})

    config: dict[str, Any] = {
        "log": {"level": "warn"},
        "inbounds": [
            {"type": "http", "tag": "app", "listen": "0.0.0.0", "listen_port": 8888},
            {
                "type": "direct",
                "tag": "exit-dns",
                "listen": os.environ["TRANSIT_GATEWAY"],
                "listen_port": 53,
            },
            {
                "type": "tun",
                "tag": "exit",
                "interface_name": "sbtun",
                "auto_route": True,
                "auto_redirect": True,
                "include_interface": [os.environ["TRANSIT_INTERFACE"]],
                # Keep client-selected resolvers on the selected route.
                "dns_mode": "disabled",
                "stack": "system",
                "address": ["172.29.255.1/30", "fd69:3:1::1/126"],
            },
        ],
        "dns": {"servers": [resolver], "final": "resolver"},
        "route": {
            "rules": rules,
            "final": tag,
            "auto_detect_interface": True,
        },
    }

    if vpn:
        config["endpoints"] = [endpoint]
    else:
        config["outbounds"] = [{"type": "direct", "tag": "wan"}]

    return config


async def proxy_request(host: str, *options: str) -> str:
    return await run(
        "setpriv",
        "--no-new-privs",
        "--inh-caps=-all",
        "--ambient-caps=-all",
        "curl",
        "--silent",
        "--show-error",
        "--fail",
        "--max-time",
        "8",
        "--noproxy",
        "",
        "--proxy",
        "http://127.0.0.1:8888",
        *options,
        "https://" + host,
    )


async def public_address(family: int) -> str:
    async def address(host: str) -> str:
        ip = ipaddress.ip_address((await proxy_request(host)).strip())
        if ip.version != family or not ip.is_global:
            raise ValueError("Unexpected exit address.")
        return str(ip)

    try:
        return await address(f"api{family}.ipify.org")
    except (RuntimeError, TimeoutError, ValueError):
        return await address(f"ipv{family}.icanhazip.com")


async def probe_ipv4(host: str) -> bool:
    try:
        await proxy_request(host, "--head", "--output", "/dev/null")
    except (RuntimeError, TimeoutError):
        return False
    return True


async def verify_ipv4() -> None:
    for host in _IPV4_PROBE_TARGETS:
        if await probe_ipv4(host):
            return
    raise RuntimeError("The route did not pass IPv4 HTTPS verification.")


async def retry_ipv4_probe(host: str, first_attempt: asyncio.Task[bool] | None = None) -> None:
    if first_attempt is not None:
        if await first_attempt:
            return
        await asyncio.sleep(1)

    while not await probe_ipv4(host):
        await asyncio.sleep(1)


async def verify_vpn_startup() -> None:
    try:
        await verify_ipv4()
    except RuntimeError:
        pass
    else:
        return

    # A new tunnel can exchange WireGuard packets before passing an HTTPS probe.
    primary_host, fallback_host = _IPV4_PROBE_TARGETS
    loop = asyncio.get_running_loop()
    deadline = loop.time() + _VPN_STARTUP_RETRY_WINDOW
    async with asyncio.timeout_at(deadline), asyncio.TaskGroup() as tasks:
        await asyncio.sleep(1)
        primary = tasks.create_task(probe_ipv4(primary_host))
        # Start the fallback after a failure or if waiting longer would crowd it out.
        await asyncio.wait((primary,), timeout=(deadline - loop.time()) / 2)
        if primary.done() and primary.result():
            return

        probes = (
            tasks.create_task(retry_ipv4_probe(primary_host, primary)),
            tasks.create_task(retry_ipv4_probe(fallback_host)),
        )
        _, pending = await asyncio.wait(probes, return_when=asyncio.FIRST_COMPLETED)
        for probe in pending:
            probe.cancel()


class Gateway:
    def __init__(self, holder: Any, lock: asyncio.Lock) -> None:
        self.holder = holder
        self.lock = lock
        self.firewall_lock = asyncio.Lock()
        self.policy = Policy()

        self.process: asyncio.subprocess.Process | None = None
        self.denied_process: asyncio.subprocess.Process | None = None
        self.phase = "blocked"
        self.message = ""
        self.name = ""
        self.ips: list[str] = []

        self.address_task: asyncio.Task[None] | None = None
        self.monitor: asyncio.Task[None] | None = None
        self.failed_targets: set[str] = set()
        self.reviewed_loads_expiration: float | None = None
        self.next_health: float = 0
        self.recovery_delay: float = 0
        self.policy_changed = asyncio.Event()

        self.active_profile: Path | None = None
        self.entry_ip: str | None = None
        self.expiry_timer: asyncio.TimerHandle | None = None
        self.refresh_at: float | None = None
        self.refresh_task: asyncio.Task[None] | None = None
        self.failed_refresh_attempts = 0

    def _is_engine_running(self) -> bool:
        return (
            self.process is not None
            and self.process is not self.denied_process
            and self.process.returncode is None
        )

    def _route_ready(self, phase: str) -> bool:
        return phase != "blocked" and self._is_engine_running()

    async def _update_firewall(self, phase: str, proxy: bool) -> bool:
        async with self.firewall_lock:
            ready = self._route_ready(phase)
            await guard(ready, proxy)
            if ready and not self._route_ready(phase):
                await guard()
                return False
            return ready

    async def _set_route_phase(self, phase: str) -> None:
        ready = await self._update_firewall(phase, self.policy.proxy)
        if phase != "blocked" and not ready:
            raise RuntimeError("The verified route stopped before it could open.")
        self.phase = phase

    async def _close_denied_route(self, process: asyncio.subprocess.Process | None) -> None:
        stopped = None
        if process is not None:
            # Start teardown before a pending firewall update can finish opening the proxy.
            terminate_engine(process)
            stopped = asyncio.create_task(wait_for_engine_stop(process))
        try:
            await self._update_firewall("blocked", self.policy.proxy)
        except Exception:
            log.exception("Could not close the firewall after Proton denied renewal.")
            if process is not None and process.returncode is None:
                with suppress(ProcessLookupError):
                    process.kill()
        else:
            if self.expiry_timer:
                self.expiry_timer.cancel()
                self.expiry_timer = None
        finally:
            if stopped is not None:
                await stopped

    def _is_policy_blocked(self, policy: Policy) -> bool:
        return policy.mode == "blocked" or (policy.mode == "off" and policy.block_off)

    def schedule_certificate(self, lease: dict[str, Any]) -> None:
        if self.expiry_timer:
            self.expiry_timer.cancel()

        process = self.process
        assert process is not None

        def expire() -> None:
            # An outstanding health check or Proton request must not extend the tunnel lifetime.
            if process.returncode is None:
                process.kill()

        self.expiry_timer = asyncio.get_running_loop().call_later(
            max(0, lease["expires"] - time.time()),
            expire,
        )
        self.refresh_at = lease.get("refresh", 0)
        self.failed_refresh_attempts = 0

    async def refresh_certificate(self) -> None:
        folder = self.active_profile
        process = self.process
        assert folder is not None

        # Only a successful renewal or an SDK-retryable error schedules another attempt.
        self.refresh_at = None

        try:
            current_lease = json.loads((folder / "lease.json").read_text())
            lease = await refresh_profile(self.holder.session, folder, current_lease)
        except (ProtonAPIError, ProtonAPINotAvailable, ProtonAPINotReachable) as error:
            if self.process is not process or self.active_profile != folder:
                return
            if isinstance(error, ProtonAPIError) and error.http_code in (401, 403):
                # Like expiry, explicit denial must take effect even during catalog I/O.
                self.denied_process = process
                self.phase = "blocked"
                try:
                    (ROOT / "verified.json").unlink(missing_ok=True)
                finally:
                    await self._close_denied_route(process)
                raise
            if isinstance(error, ProtonAPIError) and error.http_code != 429:
                raise

            delay = min(
                generate_backoff_value(self.failed_refresh_attempts),
                VPNPubkeyCredentials.get_refresh_interval_in_seconds(),
            )
            self.failed_refresh_attempts += 1
            self.refresh_at = time.time() + delay
            log.warning("Certificate refresh pending: %s", type(error).__name__)
        else:
            if self.process is not process or self.active_profile != folder:
                return
            self.schedule_certificate(lease)

    async def fetch_addresses(self, vpn: bool) -> None:
        families = (4, 6) if vpn else (4,)
        results = await asyncio.gather(
            *(public_address(family) for family in families),
            return_exceptions=True,
        )
        self.ips = [result for result in results if isinstance(result, str)]

    async def stop(self) -> None:
        refresh, self.refresh_task = self.refresh_task, None
        if refresh:
            refresh.cancel()

        try:
            await self._set_route_phase("blocked")
        finally:
            if refresh:
                await asyncio.gather(refresh, return_exceptions=True)

            if self.address_task:
                self.address_task.cancel()
                await asyncio.gather(self.address_task, return_exceptions=True)
                self.address_task = None

            if self.expiry_timer:
                self.expiry_timer.cancel()
                self.expiry_timer = None
            self.refresh_at = None

            if self.process:
                terminate_engine(self.process)
                await wait_for_engine_stop(self.process)

            self.process = None
            self.denied_process = None
            self.active_profile = None
            self.entry_ip = None
            self.phase, self.name, self.ips = "blocked", "", []
            CONFIG.unlink(missing_ok=True)

    async def catalog(self) -> Any:
        session = self.holder.session
        if not session.logged_in or session.needs_twofa:
            raise ValueError("Sign in to Proton first.")

        if not session.vpn_account:
            await session.fetch_session_data()

        catalog = session.server_list
        if catalog is None or catalog.expired:
            catalog = await session.fetch_server_list()
        if catalog.loads_expired:
            catalog = await session.update_server_loads()

        return catalog

    def remember_failure(self, name: str, entry_ip: str | None) -> None:
        self.failed_targets = {target for target in (name, entry_ip) if target}

    def select_server(
        self,
        catalog: Any,
        policy: Policy,
        *,
        overloaded: Any = None,
        excluded: Collection[str] = frozenset(),
    ) -> Any:
        eligible = [
            server
            for server in catalog.get_available_servers(catalog, catalog.user_tier)
            if (not policy.country or server.exit_country == policy.country) and routable(server)
        ]

        if policy.server:
            return next((server for server in eligible if server.name == policy.server), None)

        if overloaded is not None:
            eligible = [
                server
                for server in eligible
                if server.load is not None
                and server.load <= _REBALANCE_MAX_LOAD
                and server.score < overloaded.score
            ]

        return catalog.get_fastest_server(
            server
            for server in eligible
            if server.name not in excluded and (not excluded or available_peers(server, excluded))
        )

    async def choose(
        self,
        policy: Policy,
        *,
        excluded: Collection[str] = frozenset(),
        recovering: bool = False,
    ) -> tuple[Any, str]:
        catalog = await self.catalog()
        self.failed_targets = set()

        if recovering and not policy.server and not excluded:
            for meta in ROOT.glob("cert-*/lease.json"):
                lease = json.loads(meta.read_text())
                if (
                    lease.get("pending") != self.profile_scope(policy)
                    or lease["expires"] <= time.time()
                ):
                    continue
                # A new key can pass IPv6 before its IPv4 path is ready.
                if self.select_server(catalog, replace(policy, server=lease["name"])) is not None:
                    return catalog, lease["name"]

        selected = self.select_server(catalog, policy, excluded=excluded)
        if selected is None:
            raise RuntimeError("No server is currently available for this selection.")

        return catalog, selected.name

    async def validate_selection(self, policy: Policy) -> None:
        if not policy.country:
            return

        catalog = self.holder.session.server_list
        if catalog is None or catalog.expired:
            catalog = await self.catalog()

        # A known offline server is a valid target. A typo must not stop a live route.
        matches = any(
            server.exit_country == policy.country
            and (not policy.server or server.name == policy.server)
            and server.tier <= catalog.user_tier
            and routable(server)
            for server in catalog
        )
        if not matches:
            raise InvalidPolicy("Unknown or unsupported country or server for this account.")

    @staticmethod
    def _lease_ownership(session: Any, lease: dict[str, Any]) -> str:
        """Return 'session', 'account', or 'other' for a persisted lease."""
        lease_session = lease.get("session") or (
            lease["pending"][0]
            if isinstance(lease.get("pending"), list) and lease["pending"]
            else None
        )
        if lease_session == session.UID:
            return "session"

        current_account = session_account(session)
        lease_account = lease.get("account")
        if lease_account and current_account and lease_account == current_account:
            return "account"
        if not lease_session and not lease_account:
            return "session"
        return "other"

    async def retire(self, keep: Path | None = None) -> None:
        if keep is None:
            (ROOT / "verified.json").unlink(missing_ok=True)

        for folder in ROOT.glob("cert-*"):
            if folder == keep:
                continue
            meta = folder / "lease.json"
            owner_file = folder / "owner.json"
            record: dict[str, Any] | None = None
            if meta.exists():
                record = json.loads(meta.read_text())
            elif owner_file.exists():
                record = json.loads(owner_file.read_text())

            ownership = (
                self._lease_ownership(self.holder.session, record)
                if record is not None
                else "session"
            )
            if ownership == "other":
                continue
            if not meta.exists() and not (folder / "revoke.json").exists():
                if ownership == "session":
                    owner_file.unlink(missing_ok=True)
                    if not any(folder.iterdir()):
                        folder.rmdir()
                continue
            if ownership == "account":
                await revoke(self.holder.session, folder, keep_if_missing=True)
                continue
            await revoke(self.holder.session, folder, missing_ok=True)

    def profile_scope(self, policy: Policy) -> list[str]:
        return [self.holder.session.UID, policy.country, policy.server]

    async def discard_pending(self, keep_name: str | None = None) -> None:
        for meta in ROOT.glob("cert-*/lease.json"):
            lease = json.loads(meta.read_text())
            if "pending" not in lease or (
                keep_name == lease["name"] and lease["pending"] == self.profile_scope(self.policy)
            ):
                continue

            ownership = self._lease_ownership(self.holder.session, lease)
            if ownership == "other":
                continue

            if ownership == "session":
                # Remove permission to reuse while preserving ownership metadata for retry.
                lease.pop("pending", None)
                lease["discarded"] = True
                write_json(meta, lease)

            try:
                if ownership == "account":
                    await revoke(self.holder.session, meta.parent, keep_if_missing=True)
                else:
                    await revoke(self.holder.session, meta.parent, missing_ok=True)
            except Exception as error:
                log.warning("Candidate cleanup pending: %s", type(error).__name__)

    async def profile(
        self,
        catalog: Any,
        name: str,
        candidate: Path,
        excluded: Collection[str],
    ) -> Path:
        await self.discard_pending(keep_name=name)

        saved = None
        for directory in ROOT.glob("cert-*"):
            meta = directory / "lease.json"
            if not meta.exists():
                continue

            lease = json.loads(meta.read_text())
            lease_owner = lease.get("session") or (
                lease["pending"][0]
                if isinstance(lease.get("pending"), list) and lease["pending"]
                else None
            )
            if (
                lease.get("discarded")
                or lease_owner != self.holder.session.UID
                or lease["name"] != name
                or lease["expires"] <= time.time()
            ):
                continue

            if excluded:
                config = json.loads((directory / "config.json").read_text())
                if config["endpoints"][0]["peers"][0]["address"] in excluded:
                    continue

            if "pending" in lease:
                return directory
            saved = directory

        if saved:
            return saved

        await issue(
            self.holder.session,
            candidate,
            name,
            catalog,
            scope=self.profile_scope(self.policy),
            excluded=excluded,
        )
        return candidate

    def last_verified_profile(
        self,
        policy: Policy,
        selected: str | None,
        excluded: Collection[str],
    ) -> tuple[str, Path] | None:
        session = self.holder.session
        marker = ROOT / "verified.json"
        if not marker.exists() or not session.logged_in or not session.UID:
            return None

        record = json.loads(marker.read_text())
        if (record["session"], record["country"], record["server"]) != (
            session.UID,
            policy.country,
            policy.server,
        ):
            return None

        folder = ROOT / record["folder"]
        if folder.parent != ROOT or not folder.name.startswith("cert-"):
            return None

        lease = json.loads((folder / "lease.json").read_text())
        name: str = lease["name"]
        if lease.get("discarded") or lease["expires"] <= time.time() or name in excluded:
            return None
        if (selected and name != selected) or (policy.server and name != policy.server):
            return None

        config = json.loads((folder / "config.json").read_text())
        if config["endpoints"][0]["peers"][0]["address"] in excluded:
            return None

        return name, folder

    async def _prepare_policy(self, policy: Policy, *, save: bool) -> bool:
        policy.validate()

        if save:
            self.recovery_delay = 0
            self.policy_changed.set()
            self.failed_targets.clear()

        # Close existing connections before changing or persisting permission to go direct.
        await self.stop()

        if save:
            route_changed = (policy.mode, policy.country, policy.server) != (
                self.policy.mode,
                self.policy.country,
                self.policy.server,
            )
            if route_changed:
                self.reviewed_loads_expiration = None
                (ROOT / "verified.json").unlink(missing_ok=True)
                await self.discard_pending()
            write_json(POLICY, asdict(policy))

        self.policy = policy
        self.message = ""
        return not self._is_policy_blocked(policy)

    async def _resolve_vpn_profile(
        self,
        policy: Policy,
        candidate: Path,
        *,
        selection: tuple[Any, str] | None,
        recovering: bool,
    ) -> tuple[str, Path, dict[str, Any]]:
        selected = ""
        excluded: set[str] = self.failed_targets if recovering and not policy.server else set()

        try:
            catalog, selected = selection or await self.choose(
                policy, excluded=excluded, recovering=recovering
            )
            if not policy.country:
                policy.country = catalog.get_by_name(selected).exit_country
                write_json(POLICY, asdict(policy))
            folder = await self.profile(catalog, selected, candidate, excluded)
        except (ProtonAPINotReachable, ProtonAPIError) as exc:
            if isinstance(exc, ProtonAPIError):
                if exc.http_code in (401, 403):
                    (ROOT / "verified.json").unlink(missing_ok=True)
                if exc.http_code not in (500, 502, 503, 504):
                    raise

            cached = self.last_verified_profile(policy, selected, excluded) if recovering else None
            if not cached:
                raise
            selected, folder = cached

        endpoint: dict[str, Any] = json.loads((folder / "config.json").read_text())["endpoints"][0]
        return selected, folder, endpoint

    async def _start_engine(self, endpoint: dict[str, Any] | None) -> None:
        config = engine_config(endpoint)
        secret = secrets.token_hex(32)
        config["services"] = [
            {
                "type": "api",
                "tag": "readiness",
                "listen": "127.0.0.1",
                "listen_port": _ENGINE_API_PORT,
                "secret": secret,
            }
        ]
        write_json(CONFIG, config)
        await run("sing-box", "check", "-c", str(CONFIG))

        process = await asyncio.create_subprocess_exec("sing-box", "run", "-c", str(CONFIG))
        self.process = process

        # The official API starts after TUN and auto_redirect post-start setup.
        env = {**os.environ, "BOX_API_SECRET": secret}
        try:
            async with asyncio.timeout(_ENGINE_READY_TIMEOUT):
                while process.returncode is None:
                    try:
                        await run(
                            "sing-box",
                            "api",
                            "version",
                            "--url",
                            f"http://127.0.0.1:{_ENGINE_API_PORT}",
                            env=env,
                            log_failure=False,
                        )
                    except RuntimeError:
                        await asyncio.sleep(_ENGINE_READY_INTERVAL)
                    else:
                        if process.returncode is None:
                            return
                raise RuntimeError("sing-box exited during initialization.")
        except TimeoutError as exc:
            raise RuntimeError("sing-box did not finish initialization.") from exc

    def _record_verified_profile(
        self,
        folder: Path,
        policy: Policy,
        lease: dict[str, Any],
    ) -> None:
        write_json(
            ROOT / "verified.json",
            {
                "folder": folder.name,
                "session": self.holder.session.UID,
                "country": policy.country,
                "server": policy.server,
            },
        )

        if "pending" in lease:
            del lease["pending"]
            write_json(folder / "lease.json", lease)

    async def _cleanup_failed_apply(
        self,
        candidate: Path | None,
        selected: str,
        entry_ip: str | None,
        *,
        connectivity_failed: bool,
    ) -> None:
        await self.stop()

        if not connectivity_failed and candidate and (candidate / "revoke.json").exists():
            try:
                await revoke(self.holder.session, candidate, missing_ok=True)
            except Exception as error:
                log.warning("Candidate certificate cleanup pending: %s", type(error).__name__)

        fresh_key_probe_failed = (
            connectivity_failed and candidate and (candidate / "lease.json").is_file()
        )
        if selected and not fresh_key_probe_failed:
            self.remember_failure(selected, entry_ip)

    async def apply(
        self,
        policy: Policy,
        *,
        save: bool = False,
        selection: tuple[Any, str] | None = None,
        recovering: bool = False,
    ) -> None:
        if not await self._prepare_policy(policy, save=save):
            return

        selected = ""
        candidate: Path | None = None
        folder: Path | None = None
        entry_ip: str | None = None
        connectivity_failed = False
        failure_message = "Could not prepare the Proton connection. Client traffic is blocked."

        try:
            endpoint: dict[str, Any] | None = None
            if policy.mode == "vpn":
                candidate = ROOT / ("cert-" + uuid.uuid4().hex)
                selected, folder, endpoint = await self._resolve_vpn_profile(
                    policy,
                    candidate,
                    selection=selection,
                    recovering=recovering,
                )

            failure_message = "Could not start the route. Client traffic is blocked."
            await self._start_engine(endpoint)

            if endpoint:
                entry_ip = endpoint["peers"][0]["address"]

            try:
                if endpoint is None:
                    await verify_ipv4()
                else:
                    await verify_vpn_startup()
            except (RuntimeError, TimeoutError):
                connectivity_failed = True
                failure_message = "Route verification failed. Client traffic is blocked."
                raise

            lease: dict[str, Any] | None = None
            if folder:
                lease = json.loads((folder / "lease.json").read_text())
                if lease["expires"] <= time.time():
                    raise RuntimeError("VPN certificate expired during verification.")
                self.schedule_certificate(lease)

            await self._set_route_phase("vpn" if endpoint else "direct")

            if folder and lease is not None:
                self._record_verified_profile(folder, policy, lease)

            self.next_health = time.monotonic() + HEALTH_INTERVAL
            self.name = selected
            self.active_profile = folder
            self.address_task = asyncio.create_task(self.fetch_addresses(endpoint is not None))
            self.entry_ip = entry_ip
        except Exception as error:
            log.warning(
                "%s (%s, HTTP %s)",
                failure_message,
                type(error).__name__,
                getattr(error, "http_code", None),
            )
            await self._cleanup_failed_apply(
                candidate,
                selected,
                entry_ip,
                connectivity_failed=connectivity_failed,
            )
            self.message = failure_message
            raise

        if folder:
            try:
                await self.retire(keep=folder)
            except Exception as error:
                # Keep the verified route running if Proton cannot process revocation.
                log.warning("Previous certificate cleanup pending: %s", type(error).__name__)

    async def check_health(self) -> bool:
        vpn = self.policy.mode == "vpn"

        try:
            await verify_ipv4()
            return True
        except Exception:
            self.message = "Checking the route again. Client traffic is blocked."

        try:
            await self._set_route_phase("blocked")
            await verify_ipv4()
            await self._set_route_phase("vpn" if vpn else "direct")
        except Exception:
            if self.name:
                self.remember_failure(self.name, self.entry_ip)
            await self.stop()
            self.message = "Health check failed. Client traffic is blocked."
            return False

        self.message = ""
        return True

    def _next_watch_delay(self) -> float:
        if self.refresh_task is not None and self.refresh_task.done():
            return 0

        if not self._is_engine_running():
            return self.recovery_delay or 30

        delay = max(0.0, self.next_health - time.monotonic())
        if self.refresh_task is None and self.refresh_at is not None:
            delay = min(delay, max(0.0, self.refresh_at - time.time()))
        return delay

    async def _maybe_rebalance_overloaded_server(self) -> None:
        if self.policy.mode != "vpn" or self.policy.server:
            return

        catalog = await self.catalog()
        if self.reviewed_loads_expiration == catalog.loads_expiration_time:
            return
        self.reviewed_loads_expiration = catalog.loads_expiration_time

        current = next((server for server in catalog if server.name == self.name), None)
        if not current or current.load is None or current.load < _OVERLOAD_THRESHOLD:
            return

        target = self.select_server(catalog, self.policy, overloaded=current)
        if target:
            await self.apply(self.policy, selection=(catalog, target.name))

    async def _run_watch_cycle(self) -> None:
        if self._is_policy_blocked(self.policy):
            return

        if self.refresh_task is not None and self.refresh_task.done():
            refresh, self.refresh_task = self.refresh_task, None
            try:
                refresh.result()
            except ProtonAPIError as error:
                if error.http_code in (401, 403):
                    await self.stop()
                raise

        if not self._is_engine_running():
            try:
                await self.apply(self.policy, recovering=True)
            except Exception:
                if self.policy.mode == "vpn":
                    self.recovery_delay = min(2 * self.recovery_delay, 600) or 30
                raise
            self.recovery_delay = 0
            return

        if self.active_profile:
            lease = json.loads((self.active_profile / "lease.json").read_text())
            if lease["expires"] <= time.time():
                await self.stop()
                return

        if (
            self.refresh_task is None
            and self.refresh_at is not None
            and time.time() >= self.refresh_at
        ):
            # Provider latency must not delay the next tunnel health check.
            self.refresh_task = asyncio.create_task(self.refresh_certificate())
            self.refresh_task.add_done_callback(lambda _: self.policy_changed.set())

        if time.monotonic() < self.next_health:
            return

        healthy = await self.check_health()
        self.next_health = time.monotonic() + HEALTH_INTERVAL
        if not healthy:
            return

        await self._maybe_rebalance_overloaded_server()

    async def watch(self) -> None:
        while True:
            delay = self._next_watch_delay()
            self.policy_changed.clear()

            try:
                await asyncio.wait_for(self.policy_changed.wait(), delay)
                continue
            except TimeoutError:
                pass

            async with self.lock:
                try:
                    await self._run_watch_cycle()
                except Exception as error:
                    log.warning("Gateway recovery: %s", type(error).__name__)

    async def startup(self) -> None:
        ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)

        try:
            if POLICY.exists():
                await self.apply(Policy(**json.loads(POLICY.read_text())), recovering=True)
        except Exception:
            self.message = "Saved policy could not be applied. Client traffic is blocked."

        self.monitor = asyncio.create_task(self.watch())

    async def shutdown(self) -> None:
        if self.monitor:
            self.monitor.cancel()
            await asyncio.gather(self.monitor, return_exceptions=True)

        await self.stop()

    def status(self) -> dict[str, Any]:
        ready = self._route_ready(self.phase)

        return {
            "policy": asdict(self.policy),
            "configured": POLICY.exists(),
            "phase": self.phase if ready else "blocked",
            "server": self.name if ready else "",
            "addresses": self.ips if ready else [],
            "port": int(os.environ.get("PROXY_PORT", "8888")),
            "message": self.message,
        }

    async def _apply_non_route_change(self, data: Policy) -> dict[str, Any]:
        if self.policy.proxy != data.proxy:
            await self._update_firewall(self.phase, data.proxy)
            try:
                write_json(POLICY, asdict(data))
            except OSError:
                await self._update_firewall(self.phase, self.policy.proxy)
                raise
            self.policy = data
        elif self.policy.block_off != data.block_off or not POLICY.exists():
            write_json(POLICY, asdict(data))
            self.policy = data

        return self.status()

    async def _apply_requested_policy(self, data: Policy) -> dict[str, Any]:
        try:
            data.validate()

            retry_vpn = data.mode == "vpn" and data == self.policy and not self._is_engine_running()
            same_route = replace(self.policy, proxy=data.proxy, block_off=data.block_off) == data
            block_off_safe = data.block_off == self.policy.block_off or data.mode != "off"
            if not retry_vpn and same_route and block_off_safe:
                return await self._apply_non_route_change(data)

            if data.mode == "vpn" and (
                not self.holder.session.logged_in or self.holder.session.needs_twofa
            ):
                raise HTTPException(
                    status_code=401,
                    detail="Sign in to Proton to connect a VPN route.",
                )

            if data.mode == "vpn":
                await self.validate_selection(data)

            await self.apply(data, save=True)
        except HTTPException:
            raise
        except InvalidPolicy as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(
                status_code=503,
                detail=self.message or "Could not apply settings.",
                extra={"source": "gateway-status"} if self.message else None,
            ) from exc

        return self.status()

    def routes(self) -> list[HTTPRouteHandler]:
        @get("/api/gateway")
        async def status() -> dict[str, Any]:
            return self.status()

        @post("/api/gateway", status_code=200)
        async def change(data: JSONBody[Policy]) -> dict[str, Any]:
            async with self.lock:
                return await self._apply_requested_policy(data)

        @patch("/api/gateway", status_code=200)
        async def connect(data: JSONBody[Selection]) -> dict[str, Any]:
            if not data.country or not data.country.isascii():
                raise HTTPException(status_code=400, detail="Enter a two-letter country code.")
            async with self.lock:
                return await self._apply_requested_policy(
                    replace(
                        self.policy, mode="vpn", country=data.country.upper(), server=data.server
                    )
                )

        return [status, change, connect]
