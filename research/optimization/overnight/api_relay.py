#!/usr/bin/env python3
"""Local Anthropic API relay for the agent processes of one run (QUESTIONS.md Q76a; DECISIONS.md "Done 2026-11-28
(night)"). Python standard library only.

Why: agent-written code runs inside the agent process, so whatever that process holds, the code can reach. Before the
relay, every agent process had the real API key in its environment and its OS sandbox had to allow HTTPS to any host.
Now the key stays in the kit (bench_wrappers.py, which reads it from stdin), and the agent processes get only:
  - ANTHROPIC_BASE_URL = this relay (http://127.0.0.1:<port>, an OS-chosen free port), and
  - ANTHROPIC_API_KEY = a per-agent token, random per run, that this relay maps to the agent's name. The token is
    worth nothing anywhere else: the API does not know it, and the relay dies with the run.
Their sandbox then allows no outbound connection but the run's loopback ports (Paper, MindServer, relay).

What it forwards (everything else is refused with an error of type relay_refused and logged):
  - POST /v1/messages only (Mindcraft's claude.js never calls count_tokens or any other path), no query string;
  - with a known token (x-api-key; 401 otherwise);
  - JSON body with model == the run's model (claude-haiku-5-5), an integer max_tokens <= max_tokens_cap (16000, what
    claude.js sends), no stream (claude.js does not stream), only the top-level keys claude.js sends (no tools, no MCP
    servers, no container, no service tier: nothing that makes the API reach anything else), and message / system
    content made only of text blocks and base64 image blocks (no URL or file sources the API would fetch).
The forwarded request gets the real x-api-key; the client's x-api-key / authorization are dropped. anthropic-* (version,
beta) and x-stainless-* (SDK retry count, timeout) headers pass through unchanged; x-bench-* headers (the purpose
claude.js sends behind the relay) are read and dropped. The upstream's status, body and headers (retry-after,
anthropic-ratelimit-*, request-id, x-should-retry) come back unchanged; a failed connection to the upstream is a 502
api_error the SDK retries.

Log (relay.jsonl in the run folder, one line per request, appended and flushed): t_wall, agent, purpose (null when the
request did not come from claude.js), method, path, status, latency_s, model, max_tokens, forwarded, refused (the
reason, or null), usage (input_tokens, cache_read_input_tokens, cache_creation_input_tokens, output_tokens,
thinking_tokens), stop_reason, request_id, error_type (of an upstream error), retry_count (x-stainless-retry-count),
client_gone (the agent had stopped waiting: a timeout or an abort; the upstream call still ran and is billed). Never
the key, the tokens or any request or response body. A relay_start record (port, upstream kind, model, cap, agents)
comes first and a relay_stop record (counts) last. api_kit.read_relay_calls / relay_usd price these usage counts for
the kit's spend tracking.
"""
from __future__ import annotations

import http.client
import http.server
import json
import os
import secrets
import socket
import ssl
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_UPSTREAM = "https://api.anthropic.com"
ALLOWED_PATHS = ("/v1/messages",)
MAX_TOKENS_CAP = 16000
MAX_BODY_BYTES = 32 << 20
UPSTREAM_TIMEOUT_S = 600.0
CLIENT_IDLE_TIMEOUT_S = 900.0
# top-level keys of claude.js's request body (buildRequest: the model, its params, system, messages, the automatic
# cache breakpoint); anything else (tools, tool_choice, mcp_servers, container, service_tier, ...) is refused
ALLOWED_BODY_KEYS = frozenset({"model", "max_tokens", "messages", "system", "thinking", "output_config", "cache_control",
                               "metadata", "stop_sequences", "temperature", "top_p", "top_k"})
TEXT_BLOCK_KEYS = frozenset({"type", "text", "cache_control"})
IMAGE_BLOCK_KEYS = frozenset({"type", "source", "cache_control"})
FORWARD_HEADERS = frozenset({"content-type", "accept", "user-agent"})
FORWARD_PREFIXES = ("anthropic-", "x-stainless-")
HOP_BY_HOP = frozenset({"connection", "keep-alive", "transfer-encoding", "content-length", "content-encoding",
                        "proxy-connection", "te", "trailer", "upgrade"})
