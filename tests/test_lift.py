"""Tests der Lift-Endpunkte gegen eine nachgebaute Steuerung (echter HTTP-Server)."""

import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from api.main import app
from api.services import lift_service

client = TestClient(app)

START_BODY = {"volume": 0.2, "ingredients": [{"valve_id": "2", "volume": 0.2}]}
COMMANDS = ["/lift/start", "/lift/up", "/lift/down", "/lift/stop"]


class FakeEsp:
    def __init__(self):
        self.status_code = 200
        self.body = json.dumps({"ok": True, "state": "MOVING_DOWN"})
        self.delay = 0.0
        self.requests = []
        esp = self

        class Handler(BaseHTTPRequestHandler):
            def _answer(self):
                length = int(self.headers.get("Content-Length") or 0)
                esp.requests.append((self.command, self.path, self.rfile.read(length)))
                time.sleep(esp.delay)
                data = esp.body.encode()
                try:
                    self.send_response(esp.status_code)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                except OSError:
                    pass  # Backend hat wegen Zeitüberschreitung aufgelegt

            do_GET = do_POST = _answer

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def esp(monkeypatch):
    fake = FakeEsp()
    monkeypatch.setattr(lift_service, "ESP_BASE_URL", fake.url)
    yield fake
    fake.close()


@pytest.fixture
def no_esp(monkeypatch):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    monkeypatch.setattr(lift_service, "ESP_BASE_URL", f"http://127.0.0.1:{port}")


def post(path):
    return client.post(path, json=START_BODY if path == "/lift/start" else None)


@pytest.mark.parametrize("path", COMMANDS)
def test_command_unreachable_is_503(no_esp, path):
    r = post(path)
    assert r.status_code == 503
    assert r.json()["error"] == "esp_unreachable"


def test_status_unreachable_is_503(no_esp):
    r = client.get("/lift/status")
    assert r.status_code == 503
    assert r.json()["error"] == "esp_unreachable"


@pytest.mark.parametrize("path", COMMANDS)
def test_command_success_is_passed_on(esp, path):
    esp.body = json.dumps({"ok": True, "state": "MOVING_DOWN", "mix_id": 7})
    r = post(path)
    assert r.status_code == 200
    assert r.json() == {"ok": True, "state": "MOVING_DOWN", "mix_id": 7}
    assert esp.requests[0][:2] == ("POST", path)


def test_start_sends_volume_and_ingredients(esp):
    post("/lift/start")
    assert json.loads(esp.requests[0][2]) == START_BODY


def test_no_answer_in_time_is_504(esp, monkeypatch):
    monkeypatch.setattr(lift_service, "START_TIMEOUT", 0.2)
    esp.delay = 0.6
    r = post("/lift/start")
    assert r.status_code == 504
    assert r.json()["error"] == "esp_timeout"
    assert len(esp.requests) == 1  # nie automatisch ein zweites Mal starten


@pytest.mark.parametrize("code,error", [(409, "busy"), (400, "unknown_outlet")])
def test_refusal_is_passed_on(esp, code, error):
    esp.status_code = code
    esp.body = json.dumps({"ok": False, "error": error, "message": "Text"})
    r = post("/lift/start")
    assert r.status_code == code
    assert r.json()["error"] == error
    assert r.json()["message"] == "Text"


@pytest.mark.parametrize("body", ["kaputt", json.dumps({"error": "motor"})])
def test_esp_internal_error_is_502(esp, body):
    esp.status_code = 500
    esp.body = body
    r = post("/lift/start")
    assert r.status_code == 502
    assert r.json()["error"] == ("motor" if "motor" in body else "esp_error")


@pytest.mark.parametrize("body", ["kein json", "[1, 2]"])
def test_invalid_answer_is_502(esp, body):
    esp.body = body
    for r in (post("/lift/start"), client.get("/lift/status")):
        assert r.status_code == 502
        assert r.json()["error"] == "esp_invalid_response"


def test_status_keeps_all_fields(esp):
    status = {
        "state": "IDLE",
        "current_ingredient": 2,
        "ingredient_count": 2,
        "mix_id": 7,
        "last_result": "error",
        "error": "valve_timeout",
    }
    esp.body = json.dumps(status)
    r = client.get("/lift/status")
    assert r.status_code == 200
    assert r.json() == status


def test_status_defaults_for_missing_fields(esp):
    esp.body = "{}"
    assert client.get("/lift/status").json() == {
        "state": "UNKNOWN",
        "current_ingredient": 0,
        "ingredient_count": 0,
    }


def test_status_http_error_is_not_reported_as_state(esp):
    esp.status_code = 500
    r = client.get("/lift/status")
    assert r.status_code == 502
