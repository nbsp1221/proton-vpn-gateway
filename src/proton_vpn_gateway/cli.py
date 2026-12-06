"""Operator commands for the console and headless gateway."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys

import httpx

from proton_vpn_gateway.console_auth import TOKEN_PATH
from proton_vpn_gateway.control_client import control_client


async def _request(args: argparse.Namespace) -> int:
    try:
        async with control_client() as client:
            if args.command == "status":
                response = await client.get("/api/gateway")
            else:
                response = await client.patch(
                    "/api/gateway", json={"country": args.country.upper(), "server": args.server}
                )
    except httpx.RequestError:
        print("The VPN gateway is unavailable.", file=sys.stderr)
        return 1

    body = response.json()
    if response.is_error:
        print(body.get("detail", "The VPN gateway could not apply the request."), file=sys.stderr)
        return 1

    print(json.dumps(body, indent=2))
    return int(args.command == "connect" and body["phase"] != "vpn")


def main() -> int:
    parser = argparse.ArgumentParser(prog="gateway")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("access", help="Show the administrator token from the console container.")
    commands.add_parser("status", help="Show the current route from the gateway container.")
    connect = commands.add_parser(
        "connect", help="Select a country or server from the gateway container."
    )
    connect.add_argument("country", help="Two-letter exit country code.")
    connect.add_argument("server", nargs="?", default="", help="Pin a server, such as JP#160.")
    args = parser.parse_args()
    if args.command != "access":
        return asyncio.run(_request(args))

    try:
        token = TOKEN_PATH.read_text().strip()
    except FileNotFoundError:
        print("Run this command in the running console container.", file=sys.stderr)
        return 1
    print(os.environ.get("CONSOLE_URL", "http://127.0.0.1:9180"))
    print(token)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
