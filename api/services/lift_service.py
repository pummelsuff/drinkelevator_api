from typing import Any, Dict, List, Optional

import requests

from api.config import ESP_BASE_URL

COMMAND_TIMEOUT = 2
START_TIMEOUT = 5

# Ablehnungen der Steuerung (z. B. "busy"), die unverändert an die App gehen.
PASSED_ON_STATUS_CODES = (400, 409)


class EspError(Exception):
    """Die Steuerung hat den Befehl nicht ausgeführt oder nicht bestätigt."""

    def __init__(
        self,
        status_code: int,
        error: str,
        details: str = "",
        message: Optional[str] = None,
    ):
        super().__init__(error)
        self.status_code = status_code
        self.content = {"error": error, "details": details}
        if message:
            self.content["message"] = message


class LiftService:
    @staticmethod
    def _request(
        method: str,
        path: str,
        json_body: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> Dict[str, Any]:
        try:
            r = requests.request(
                method,
                f"{ESP_BASE_URL}{path}",
                json=json_body,
                timeout=timeout or COMMAND_TIMEOUT,
            )
        except requests.exceptions.ReadTimeout as e:
            # Verbunden, aber keine Antwort: Der Befehl kann trotzdem laufen.
            raise EspError(504, "esp_timeout", str(e)) from e
        except requests.exceptions.RequestException as e:
            raise EspError(503, "esp_unreachable", str(e)) from e

        try:
            data = r.json()
        except ValueError:
            data = None

        if r.status_code != 200:
            info = data if isinstance(data, dict) else {}
            raise EspError(
                r.status_code if r.status_code in PASSED_ON_STATUS_CODES else 502,
                str(info.get("error") or "esp_error"),
                f"HTTP {r.status_code}: {r.text}",
                info.get("message"),
            )

        if not isinstance(data, dict):
            raise EspError(502, "esp_invalid_response", r.text)
        return data

    @staticmethod
    def start(volume: float, ingredients: Optional[List[Dict[str, Any]]] = None):
        payload: Dict[str, Any] = {"volume": volume}
        if ingredients:
            payload["ingredients"] = ingredients
        return LiftService._request(
            "POST", "/lift/start", json_body=payload, timeout=START_TIMEOUT
        )

    @staticmethod
    def up():
        return LiftService._request("POST", "/lift/up")

    @staticmethod
    def down():
        return LiftService._request("POST", "/lift/down")

    @staticmethod
    def stop():
        return LiftService._request("POST", "/lift/stop")

    @staticmethod
    def status():
        # Alle Felder durchreichen: Die App erkennt das Ende eines Mixes an
        # mix_id und last_result, auch wenn sie den Zustand DONE verpasst.
        return {
            "state": "UNKNOWN",
            "current_ingredient": 0,
            "ingredient_count": 0,
            **LiftService._request("GET", "/lift/status"),
        }
