"""
Model client for Control Tower version 2 (T33).

One small interface, two implementations:
  LiveClient   - calls the Claude Messages API over HTTPS with urllib (standard
                 library only). The key is read from an environment variable at
                 the moment of each call and only ever placed in a request
                 header. Headers are never stored, logged or traced.
  ReplayClient - returns model responses saved by an earlier live run. It never
                 touches the network and needs no key. It returns a saved
                 response only if the request it is given has the same
                 fingerprint as the recorded one, so drift is detected, not hidden.

Request and response fields were taken from the Claude API documentation read
on 4 December 2026 (links in RUNTIME.md), not from memory. Points that shape
this file:
- API version header 2026-10-21. Under that version temperature, top_p and
  top_k are rejected with a 400 error, so this client never sends them.
- Tool requests arrive as "tool_use" content blocks; several can arrive in one
  answer. Thinking blocks must be passed back complete and unmodified, so the
  runtime keeps the assistant content exactly as received.
- Forced tool choice ("any", "tool") is rejected by the newer large models;
  "auto" and "none" work. The runtime uses "none" on the reserved last step.
- Errors: 429 rate_limit_error (a spend-cap 429 carries no retry-after and does
  not clear by retrying), 500 api_error, 504 timeout_error, 529
  overloaded_error; x-should-retry and retry-after headers are followed.

Standard-library Python only.
"""

import hashlib
import email.utils
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2026-10-21"
KEY_ENV = "ANTHROPIC_API_KEY"

# Pseudonymous staff IDs (data dictionary), also after "_" or an escaped line break
# or tab in JSON text. Not after other letters or digits (AWS2024, random API IDs).
STAFF_ID = re.compile(r"(?:\b|(?<=_)|(?<=\\[nrtbf]))S\d{4}\b")
KEY_SHAPE = re.compile(r"^[A-Za-z0-9_\-]+$")   # checked before use, so a bad value never reaches a header


class ModelError(Exception):
    """A model call that did not produce a usable response.

    error_type  a short class name, recorded in the trace
    stop_pack   True when no further runs should be launched (spend cap)
    """

    def __init__(self, error_type, message, *, stop_pack=False, attempts=1):
        super().__init__(message)
        self.error_type = error_type
        self.stop_pack = stop_pack
        self.attempts = attempts


def canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def fingerprint(obj, length=16):
    text = obj if isinstance(obj, str) else canonical(obj)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def build_request(*, model, system, messages, tools, max_tokens, tool_choice=None):
    """The request body. Only fields the documentation lists are used; no
    sampling settings (rejected under API version 2026-10-21)."""
    body = {"model": model, "max_tokens": max_tokens, "system": system, "messages": messages}
    if tools:
        body["tools"] = tools
        if tool_choice:
            body["tool_choice"] = tool_choice
    return body


def name_pattern(name):
    """How a listed name is searched for. A name of two or more words matches in
    any case and with any spacing, including escaped line breaks in JSON text. A
    single word is matched exactly, so a short name does not block more words."""
    words = name.split()
    if len(words) < 2:
        return re.compile(re.escape(name))
    return re.compile(r"(?:\s|\\+[nrtf])+".join(map(re.escape, words)), re.IGNORECASE)


def outbound_check(body, blocked_names):
    """Refuse to send a request that carries a staff ID or a listed name
    (design spec 4.4). Returns None or raises ModelError."""
    text = canonical(body)
    if STAFF_ID.search(text):
        raise ModelError("outbound_blocked", "Request not sent: it contains a staff ID pattern.")
    for name in blocked_names:
        if name and name_pattern(name).search(text):
            raise ModelError("outbound_blocked",
                             "Request not sent: it contains a name listed in config.json.")


