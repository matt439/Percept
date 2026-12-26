"""Pluggable VLM backend, strict prompt, and JSON action parser for percept.explore."""

from __future__ import annotations

import base64
from email.utils import parsedate_to_datetime
import http.client
import json
import math
import os
from pathlib import Path
import re
import time
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

ALLOWED_ACTIONS = ("click", "double_click", "hover", "type", "key", "scroll", "wait", "stop")

# Strict allowlist of sanitized receipt keys that may be forwarded to the exploring VLM.
ALLOWED_RECEIPT_KEYS = (
    "step",
    "action_applied",
    "screen_changed",
    "change_pct",
    "changed_pixels",
    "focused_input",
    "steps_remaining",
    "done",
)

SYSTEM_PROMPT = """You are a first-time user trying a web app for the very first time.
You see ONLY a screenshot of the app inside a dark coordinate ruler border (x runs 0..width along the top, y runs 0..height along the left; faint yellow lines mark every 100px).

Always report coordinates inside the app viewport (read from the ruler labels, NOT including the ruler border itself).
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
- {"type": "key", "key": "Enter"}                      (supports Enter, Escape, Tab, Shift+Tab, Backspace, Delete, Control+a, ArrowUp, ArrowDown, ArrowLeft, ArrowRight, Home, End, PageUp, PageDown, Space)
- {"type": "scroll", "x": 640, "y": 420, "dy": 400}    (positive dy scrolls down, negative scrolls up)
- {"type": "wait", "ms": 1500}
- {"type": "stop", "status": "complete", "summary": "..."}   (or "status": "stuck" if you cannot complete the goal)
"""

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)
_VERSION_OR_COMPAT_RE = re.compile(r"/(?:v\d+(?:alpha|beta\d*)?|openai(?:/deployments/[^/]+)?)$", re.IGNORECASE)
_SENSITIVE_QUERY_RE = re.compile(r"([?&](?:api_key|key|token|secret|auth)=)[^&\s]*", re.IGNORECASE)
_RETRYABLE_HTTP_CODES = frozenset({429, 502, 503, 504})
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        raise urllib.error.HTTPError(req.full_url, code, f"Refusing redirect to {newurl}", headers, fp)


