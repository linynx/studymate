
import argparse
import json
import os
import time
import uuid

from datetime import datetime, timezone
from pathlib import Path

import requests


from perception.interface import STATE_PATH_ENV
from src.studymate.agent.perception_expression import ExpressionSelection, select_expression


STATE_PATH = Path(os.environ.get(STATE_PATH_ENV) or Path(__file__).with_name("state.json"))

EXPRESSIONS = (
    "blink",
    "happy",
    "tired",
    "listening",
    "focus",
    "buddy",
    "supportive",
    "surprised",
    "thinking",
    "relaxed",
    "reminder",
    "standby",
)

class OLEDController:

    def __init__(self, url, token):
        self.url = url.rstrip("/")
        self.session = requests.Session()
        self.session.trust_env = False

        self.session.headers.update({
            "X-StudyMate-Token": token,
        })

    def send(self, expression, hold_s=3, priority=False):

        if expression not in EXPRESSIONS:
            raise ValueError("Unsupported expression")

        action_id = uuid.uuid4().hex

        payload = {
            "id": action_id,
            "kind": "display",
            "params": {
                "expression": expression,
                "hold_s": hold_s,
            },
            "expires_ms": 10000,
        }

        if priority:
            payload["params"]["source"] = "perception"

        response = self.session.post(
            self.url + "/action",
            json=payload,
            timeout=5,
        )

        response.raise_for_status()

        result = response.json()

        print("Expression:", expression)
        print("Response:", result)

        return result

    def close(self):
        self.session.close()


def read_expression(selection=None):
    if selection is None:
        selection = ExpressionSelection()
    state = read_online_state()
    expression = select_expression(state, selection) if state is not None else None
    if expression is None:
        selection.reset()
    return expression


def read_online_state():

    try:
        state = json.loads(
            STATE_PATH.read_text(encoding="utf-8")
        )

        timestamp = datetime.fromisoformat(
            state["timestamp"]
        )

        age = (
            datetime.now(timezone.utc) - timestamp
        ).total_seconds()

        if not 0 <= age <= 3:
            return None

        return state

    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
    ):
        return None


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--url",
        required=True,
    )

    args = parser.parse_args()

    token = os.environ.get("STUDYMATE_TOKEN")

    if not token:
        raise RuntimeError(
            "STUDYMATE_TOKEN is not set"
        )

    oled = OLEDController(args.url, token)

    try:

        print("OLED WiFi Bridge started")
        print("Waiting for perception state...")

        last_expression = None
        last_attempted_expression = None
        last_attempt = 0.0
        last_success = 0.0
        refresh_interval = 5.0
        selection = ExpressionSelection()

        while True:

            expression = read_expression(selection)
            now = time.monotonic()

            if expression is None:
                last_expression = None
                last_attempted_expression = None

            elif (
                (
                    expression != last_expression
                    or now - last_success >= refresh_interval
                )
                and now - last_attempt >= (
                    0.15 if expression != last_attempted_expression else 1.0
                )
            ):

                last_attempt = now
                last_attempted_expression = expression

                try:
                    result = oled.send(expression, priority=True)

                    if result.get("result") in (
                        "accepted", "done"
                    ):
                        last_expression = expression
                        last_success = time.monotonic()

                except requests.RequestException as e:
                    if (
                        e.response is not None
                        and e.response.status_code == 401
                    ):
                        print("Invalid action token")
                        return

                    print("OLED connection error:", e)

            time.sleep(0.15)

    except KeyboardInterrupt:
        print("OLED bridge stopped")

    finally:
        oled.close()


if __name__ == "__main__":
    main()
