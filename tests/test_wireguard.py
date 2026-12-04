from __future__ import annotations

from types import SimpleNamespace

from proton_vpn_gateway.wireguard import available_peers, endpoint_config, session_account


def test_endpoint_config_ipv4_and_dual_stack() -> None:
    key = SimpleNamespace(wireguard_privatekey="privkey==")
    peer = SimpleNamespace(entry_ip="198.51.100.10", x25519_pk="pubkey==")

    v4_only = endpoint_config(key, peer, ipv6=False)
    assert v4_only["address"] == ["10.2.0.2/32"]
    assert v4_only["peers"][0]["address"] == "198.51.100.10"
    assert v4_only["peers"][0]["port"] == 51820

    dual_stack = endpoint_config(key, peer, ipv6=True)
    assert dual_stack["address"] == ["10.2.0.2/32", "2a07:b944::2:2/128"]


def test_available_peers_filters_disabled_and_excluded() -> None:
    server = SimpleNamespace(
        physical_servers=[
            SimpleNamespace(enabled=True, entry_ip="198.51.100.1"),
            SimpleNamespace(enabled=False, entry_ip="198.51.100.2"),
            SimpleNamespace(enabled=True, entry_ip="198.51.100.3"),
        ]
    )

    peers = available_peers(server, {"198.51.100.1"})
    assert [peer.entry_ip for peer in peers] == ["198.51.100.3"]


def test_session_account_normalizes_account_name() -> None:
    assert session_account(SimpleNamespace(AccountName="  Alice@Proton.me ")) == "alice@proton.me"
    assert session_account(SimpleNamespace(AccountName="   ")) is None
    assert session_account(SimpleNamespace(UID="only-uid")) is None