REFUSED_TYPE = "relay_refused"


class Refusal(Exception):
    def __init__(self, status: int, reason: str):
        super().__init__(reason)
        self.status = status
        self.reason = reason


def new_token() -> str:
    """A per-agent relay token: random per run; shaped like an Anthropic key so log redaction hides it too."""
    return "sk-ant-relay-" + secrets.token_hex(20)


def _blocks_ok(content, where: str) -> None:
    if isinstance(content, str):
        return
    if not isinstance(content, list):
        raise Refusal(403, f"{where}: content must be a string or a list of blocks")
    for i, b in enumerate(content):
        if not isinstance(b, dict):
            raise Refusal(403, f"{where}.{i}: not a block")
        t = b.get("type")
        if t == "text":
            if set(b) - TEXT_BLOCK_KEYS or not isinstance(b.get("text"), str):
                raise Refusal(403, f"{where}.{i}: text block with other keys")
        elif t == "image":
            src = b.get("source")
            if set(b) - IMAGE_BLOCK_KEYS or not isinstance(src, dict) or src.get("type") != "base64" \
                    or set(src) - {"type", "media_type", "data"}:
                raise Refusal(403, f"{where}.{i}: only base64 image blocks are allowed (no url or file sources)")
        else:
            raise Refusal(403, f"{where}.{i}: block type {str(t)[:40]!r} is not allowed")


def check_body(body, model: str, max_tokens_cap: int) -> None:
    """Raises Refusal unless the request body is one claude.js would send for this run."""
    if not isinstance(body, dict):
        raise Refusal(400, "the body is not a JSON object")
    extra = sorted(set(body) - ALLOWED_BODY_KEYS)
    if extra:
        raise Refusal(403, f"body keys not allowed: {', '.join(k[:40] for k in extra[:8])}")
    if body.get("model") != model:
        raise Refusal(403, f"model {str(body.get('model'))[:80]!r} is not this run's model")
    mt = body.get("max_tokens")
    if not isinstance(mt, int) or isinstance(mt, bool) or mt < 1 or mt > max_tokens_cap:
        raise Refusal(403, f"max_tokens must be an integer from 1 to {max_tokens_cap}")
    if body.get("stream"):
        raise Refusal(403, "streaming is not allowed")
    msgs = body.get("messages")
    if not isinstance(msgs, list) or not msgs:
        raise Refusal(400, "messages must be a non-empty list")
    for i, m in enumerate(msgs):
        if not isinstance(m, dict) or set(m) - {"role", "content"} or m.get("role") not in ("user", "assistant", "system"):
            raise Refusal(403, f"messages.{i}: only role and content are allowed")
        _blocks_ok(m.get("content"), f"messages.{i}.content")
    if "system" in body:
        _blocks_ok(body["system"], "system")


def ssl_context() -> ssl.SSLContext:
    """A verifying TLS context with a CA store: Python's default, else certifi, else macOS's /etc/ssl/cert.pem."""
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca", 0) > 0:
        return ctx
    try:
        import certifi  # noqa: PLC0415
        ctx = ssl.create_default_context(cafile=certifi.where())
    except Exception:  # noqa: BLE001
        if Path("/etc/ssl/cert.pem").is_file():
            ctx = ssl.create_default_context(cafile="/etc/ssl/cert.pem")
    if ctx.cert_store_stats().get("x509_ca", 0) == 0:
        raise RuntimeError("api_relay: no CA certificates for TLS to the API (Python's store, certifi and "
                           "/etc/ssl/cert.pem are all empty or missing)")
    return ctx