class ModelResponse:
    """What the runtime needs from one model answer."""

    def __init__(self, raw, request_hash, *, replay=False):
        self.raw = raw
        self.request_hash = request_hash
        self.replay = replay
        self.content = raw.get("content") or []
        self.stop_reason = raw.get("stop_reason")
        self.model = raw.get("model", "")
        usage = raw.get("usage") or {}

        def count(key, required=False):
            value = usage.get(key)
            if value is None and not required:      # cache fields may be null
                return 0
            if type(value) is not int or value < 0:
                raise ModelError("bad_response", f"The response has no usable token count ({key}), "
                                                 "so the token limit cannot be applied.")
            return value

        # Token rule (design spec 4.2): every input token (uncached, cache-written
        # and cache-read) plus every output token (which includes thinking).
        self.tokens_in = (count("input_tokens", True) + count("cache_creation_input_tokens")
                          + count("cache_read_input_tokens"))
        self.tokens_out = count("output_tokens", True)

    def tool_requests(self):
        return [b for b in self.content if b.get("type") == "tool_use"]

    def text(self):
        return "\n".join(b.get("text", "") for b in self.content if b.get("type") == "text").strip()


class ModelClient:
    """The interface. send() returns a ModelResponse or raises ModelError."""

    name = "interface"

    def send(self, *, agent, step, body, deadline, on_retry=None):
        raise NotImplementedError


# --------------------------------------------------------------------------- live

def _urllib_opener(url, data, headers, timeout):
    """POST and return (status, headers dict with lower-case names, body bytes).
    HTTP errors are returned, not raised, so the caller can classify them."""
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, {k.lower(): v for k, v in resp.headers.items()}, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in (e.headers or {}).items()}, e.read() or b""


_NO_RETRY = {400: "bad_request", 401: "authentication", 402: "billing", 403: "permission",
             404: "not_found", 413: "request_too_large"}
_BACKOFF = {408: "request_timeout", 409: "conflict", 500: "server_error", 502: "server_error",
            503: "server_error", 504: "server_timeout", 529: "overloaded"}


def _error_detail(body):
    try:
        data = json.loads(body.decode("utf-8", "replace"))
        err = data.get("error") or {}
        code = (err.get("details") or {}).get("error_code")
        return str(err.get("type") or ""), str(err.get("message") or "")[:200], code
    except (ValueError, AttributeError, TypeError):
        return "", "", None


def _retry_after(value):
    """retry-after in seconds, or as an HTTP date; None if absent or unreadable."""
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        pass
    try:
        when = email.utils.parsedate_to_datetime(value)
        return max(0.0, when.timestamp() - time.time())
    except (TypeError, ValueError):
        return None


def classify(status, headers, body):
    """Decide what to do with a non-200 answer.

    Returns (error_type, action, wait) where action is "retry_after",
    "backoff" or "stop". Follows the documented headers where present:
    x-should-retry: false always wins; a spend cap is recognised by its
    documented error_code, enforced_spend_limit_reached, and never retried."""
    should = (headers.get("x-should-retry") or "").strip().lower()
    wait = _retry_after(headers.get("retry-after"))
    _, _, code = _error_detail(body or b"")
    if status == 429 and code == "enforced_spend_limit_reached":
        return "rate_limit_no_wait", "stop", None          # spend cap: does not clear
    if should == "false":
        return _NO_RETRY.get(status) or _BACKOFF.get(status) or f"http_{status}", "stop", None
    if status == 429:
        return "rate_limit", ("retry_after" if wait is not None else "backoff"), wait
    if status in _NO_RETRY and should != "true":
        return _NO_RETRY[status], "stop", None
    if status in _BACKOFF or status >= 500 or should == "true":
        kind = _BACKOFF.get(status) or _NO_RETRY.get(status) or f"http_{status}"
        return kind, ("retry_after" if wait is not None else "backoff"), wait
    return f"http_{status}", "stop", None


