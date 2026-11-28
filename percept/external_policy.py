"""Trusted subprocess transport for an observation-only policy."""
from collections import deque
import json
import os
from queue import Empty, Queue
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread

from .core import ROOT, validator
from .llm_policy import DEFAULT_MAX_OUTPUT_TOKENS, DEFAULT_TEMPERATURE, DEFAULT_TIMEOUT, validate_endpoint


RECENT_LIMIT = 3
MAX_REPLY = 24_000
WORKER = ROOT / "percept" / "llm_policy.py"
ERRORS = {"provider_unavailable", "provider_timeout", "provider_authentication", "provider_rejected",
          "invalid_model_response", "invalid_turn"}


def add_llm_arguments(parser):
    parser.add_argument("--policy-engine", choices=("deterministic", "llm"), default="deterministic")
    parser.add_argument("--model", help="model alias served by local llama-server")
    parser.add_argument("--endpoint", help="local llama-server origin, for example http://127.0.0.1:8080")
    parser.add_argument("--temperature", type=float, default=DEFAULT_TEMPERATURE)
    parser.add_argument("--timeout", type=int, default=DEFAULT_TIMEOUT, help="per model turn in seconds")
    parser.add_argument("--max-output-tokens", type=int, default=DEFAULT_MAX_OUTPUT_TOKENS)


def llm_settings(parser, args):
    if args.policy_engine != "llm":
        if args.model or args.endpoint:
            parser.error("--model and --endpoint require --policy-engine llm")
        return None
    if not args.model or len(args.model) > 160 or not args.model.isprintable():
        parser.error("Provide a valid --model alias for the LLM policy")
    try:
        endpoint = validate_endpoint(args.endpoint or "")
    except ValueError:
        parser.error("Provide --endpoint as http://127.0.0.1:PORT")
    if not (0 <= args.temperature <= 2 and 1 <= args.timeout <= 60 and 64 <= args.max_output_tokens <= 2048):
        parser.error("Model settings require temperature 0–2, timeout 1–60 and output token limit 64–2048")
    return dict(provider="llama-cpp", endpoint=endpoint, model=args.model,
                temperature=args.temperature, timeout=args.timeout, max_output_tokens=args.max_output_tokens)


class ExternalPolicy:
    """Send a fresh bounded turn without browser capabilities or private trace access."""

    def __init__(self, task, settings):
        self.task = task
        self.settings = settings
        self.recent = deque(maxlen=RECENT_LIMIT)
        self.to_keep = []
        self.failure = None
        self.reported_model = None
        self.receipt = None
        self.inbox = Queue()
        self.process = None

    def __enter__(self):
        self.workdir = TemporaryDirectory(prefix="percept-model-")
        # The subprocess can contact the configured loopback model and does not inherit
        # the browser worker's configuration, API locations, credentials or working directory.
        env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR", "PERCEPT_LLM_API_KEY") if key in os.environ}
        args = [sys.executable, "-I", "-X", "utf8", "-u", str(WORKER)]
        for key in ("provider", "endpoint", "model", "temperature", "timeout", "max_output_tokens"):
            args += ["--" + key.replace("_", "-"), str(self.settings[key])]
        try:
            self.process = subprocess.Popen(args, cwd=self.workdir.name, env=env, text=True, encoding="utf-8",
                                            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except OSError:
            self.failure = "policy_worker_unavailable"
        if self.process:
            self.reader = Thread(target=self._read_responses, daemon=True)
            self.reader.start()
        return self

    def _read_responses(self):
        try:
            while line := self.process.stdout.readline(MAX_REPLY + 1):
                if len(line) > MAX_REPLY or not line.endswith("\n"):
                    break
                self.inbox.put(line)
        except (OSError, UnicodeError):
            pass
        self.inbox.put(None)

    def __exit__(self, *exc):
        if self.process:
            self.process.stdin.close()
            try:
                self.process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
            self.reader.join()
            self.process.stdout.close()
        self.workdir.cleanup()

    def next_with_context(self, view, observations):
        if self.failure:
            return None
        turn = dict(task=self.task, view=view, receipt=self.receipt,
                    context=dict(observations=observations, recent=list(self.recent)))
        self.to_keep = []
        try:
            self.process.stdin.write(json.dumps(turn) + "\n")
            self.process.stdin.flush()
            response = self.inbox.get(timeout=self.settings["timeout"] + 3)
            if response is None:
                self.failure = "policy_worker_closed"
                return None
            result = json.loads(response)
        except Empty:
            self.failure = "policy_worker_timeout"
            return None
        except (OSError, ValueError):
            self.failure = "policy_worker_protocol"
            return None
        if not isinstance(result, dict):
            self.failure = "policy_worker_protocol"
            return None
        if set(result) == {"error"}:
            error = result["error"]
            self.failure = error if isinstance(error, str) and error in ERRORS else "policy_worker_error"
            return None
        if set(result) != {"action", "remember", "model"} or not isinstance(result["action"], dict):
            self.failure = "policy_worker_protocol"
            return None
        model = result["model"]
        if not isinstance(model, str) or not 1 <= len(model) <= 160 or not model.isprintable():
            self.failure = "policy_model_missing"
            return None
        if self.reported_model not in (None, model):
            self.failure = "policy_model_changed"
            return None
        self.reported_model = model
        # Accept a retention request only for readable refs from this projected view.
        observed = {r["ref"] for r in view["observed_regions"] if r["observed_text_chunks"]}
        if isinstance(result["remember"], list):
            for evidence in result["remember"][:view["budgets"]["memory_items_remaining"]]:
                if (isinstance(evidence, dict) and evidence.get("view_id") == view["view_id"]
                        and isinstance(evidence.get("ref"), str) and evidence["ref"] in observed):
                    self.to_keep.append(dict(view_id=view["view_id"], ref=evidence["ref"]))
        return result["action"]

    def remember(self):
        return self.to_keep

    def accept(self, action, receipt):
        self.receipt = receipt
        public_action = action if validator("action").is_valid(action) else None
        self.recent.append(dict(action=public_action, receipt=receipt))

    def report(self, initial_view, seed):
        protocol = {key: initial_view[key] for key in ("schema_version", "viewport_css_px", "fixation_css_px", "budgets")}
        protocol.update(task=self.task, recent_turns=RECENT_LIMIT, seed=seed)
        return dict(engine="llm", settings=self.settings, protocol=protocol, failure=self.failure,
                    reported_model=self.reported_model)