class Relay:
    """One relay: start() binds 127.0.0.1:<free port> and serves in daemon threads until stop()."""

    def __init__(self, key: str, model: str, agents: list[str], log_path: Path, upstream: str = DEFAULT_UPSTREAM,
                 max_tokens_cap: int = MAX_TOKENS_CAP, upstream_timeout_s: float = UPSTREAM_TIMEOUT_S):
        if not key:
            raise ValueError("api_relay: no API key")
        u = urlsplit(upstream)
        if u.scheme not in ("https", "http") or not u.hostname:
            raise ValueError(f"api_relay: bad upstream {upstream!r}")
        if u.scheme == "http" and u.hostname not in ("127.0.0.1", "localhost"):
            raise ValueError("api_relay: plain http is only for a loopback upstream (the mock)")
        self._key = key
        self.model = model
        self.max_tokens_cap = int(max_tokens_cap)
        self.upstream = upstream.rstrip("/")
        self._up = u
        self._up_base = u.path.rstrip("/")
        self._ctx = ssl_context() if u.scheme == "https" else None
        self.upstream_timeout_s = float(upstream_timeout_s)
        self.tokens = {name: new_token() for name in sorted(set(agents))}
        self._by_token = {t: n for n, t in self.tokens.items()}
        self.log_path = Path(log_path)
        self._log_lock = threading.Lock()
        self._local = threading.local()
        self.counts = {"requests": 0, "forwarded": 0, "refused": 0, "upstream_errors": 0, "client_gone": 0,
                       "by_status": {}, "by_agent": {}}
        self.server: http.server.ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.url: str | None = None

    # ---------------------------------------------------------------- lifecycle
    def start(self) -> str:
        relay = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            timeout = CLIENT_IDLE_TIMEOUT_S

            def log_message(self, *a):  # noqa: D401, ANN002  (no per-request stderr lines)
                return

            def do_POST(self):  # noqa: N802
                relay._handle(self)

            def do_GET(self):  # noqa: N802
                relay._handle(self)

            def do_PUT(self):  # noqa: N802
                relay._handle(self)

            def do_DELETE(self):  # noqa: N802
                relay._handle(self)

            def do_PATCH(self):  # noqa: N802
                relay._handle(self)

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        srv.daemon_threads = True
        self.server = srv
        port = srv.server_address[1]
        self.url = f"http://127.0.0.1:{port}"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        up = "api.anthropic.com" if self._up.hostname == "api.anthropic.com" else \
            (f"loopback :{self._up.port} (mock)" if self._up.hostname in ("127.0.0.1", "localhost") else self._up.hostname)
        self._log({"event": "relay_start", "port": port, "upstream": up, "model": self.model,
                   "max_tokens_cap": self.max_tokens_cap, "paths": list(ALLOWED_PATHS), "agents": sorted(self.tokens),
                   "pid": os.getpid()})
        self._thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.5}, daemon=True,
                                        name="api-relay")
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self.server is None:
            return
        srv, self.server = self.server, None
        try:
            srv.shutdown()
            srv.server_close()
        finally:
            self._log({"event": "relay_stop", **json.loads(json.dumps(self.counts))})

    # ---------------------------------------------------------------- internals
    def _log(self, rec: dict) -> None:
        rec = {"t_wall": time.time(), **rec}
        line = json.dumps(rec, separators=(",", ":")) + "\n"
        if self._key in line:  # cannot happen (no field carries it); never write it
            line = json.dumps({"t_wall": rec["t_wall"], "event": "relay_log_dropped", "why": "the key"}) + "\n"
        with self._log_lock:
            with open(self.log_path, "a") as fh:
                fh.write(line)
                fh.flush()

    def _count(self, agent: str | None, status: int) -> None:
        with self._log_lock:
            c = self.counts
            c["requests"] += 1
            c["by_status"][str(status)] = c["by_status"].get(str(status), 0) + 1
            a = agent or "?"
            c["by_agent"][a] = c["by_agent"].get(a, 0) + 1

    def _conn(self, fresh: bool = False):
        c = getattr(self._local, "conn", None)
        if c is not None and not fresh:
            return c
        if c is not None:
            try:
                c.close()
            except Exception:  # noqa: BLE001
                pass
        u = self._up
        if u.scheme == "https":
            c = http.client.HTTPSConnection(u.hostname, u.port or 443, timeout=self.upstream_timeout_s, context=self._ctx)
        else:
            c = http.client.HTTPConnection(u.hostname, u.port or 80, timeout=self.upstream_timeout_s)
        self._local.conn = c
        return c

    def _drop(self, conn) -> None:
        self._local.conn = None
        try:
            conn.close()
        except Exception:  # noqa: BLE001
            pass

    def _forward(self, path: str, raw: bytes, headers: dict) -> tuple[int, list[tuple[str, str]], bytes]:
        """One upstream call. A kept-alive connection that the upstream had closed meanwhile is retried once on a new
        connection; only a reused connection, and only when it failed before any response (the usual stale keep-alive
        case). Anything else is the caller's 502, which the SDK retries itself."""
        for attempt in (0, 1):
            reused = attempt == 0 and getattr(self._local, "conn", None) is not None
            conn = self._conn(fresh=attempt == 1)
            try:
                conn.request("POST", self._up_base + path, body=raw, headers=headers)
            except (ConnectionError, http.client.HTTPException, OSError):
                self._drop(conn)
                if reused:
                    continue
                raise
            try:
                resp = conn.getresponse()
            except (http.client.RemoteDisconnected, ConnectionResetError, BrokenPipeError):
                self._drop(conn)
                if reused:
                    continue
                raise
            except Exception:
                self._drop(conn)
                raise
            try:
                body = resp.read()
            except Exception:
                self._drop(conn)
                raise
            hdrs = resp.getheaders()
            if resp.will_close:
                self._drop(conn)
            return resp.status, hdrs, body
        raise ConnectionError("unreachable")

    def _reply(self, h, status: int, headers: list[tuple[str, str]], body: bytes) -> bool:
        """Send the response; False when the client is gone."""
        try:
            h.send_response(status)
            for k, v in headers:
                if k.lower() not in HOP_BY_HOP and k.lower() not in ("date", "server"):
                    h.send_header(k, v)
            h.send_header("Content-Length", str(len(body)))
            h.end_headers()
            h.wfile.write(body)
            h.wfile.flush()
            return True
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout, OSError):
            h.close_connection = True
            return False

    def _refuse(self, h, rec: dict, status: int, reason: str, t0: float) -> None:
        body = json.dumps({"type": "error", "error": {"type": REFUSED_TYPE,
                                                     "message": f"refused by the API relay: {reason}"}}).encode()
        gone = not self._reply(h, status, [("Content-Type", "application/json")], body)
        rec.update({"status": status, "refused": reason[:300], "forwarded": False, "client_gone": gone,
                    "latency_s": round(time.time() - t0, 3)})
        with self._log_lock:
            self.counts["refused"] += 1
        self._count(rec.get("agent"), status)
        self._log(rec)

    def _handle(self, h) -> None:
        t0 = time.time()
        hdr = {k.lower(): v for k, v in h.headers.items()}
        token = hdr.get("x-api-key") or ""
        agent = self._by_token.get(token)
        path = h.path
        rec = {"event": "relay", "agent": agent, "purpose": (hdr.get("x-bench-purpose") or None),
               "method": h.command, "path": path[:200], "status": None, "latency_s": None, "model": None,
               "max_tokens": None, "forwarded": False, "refused": None, "usage": None, "stop_reason": None,
               "request_id": None, "error_type": None, "retry_count": hdr.get("x-stainless-retry-count"),
               "client_gone": False}
        if rec["purpose"]:
            rec["purpose"] = str(rec["purpose"])[:40]
        # the body is always read (or the connection closed), so a kept-alive connection stays in step
        try:
            n = int(hdr.get("content-length") or 0)
        except ValueError:
            n = -1
        if "chunked" in (hdr.get("transfer-encoding") or "").lower() or n < 0 or n > MAX_BODY_BYTES:
            h.close_connection = True
            return self._refuse(h, rec, 413 if n > MAX_BODY_BYTES else 411, "a body with a Content-Length up to "
                                f"{MAX_BODY_BYTES >> 20} MB is required", t0)
        raw = h.rfile.read(n) if n else b""
        if agent is None:
            return self._refuse(h, rec, 401, "unknown relay token", t0)
        if h.command != "POST" or path not in ALLOWED_PATHS:
            return self._refuse(h, rec, 403, f"{h.command} {path[:120]} is not allowed (only POST /v1/messages)", t0)
        try:
            body = json.loads(raw)
        except ValueError:
            return self._refuse(h, rec, 400, "the body is not JSON", t0)
        if isinstance(body, dict):
            rec["model"] = str(body.get("model"))[:80] if body.get("model") is not None else None
            rec["max_tokens"] = body.get("max_tokens") if isinstance(body.get("max_tokens"), int) else None
        try:
            check_body(body, self.model, self.max_tokens_cap)
        except Refusal as r:
            return self._refuse(h, rec, r.status, r.reason, t0)
        fwd = {"x-api-key": self._key, "content-type": "application/json", "accept-encoding": "identity"}
        for k, v in hdr.items():
            if k in FORWARD_HEADERS or k.startswith(FORWARD_PREFIXES):
                fwd[k] = v
        fwd["content-type"] = "application/json"
        rec["forwarded"] = True
        try:
            status, up_headers, up_body = self._forward(path, raw, fwd)
        except Exception as e:  # noqa: BLE001  (connection failure, timeout, TLS)
            with self._log_lock:
                self.counts["upstream_errors"] += 1
            err = json.dumps({"type": "error", "error": {"type": "api_error",
                                                        "message": "the API relay could not reach the API"}}).encode()
            gone = not self._reply(h, 502, [("Content-Type", "application/json")], err)
            rec.update({"status": 502, "upstream_error": f"{type(e).__name__}"[:80], "client_gone": gone,
                        "latency_s": round(time.time() - t0, 3)})
            self._count(agent, 502)
            self._log(rec)
            return
        rec["status"] = status
        rid = next((v for k, v in up_headers if k.lower() == "request-id"), None)
        rec["request_id"] = rid
        try:
            data = json.loads(up_body) if up_body else None
        except ValueError:
            data = None
        if isinstance(data, dict):
            if status == 200:
                u = data.get("usage") or {}
                rec["usage"] = {"input_tokens": u.get("input_tokens"), "cache_read_input_tokens": u.get("cache_read_input_tokens"),
                                "cache_creation_input_tokens": u.get("cache_creation_input_tokens"),
                                "output_tokens": u.get("output_tokens"),
                                "thinking_tokens": (u.get("output_tokens_details") or {}).get("thinking_tokens")}
                rec["stop_reason"] = data.get("stop_reason")
                if data.get("model"):
                    rec["model"] = str(data.get("model"))[:80]
            elif isinstance(data.get("error"), dict):
                rec["error_type"] = str(data["error"].get("type"))[:60]
        gone = not self._reply(h, status, up_headers, up_body)
        rec.update({"client_gone": gone, "latency_s": round(time.time() - t0, 3)})
        with self._log_lock:
            self.counts["forwarded"] += 1
            if gone:
                self.counts["client_gone"] += 1
        self._count(agent, status)
        self._log(rec)


def agent_names_from_profiles(profiles_json: str | None) -> list[str]:
    """The agents' names from the PROFILES env value the runners pass to Mindcraft (a JSON list of profile paths)."""
    names = []
    try:
        paths = json.loads(profiles_json or "[]")
    except ValueError:
        return names
    for p in paths if isinstance(paths, list) else []:
        try:
            n = json.loads(Path(p).read_text()).get("name")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(n, str) and n:
            names.append(n)
    return names