class LiveClient(ModelClient):
    """Calls the Messages API. Bounded retries (at most max_retries), by error
    class, within the run's deadline (design spec 4.2)."""

    name = "live"

    def __init__(self, settings, *, blocked_names=(), opener=None, sleep=time.sleep,
                 clock=time.monotonic, env=None):
        self.url = settings.get("api_url", API_URL)
        self.version = settings.get("api_version", API_VERSION)
        self.key_env = settings.get("key_env", KEY_ENV)
        self.http_timeout = float(settings.get("http_timeout_seconds", 120))
        self.max_retries = int(settings.get("max_retries", 3))
        self.backoff = [float(x) for x in settings.get("backoff_seconds", [1, 2, 4])]
        self.blocked_names = list(blocked_names)
        self.opener = opener or _urllib_opener
        self.sleep = sleep
        self.clock = clock
        self.env = os.environ if env is None else env

    def _headers(self):
        key = self.env.get(self.key_env, "").strip()
        if key and not KEY_SHAPE.match(key):
            raise ModelError("bad_key", f"The value of {self.key_env} contains characters a key "
                                        "cannot have (for example a space or a line break). "
                                        "Set it again by pasting only the key.")
        if not key:
            raise ModelError("no_key", f"No API key found. Set the environment variable "
                                       f"{self.key_env} on this computer (see RUNTIME.md). "
                                       "Never put the key in a file or a chat.")
        return {"content-type": "application/json", "anthropic-version": self.version,
                "authorization": "Bearer " + key}

    def send(self, *, agent, step, body, deadline, on_retry=None):
        outbound_check(body, self.blocked_names)
        data = canonical(body).encode("utf-8")
        request_hash = fingerprint(body)
        retries = 0
        timeouts = 0
        while True:
            remaining = deadline - self.clock()
            if remaining <= 0:
                raise ModelError("timed_out", "The run's time limit was reached.",
                                 attempts=retries + 1)
            headers = self._headers()
            try:
                status, resp_headers, payload = self.opener(
                    self.url, data, headers, min(self.http_timeout, remaining))
            except (socket.timeout, TimeoutError) as e:
                status, error_type, action, wait = None, "call_timeout", "timeout", None
            except urllib.error.URLError as e:
                if isinstance(getattr(e, "reason", None), (socket.timeout, TimeoutError)):
                    status, error_type, action, wait = None, "call_timeout", "timeout", None
                else:
                    status, error_type, action, wait = None, "connection", "backoff", None
            except OSError:                             # connection reset or refused
                status, error_type, action, wait = None, "connection", "backoff", None
            except Exception as e:                      # e.g. http.client.IncompleteRead
                # Type name only: an exception's text could contain request data.
                status, error_type, action, wait = None, "connection", "backoff", None
                payload = type(e).__name__.encode()
            finally:
                headers = None                          # drop the key from this frame
            if status == 200:
                try:
                    raw = json.loads(payload.decode("utf-8"))
                except ValueError:
                    raise ModelError("bad_response", "The API returned a response that is not JSON.",
                                     attempts=retries + 1)
                return ModelResponse(raw, request_hash)
            if status is not None:
                error_type, action, wait = classify(status, resp_headers, payload)
            if action == "timeout":
                timeouts += 1
                action = "backoff" if timeouts <= 1 else "stop"     # retry a time-out once
                wait = 0.0
            if action == "stop" or retries >= self.max_retries:
                _, message, code = _error_detail(payload) if status else ("", "", None)
                detail = f" ({code})" if code else ""
                raise ModelError(error_type, f"Model call failed: {error_type}{detail}"
                                             f"{' - ' + message if message else ''}",
                                 stop_pack=(error_type == "rate_limit_no_wait"),
                                 attempts=retries + 1)
            if wait is None:
                wait = self.backoff[min(retries, len(self.backoff) - 1)]
            if self.clock() + wait >= deadline:
                raise ModelError("timed_out", f"Waiting {wait:.0f}s to retry after {error_type} "
                                              "would pass the run's time limit.",
                                 attempts=retries + 1)
            retries += 1
            if on_retry:
                on_retry(attempt=retries, error_type=error_type, wait=wait)
            self.sleep(wait)


# --------------------------------------------------------------------------- replay

class ReplayClient(ModelClient):
    """Returns saved responses, keyed by agent and step, checked by request
    fingerprint. No key, no network."""

    name = "replay"

    def __init__(self, responses_dir):
        self.saved = {}
        for path in sorted(responses_dir.glob("*.json")):
            record = json.loads(path.read_text(encoding="utf-8"))
            self.saved[(record["agent"], int(record["step"]))] = record

    def send(self, *, agent, step, body, deadline, on_retry=None):
        record = self.saved.get((agent, int(step)))
        if record is None:
            raise ModelError("replay_missing", f"No saved response for {agent} step {step}.")
        got = fingerprint(body)
        if got != record["request_hash"]:
            raise ModelError("replay_drift",
                             f"Replay stopped at {agent} step {step}: the request differs from "
                             f"the recorded one (recorded {record['request_hash']}, now {got}). "
                             "The code, instructions, tools or data have changed since the run.")
        return ModelResponse(record["response"], got, replay=True)
