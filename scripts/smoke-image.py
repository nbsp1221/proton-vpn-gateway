"""Exercise an unconfigured gateway inside its own network namespace."""

import json
import re
import subprocess
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ORIGIN = "http://127.0.0.1:8080"


def request(path, *, body=None, token=None):
    headers = {"Origin": ORIGIN, "X-Gateway-Request": "1"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if body is not None:
        headers["Content-Type"] = "application/json"
    data = json.dumps(body).encode() if body is not None else None
    try:
        with urlopen(Request(ORIGIN + path, data, headers), timeout=10) as response:
            return response.status, response.read()
    except HTTPError as error:
        return error.code, error.read()


def main():
    for _ in range(50):
        try:
            if request("/healthz") == (200, b"OK"):
                break
        except URLError:
            pass
        time.sleep(0.2)
    else:
        raise RuntimeError("Gateway did not become healthy")

    status, html = request("/")
    assert status == 200
    script = re.search(rb'<script[^>]+src="([^"]+)"', html)
    assert script and request(script[1].decode())[0] == 200, "Vite bundle is missing"
    assert request("/api/status")[0] == 401, "Expected a protected API"
    token = subprocess.check_output(["gateway", "admin-token"], text=True).strip()
    assert request("/api/session/login", body={"token": token})[0] == 204
    assert request("/api/status", token=token)[0] == 409, "Expected initial setup"
    status, account = request("/api/proton", token=token)
    assert status == 200 and json.loads(account) == {"account": "", "signed_in": False}
    print("Gateway startup, embedded UI, console authentication and Proton helper passed")


if __name__ == "__main__":
    main()
