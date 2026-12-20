"""Pluggable VLM backend, strict prompt, and JSON action parser for percept.explore."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
import re
from typing import Any
import urllib.error
import urllib.request

ALLOWED_ACTIONS = ("click", "double_click", "hover", "type", "key", "scroll", "wait", "stop")

SYSTEM_PROMPT = """You are a first-time user trying a web app for the very first time.
You see ONLY a screenshot of the app inside a 28px coordinate ruler border (x runs 0..width along the top, y runs 0..height along the left; faint yellow lines mark every 100px).

Always report coordinates inside the app viewport (read from the ruler labels, NOT including the 28px border itself).
Be completely honest about friction: if a label is unclear, an action seems hidden, you're unsure where something lives, or a click didn't do what you expected, explain that in "confusion".

Reply with EXACTLY one JSON object (no prose before or after):
{
  "observation": "Brief description of what is visible on screen right now.",
  "confusion": "Any confusion, unclear label, hidden control, or unexpected result (empty string if none).",
  "thought": "Your reasoning for the next action.",
  "action": { ... }
}

Supported actions:
- {"type": "click", "x": 100, "y": 200}
- {"type": "double_click", "x": 100, "y": 200}
- {"type": "hover", "x": 100, "y": 200}
- {"type": "type", "text": "hello", "clear": false}   (set "clear": true to replace existing text in the focused field)
- {"type": "key", "key": "Enter"}                      (supports Enter, Escape, Tab, Shift+Tab, Backspace, Delete, Control+a, Arrow keys, Space)
- {"type": "scroll", "x": 640, "y": 420, "dy": 400}    (positive dy scrolls down, negative scrolls up)
- {"type": "wait", "ms": 1500}
- {"type": "stop", "status": "complete", "summary": "..."}   (or "status": "stuck" if you cannot complete the goal)
"""

_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if text.startswith("{"):
        return json.loads(text)
    match = _FENCE_RE.search(text)
    if match:
        return json.loads(match.group(1))
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return json.loads(text[start : end + 1])
    raise ValueError("No JSON object found in agent response")


def parse_agent_response(raw_text: str) -> dict[str, Any]:
    """Parse and validate a VLM response into {observation, confusion, thought, action}."""
    obj = _extract_json_object(raw_text)
    if not isinstance(obj, dict):
        raise ValueError("Agent response must be a JSON object")
    action = obj.get("action")
    if not isinstance(action, dict):
        raise ValueError("Agent response must include an 'action' object")
    action_type = action.get("type")
    if action_type not in ALLOWED_ACTIONS:
        raise ValueError(f"Unsupported action type: {action_type!r}. Allowed: {', '.join(ALLOWED_ACTIONS)}")

    if action_type in ("click", "double_click", "hover"):
        for axis in ("x", "y"):
            val = action.get(axis)
            if isinstance(val, bool) or not isinstance(val, (int, float)):
                raise ValueError(f"Action {action_type!r} requires numeric {axis!r}")
    elif action_type == "type":
        if not isinstance(action.get("text"), str):
            raise ValueError("Action 'type' requires string 'text'")
    elif action_type == "key":
        if not isinstance(action.get("key"), str) or not action["key"].strip():
            raise ValueError("Action 'key' requires non-empty string 'key'")
    elif action_type == "scroll":
        if "dy" in action and (isinstance(action["dy"], bool) or not isinstance(action["dy"], (int, float))):
            raise ValueError("Action 'scroll' requires numeric 'dy'")
    elif action_type == "stop":
        status = action.get("status", "stuck")
        if status not in ("complete", "stuck"):
            raise ValueError("Action 'stop' status must be 'complete' or 'stuck'")
        action = {**action, "status": status}

    return {
        "observation": str(obj.get("observation") or ""),
        "confusion": str(obj.get("confusion") or ""),
        "thought": str(obj.get("thought") or ""),
        "action": action,
    }


def _encode_png_data_url(path: str | Path) -> str:
    data = Path(path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/png;base64,{b64}"


class OpenAICompatBackend:
    """Zero-dependency client for any OpenAI-compatible /v1/chat/completions VLM endpoint."""

    def __init__(
        self,
        endpoint: str,
        model: str,
        *,
        api_key_env: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 512,
        timeout_s: float = 90.0,
        keep_images: int = 4,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        if not self.endpoint.endswith("/v1/chat/completions"):
            if self.endpoint.endswith("/v1"):
                self.endpoint += "/chat/completions"
            else:
                self.endpoint += "/v1/chat/completions"
        self.model = model
        self.api_key = os.environ.get(api_key_env) if api_key_env else None
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.keep_images = max(1, keep_images)
        self.history: list[dict[str, Any]] = []

    def _build_messages(self, goal: str, viewport: dict[str, int], screenshot_grid: str | Path, receipt: dict[str, Any] | None) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        keep_from = max(0, len(self.history) - (self.keep_images - 1))
        for idx, turn in enumerate(self.history):
            if idx >= keep_from:
                messages.append(turn["user_with_image"])
            else:
                messages.append({"role": "user", "content": turn["user_text_only"]})
            messages.append({"role": "assistant", "content": turn["assistant_text"]})

        text_parts = [f"Goal: {goal}", f"Viewport: {viewport['width']}x{viewport['height']} CSS px"]
        if receipt is not None:
            text_parts.append(f"Previous action receipt: {json.dumps(receipt)}")
        text_parts.append("Look at the screenshot and reply with the single JSON object for your next action.")
        text = "\n".join(text_parts)

        user_with_image = {
            "role": "user",
            "content": [
                {"type": "text", "text": text},
                {"type": "image_url", "image_url": {"url": _encode_png_data_url(screenshot_grid)}},
            ],
        }
        messages.append(user_with_image)
        return messages

    def next_action(
        self,
        *,
        goal: str,
        viewport: dict[str, int],
        screenshot_grid: str | Path,
        receipt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        messages = self._build_messages(goal, viewport, screenshot_grid, receipt)
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"

        req = urllib.request.Request(
            self.endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                body = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as err:
            detail = err.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"VLM endpoint returned HTTP {err.code}: {detail}") from err

        content = body["choices"][0]["message"]["content"]
        parsed = parse_agent_response(content)

        # Save turn in rolling history (last turn was appended as user_with_image)
        last_user = messages[-1]
        text_only = last_user["content"][0]["text"]
        self.history.append({
            "user_with_image": last_user,
            "user_text_only": text_only,
            "assistant_text": json.dumps(parsed),
        })
        return parsed