def _build_vlm_opener(*, bypass_proxy: bool) -> urllib.request.OpenerDirector:
    opener = urllib.request.OpenerDirector()
    if bypass_proxy:
        opener.add_handler(urllib.request.ProxyHandler({}))
    else:
        opener.add_handler(urllib.request.ProxyHandler())
    opener.add_handler(urllib.request.HTTPHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(_NoRedirectHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    return opener


_REMOTE_OPENER = _build_vlm_opener(bypass_proxy=False)
_LOCAL_OPENER = _build_vlm_opener(bypass_proxy=True)


def _is_loopback_url(url: str) -> bool:
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    return host in _LOOPBACK_HOSTS


def _parse_retry_after(header_val: str | None) -> float | None:
    if not header_val:
        return None
    raw = header_val.strip()
    try:
        secs = float(raw)
        if math.isfinite(secs) and secs >= 0:
            return min(30.0, max(0.5, secs))
    except ValueError:
        pass
    try:
        dt = parsedate_to_datetime(raw)
        secs = dt.timestamp() - time.time()
        if math.isfinite(secs) and secs >= 0:
            return min(30.0, max(0.5, secs))
    except (TypeError, ValueError, OverflowError):
        pass
    return None


def _reject_non_finite(token: str) -> Any:
    raise ValueError(f"Non-finite JSON number not allowed: {token}")


_STRICT_DECODER = json.JSONDecoder(parse_constant=_reject_non_finite)


def _is_finite_number(val: Any) -> bool:
    return not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(val)


def _scan_json_objects(text: str) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    idx = 0
    while idx < len(text):
        brace = text.find("{", idx)
        if brace == -1:
            break
        try:
            obj, end = _STRICT_DECODER.raw_decode(text, brace)
        except ValueError as err:
            if "Non-finite JSON number" in str(err):
                raise
            idx = brace + 1
            continue
        if isinstance(obj, dict):
            found.append(obj)
        idx = max(brace + 1, end)
    return found


def _extract_json_object(raw_text: str) -> dict[str, Any]:
    text = raw_text.strip()
    if not text:
        raise ValueError("No JSON object found in agent response")

    # 1. Exact whole-string JSON object
    if text.startswith("{"):
        try:
            obj = json.loads(text, parse_constant=_reject_non_finite)
            if isinstance(obj, dict):
                return obj
        except ValueError as err:
            if "Non-finite JSON number" in str(err):
                raise

    # 2. Aggregate across ALL fenced code blocks before choosing or flagging ambiguity.
    fence_objs: list[dict[str, Any]] = []
    for match in _FENCE_RE.finditer(text):
        fence_objs.extend(_scan_json_objects(match.group(1)))
    if fence_objs:
        action_objs = [o for o in fence_objs if "action" in o]
        if len(action_objs) == 1:
            return action_objs[0]
        if len(action_objs) > 1:
            raise ValueError("Ambiguous response: multiple JSON action objects found")
        if len(fence_objs) == 1:
            return fence_objs[0]

    # 3. Scan free text with raw_decode
    objs = _scan_json_objects(text)
    action_objs = [o for o in objs if "action" in o]
    if len(action_objs) == 1:
        return action_objs[0]
    if len(action_objs) > 1:
        raise ValueError("Ambiguous response: multiple JSON action objects found")
    if len(objs) == 1:
        return objs[0]
    raise ValueError("No JSON object found in agent response")


def sanitize_receipt_for_vlm(receipt: dict[str, Any] | None) -> dict[str, Any] | None:
    """Filter a receipt dict to the strict VLM-safe key allowlist."""
    if receipt is None:
        return None
    return {k: receipt[k] for k in ALLOWED_RECEIPT_KEYS if k in receipt}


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
            if not _is_finite_number(val):
                raise ValueError(f"Action {action_type!r} requires finite numeric {axis!r}")
    elif action_type == "type":
        if not isinstance(action.get("text"), str):
            raise ValueError("Action 'type' requires string 'text'")
        if "clear" in action and not isinstance(action["clear"], bool):
            raise ValueError("Action 'type' field 'clear' must be a boolean")
    elif action_type == "key":
        key_val = action.get("key")
        if not isinstance(key_val, str) or not key_val or (key_val != " " and not key_val.strip()):
            raise ValueError("Action 'key' requires non-empty string 'key'")
    elif action_type == "scroll":
        for field in ("x", "y", "dy"):
            if field in action and not _is_finite_number(action[field]):
                raise ValueError(f"Action 'scroll' requires finite numeric {field!r}")
    elif action_type == "wait":
        if "ms" in action and (not _is_finite_number(action["ms"]) or action["ms"] <= 0):
            raise ValueError("Action 'wait' requires positive finite numeric 'ms'")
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


def normalize_chat_completions_url(endpoint: str) -> str:
    """Normalize an OpenAI-compatible base URL or full URL while preserving query strings."""
    parsed = urllib.parse.urlsplit(endpoint.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"Invalid VLM endpoint URL: {endpoint!r}")
    path = parsed.path.rstrip("/")
    if not path.endswith("/chat/completions"):
        if _VERSION_OR_COMPAT_RE.search(path):
            path = f"{path}/chat/completions"
        else:
            path = f"{path}/v1/chat/completions"
    return urllib.parse.urlunsplit((parsed.scheme, parsed.netloc, path, parsed.query, ""))


def _extract_message_text(message: Any) -> str:
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and item.get("type") == "text" and isinstance(item.get("text"), str):
                parts.append(item["text"])
        if parts:
            return "\n".join(parts)
    raise ValueError(f"VLM response message missing text content: {content!r}")


def _encode_png_data_url(path: str | Path) -> str:
    data = Path(path).read_bytes()
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/png;base64,{b64}"


class OpenAICompatBackend:
    """Zero-dependency client for any OpenAI-compatible chat/completions VLM endpoint."""

    def __init__(
        self,
        endpoint: str,
        model: str,
        *,
        api_key_env: str | None = None,
        temperature: float = 0.2,
        max_tokens: int = 1024,
        timeout_s: float = 90.0,
        keep_images: int = 4,
        max_retries: int = 2,
        allow_insecure_http: bool = False,
    ) -> None:
        self.endpoint = normalize_chat_completions_url(endpoint)
        self.model = model
        if api_key_env is not None:
            if not api_key_env.strip():
                raise ValueError("--api-key-env must be a non-empty environment variable name")
            key = os.environ.get(api_key_env)
            if not key or not key.strip():
                raise ValueError(
                    f"Environment variable {api_key_env!r} specified via --api-key-env is unset or empty"
                )
            self.api_key: str | None = key.strip()
        else:
            self.api_key = None

        parsed_ep = urllib.parse.urlsplit(self.endpoint)
        if self.api_key and parsed_ep.scheme == "http" and not _is_loopback_url(self.endpoint) and not allow_insecure_http:
            raise ValueError(
                f"Refusing to send API key over plaintext http:// to non-loopback endpoint: {self.endpoint!r}"
            )
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("timeout_s must be a positive finite number")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or max_tokens < 1:
            raise ValueError("max_tokens must be an integer >= 1")

        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout_s = timeout_s
        self.keep_images = max(1, keep_images)
        self.max_retries = max(0, max_retries)
        self.history: list[dict[str, Any]] = []

    def _scrub_error(self, text: str) -> str:
        out = _SENSITIVE_QUERY_RE.sub(r"\1<redacted>", str(text))
        if self.api_key:
            out = out.replace(self.api_key, "<redacted>")
        return out

    def _build_messages(
        self,
        goal: str,
        viewport: dict[str, int],
        screenshot_grid: str | Path,
        receipt: dict[str, Any] | None,
    ) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = [{"role": "system", "content": SYSTEM_PROMPT}]
        keep_from = max(0, len(self.history) - (self.keep_images - 1))
        for idx, turn in enumerate(self.history):
            if idx >= keep_from and turn.get("user_with_image") is not None:
                messages.append(turn["user_with_image"])
            else:
                messages.append({"role": "user", "content": turn["user_text_only"]})
            messages.append({"role": "assistant", "content": turn["assistant_text"]})

        vp = viewport if isinstance(viewport, dict) else {}
        vw = vp.get("width", 1280)
        vh = vp.get("height", 852)
        text_parts = [f"Goal: {goal}", f"Viewport: {vw}x{vh} CSS px"]
        safe_receipt = sanitize_receipt_for_vlm(receipt)
        if safe_receipt is not None:
            text_parts.append(f"Previous action receipt: {json.dumps(safe_receipt)}")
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

    def _post_with_retry(self, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
        raw_data = json.dumps(payload).encode("utf-8")
        opener = _LOCAL_OPENER if _is_loopback_url(self.endpoint) else _REMOTE_OPENER
        last_err: Exception | None = None
        for attempt in range(self.max_retries + 1):
            req = urllib.request.Request(self.endpoint, data=raw_data, headers=headers, method="POST")
            retry_wait: float | None = None
            try:
                # Call urllib.request.urlopen directly only when monkeypatched in unit tests;
                # otherwise route through the no-redirect opener (bypassing HTTP_PROXY for loopback).
                if urllib.request.urlopen is not _ORIG_URLOPEN:
                    resp_ctx = urllib.request.urlopen(req, timeout=self.timeout_s)
                else:
                    resp_ctx = opener.open(req, timeout=self.timeout_s)
                with resp_ctx as resp:
                    return json.loads(resp.read().decode("utf-8"))
            except urllib.error.HTTPError as err:
                try:
                    detail = self._scrub_error(err.read().decode("utf-8", errors="replace")[:400])
                finally:
                    retry_after = _parse_retry_after(err.headers.get("Retry-After") if err.headers else None)
                    err.close()
                last_err = RuntimeError(f"VLM endpoint returned HTTP {err.code}: {detail}")
                if err.code not in _RETRYABLE_HTTP_CODES or attempt >= self.max_retries:
                    raise last_err from err
                if err.code in (429, 503) and retry_after is not None:
                    retry_wait = retry_after
            except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException, json.JSONDecodeError) as err:
                last_err = RuntimeError(f"VLM endpoint request failed: {self._scrub_error(str(err))}")
                if attempt >= self.max_retries:
                    raise last_err from err
            time.sleep(retry_wait if retry_wait is not None else min(4.0, 0.5 * (2 ** attempt)))
        raise last_err or RuntimeError("VLM endpoint request failed")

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

        body = self._post_with_retry(payload, headers)
        choices = body.get("choices") if isinstance(body, dict) else None
        if not isinstance(choices, list) or not choices:
            raise RuntimeError(self._scrub_error(f"VLM endpoint returned empty or invalid 'choices': {body!r}"[:400]))
        choice = choices[0]
        if not isinstance(choice, dict):
            raise RuntimeError(self._scrub_error(f"VLM endpoint returned non-object choice: {choice!r}"[:400]))
        if choice.get("finish_reason") == "length":
            raise RuntimeError(
                f"VLM response truncated (finish_reason='length', max_tokens={self.max_tokens}). "
                "Increase max_tokens or shorten reasoning."
            )
        content = _extract_message_text(choice.get("message"))
        parsed = parse_agent_response(content)

        # Save turn in rolling history and evict base64 images from turns older than keep_images - 1.
        last_user = messages[-1]
        text_only = last_user["content"][0]["text"]
        self.history.append({
            "user_with_image": last_user,
            "user_text_only": text_only,
            "assistant_text": json.dumps(parsed),
        })
        evict_before = max(0, len(self.history) - (self.keep_images - 1))
        for idx in range(evict_before):
            self.history[idx]["user_with_image"] = None
        return parsed


_ORIG_URLOPEN = urllib.request.urlopen
