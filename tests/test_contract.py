"""Offline tests for scripts/check_contract.py against a tiny in-process API. Standard library only."""

import importlib.util
import json
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("check_contract", ROOT / "scripts/check_contract.py")
check_contract = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_contract)


def serve(cors: bool = True) -> ThreadingHTTPServer:
    tasks: dict = {}

    class Api(BaseHTTPRequestHandler):
        def reply(self, status: int, body: object = None) -> None:
            self.send_response(status)
            if cors and self.headers.get("Origin"):
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            if body is not None:
                self.send_header("Content-Type", "application/json")
            self.end_headers()
            if body is not None:
                self.wfile.write(json.dumps(body).encode())

        def payload(self) -> dict:
            return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

        def do_OPTIONS(self) -> None:  # Starlette answers a preflight with the plain text "OK"
            self.send_response(200)
            if cors:
                self.send_header("Access-Control-Allow-Origin", self.headers["Origin"])
            self.end_headers()
            self.wfile.write(b"OK")

        def do_GET(self) -> None:
            self.reply(200, list(tasks.values()))

        def do_POST(self) -> None:
            task = {"id": len(tasks) + 1, "title": self.payload()["title"], "done": False}
            tasks[task["id"]] = task
            self.reply(201, task)

        def do_PATCH(self) -> None:
            task = tasks[int(self.path.rsplit("/", 1)[1])]
            task.update(self.payload())
            self.reply(200, task)

        def do_DELETE(self) -> None:
            del tasks[int(self.path.rsplit("/", 1)[1])]
            self.reply(204)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


class ContractTests(unittest.TestCase):
    def check(self, **kwargs) -> None:
        server = serve(**kwargs)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        check_contract.check(f"http://127.0.0.1:{server.server_port}")

    def test_a_matching_api_passes(self) -> None:
        self.check()

    def test_an_api_without_cors_fails(self) -> None:
        with self.assertRaisesRegex(AssertionError, "CORS"):
            self.check(cors=False)

    def test_a_server_already_on_the_port_is_not_mistaken_for_ours(self) -> None:
        server = serve()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_port}"
        with self.assertRaisesRegex(AssertionError, "already"):
            check_contract.main([base, "--", sys.executable, "-c", "pass"])

    def test_a_server_that_exits_is_reported_at_once(self) -> None:
        server = serve()
        port = server.server_port
        server.shutdown()
        server.server_close()  # nothing listens there now
        with self.assertRaisesRegex(AssertionError, "exited"):
            check_contract.main([f"http://127.0.0.1:{port}", "--", sys.executable, "-c", "pass"])


if __name__ == "__main__":
    unittest.main()
