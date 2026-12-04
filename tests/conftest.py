"""Provide lightweight Proton SDK stubs when running unit tests off Debian Linux."""

from __future__ import annotations

import enum
import importlib.util
import sys
import types
from unittest.mock import Mock


def _install_proton_stubs() -> None:
    if importlib.util.find_spec("proton") is not None:
        return

    proton = types.ModuleType("proton")
    proton_session = types.ModuleType("proton.session")
    api_errors = types.ModuleType("proton.session.exceptions")
    api_errors.__dict__["ProtonAPINotAvailable"] = type("ProtonAPINotAvailable", (Exception,), {})
    api_errors.__dict__["ProtonAPINotReachable"] = type("ProtonAPINotReachable", (Exception,), {})
    api_errors.__dict__["ProtonAPIError"] = type("ProtonAPIError", (Exception,), {})
    vpn = types.ModuleType("proton.vpn")
    core = types.ModuleType("proton.vpn.core")
    refresher = types.ModuleType("proton.vpn.core.refresher")
    certificate_refresher = types.ModuleType("proton.vpn.core.refresher.certificate_refresher")
    certificate_refresher.__dict__["generate_backoff_value"] = Mock()
    session_holder = types.ModuleType("proton.vpn.core.session_holder")
    session = types.ModuleType("proton.vpn.session")
    certificates = types.ModuleType("proton.vpn.session.certificates")
    credentials = types.ModuleType("proton.vpn.session.credentials")
    servers = types.ModuleType("proton.vpn.session.servers")
    server_types = types.ModuleType("proton.vpn.session.servers.types")

    class ServerFeatureEnum(enum.IntFlag):
        SECURE_CORE = 1
        TOR = 2
        P2P = 4
        STREAMING = 8
        IPV6 = 16

    class ExtName(enum.Enum):
        BOUNCING = "bouncing"

    class Certificate:
        def __init__(self, cert_pem: str) -> None:
            self.cert_pem = cert_pem
            self.proton_extensions: dict[ExtName, object] = {}
            self.has_valid_date = True
            self.proton_fingerprint = ""

    class VPNSecrets:
        ed25519_pk_pem = ""
        wireguard_privatekey = ""
        proton_fingerprint_from_x25519_pk = ""

    class ClientTypeMetadata:
        def __init__(self, type: str) -> None:
            self.type = type

    class SessionHolder:
        def __init__(self, metadata: ClientTypeMetadata) -> None:
            self.metadata = metadata

    server_types.__dict__["ServerFeatureEnum"] = ServerFeatureEnum
    certificates.__dict__["Certificate"] = Certificate
    certificates.__dict__["ExtName"] = ExtName
    credentials.__dict__["VPNSecrets"] = VPNSecrets
    credentials.__dict__["VPNPubkeyCredentials"] = Mock()
    session_holder.__dict__["ClientTypeMetadata"] = ClientTypeMetadata
    session_holder.__dict__["SessionHolder"] = SessionHolder

    for name, module in (
        ("proton", proton),
        ("proton.session", proton_session),
        ("proton.session.exceptions", api_errors),
        ("proton.vpn", vpn),
        ("proton.vpn.core", core),
        ("proton.vpn.core.refresher", refresher),
        ("proton.vpn.core.refresher.certificate_refresher", certificate_refresher),
        ("proton.vpn.core.session_holder", session_holder),
        ("proton.vpn.session", session),
        ("proton.vpn.session.certificates", certificates),
        ("proton.vpn.session.credentials", credentials),
        ("proton.vpn.session.servers", servers),
        ("proton.vpn.session.servers.types", server_types),
    ):
        sys.modules[name] = module


_install_proton_stubs()
