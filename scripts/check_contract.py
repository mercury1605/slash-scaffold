#!/usr/bin/env python3
"""Check that an API serves the `/tasks` contract the React app's HttpTaskStore relies on.

    python3 scripts/check_contract.py http://localhost:8000 [-- <command that starts the API> ...]

With a command, the API is started, waited for, checked and stopped. Standard library only.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

ORIGIN = "http://localhost:5173"


def call(method: str, url: str, body: dict | None = None, headers: dict | None = None) -> tuple:
    data = None if body is None else json.dumps(body).encode()
    request = urllib.request.Request(url, data=data, method=method,
                                     headers={"Content-Type": "application/json", "Origin": ORIGIN, **(headers or {})})
    with urllib.request.urlopen(request, timeout=10) as response:  # noqa: S310 (local test server)
        raw = response.read()
        is_json = "json" in response.headers.get("Content-Type", "")
        return response.status, response.headers, json.loads(raw) if raw and is_json else None


def check(base: str) -> None:
    tasks = f"{base.rstrip('/')}/api/tasks"
    _, headers, listed = call("GET", tasks)
    assert headers.get("Access-Control-Allow-Origin") == ORIGIN, f"CORS: {ORIGIN} is not allowed"
    assert isinstance(listed, list), f"GET returned {listed!r}, not a list"
    _, headers, _ = call("OPTIONS", f"{tasks}/1", headers={"Access-Control-Request-Method": "PATCH",
                                                          "Access-Control-Request-Headers": "content-type"})
    assert headers.get("Access-Control-Allow-Origin") == ORIGIN, "CORS: the PATCH preflight is refused"
    _, _, task = call("POST", tasks, {"title": "contract check"})
    assert set(task) >= {"id", "title", "done"} and task["title"] == "contract check" and task["done"] is False, \
        f"POST returned {task!r}"
    _, _, updated = call("PATCH", f"{tasks}/{task['id']}", {"done": True})
    assert updated["done"] is True, f"PATCH returned {updated!r}"
    status, _, _ = call("DELETE", f"{tasks}/{task['id']}")
    # HttpTaskStore reads a JSON body from every response but 204.
    assert status == 204, f"DELETE answered {status}, not 204"
    _, _, listed = call("GET", tasks)
    assert task["id"] not in [t["id"] for t in listed], "the deleted task is still listed"


def stop(process: subprocess.Popen) -> None:
    """Stop the server and its children (npm and uv start the real server as a child)."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True, check=False)
    elif process.poll() is None:
        os.killpg(process.pid, signal.SIGTERM)


def answers(base: str) -> bool:
    try:
        call("GET", f"{base.rstrip('/')}/api/health")
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, ConnectionError, TimeoutError):
        return False
    return True


def main(argv: list[str]) -> int:
    base, command = argv[0], argv[2:] if argv[1:2] == ["--"] else []
    server = None
    if command:
        # Otherwise a leftover server would be checked in place of the one we start.
        assert not answers(base), f"something already answers at {base}; stop it first"
        # npm is a .cmd file on Windows: resolve it rather than going through a shell.
        server = subprocess.Popen([shutil.which(command[0]) or command[0], *command[1:]], start_new_session=True)
    try:
        for _ in range(60):
            if answers(base):
                break
            assert not server or server.poll() is None, f"the server exited with code {server.returncode}"
            time.sleep(1)
        check(base)
    finally:
        if server:
            stop(server)
    print("contract ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
