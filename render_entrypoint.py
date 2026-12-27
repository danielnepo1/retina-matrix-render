#!/usr/bin/env python3
"""Render entrypoint for retina_matrix/web.

Requires RETINA_AUTH, starts the Matrix on 127.0.0.1:3000 and exposes a small
proxy on 0.0.0.0:$PORT. GET /healthz is open (no data); everything else is
forwarded untouched, so the Matrix keeps enforcing Basic auth itself.
Standard library only.
"""

import http.client
import os
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BACKEND = ("127.0.0.1", 3000)
APP = Path(os.environ.get("RETINA_APP", Path(__file__).resolve().parent))
HOP = {
    "connection", "keep-alive", "proxy-authenticate", "proxy-authorization",
    "te", "trailers", "transfer-encoding", "upgrade", "proxy-connection",
}


def fail(msg):
    print("render_entrypoint: " + msg, file=sys.stderr, flush=True)
    sys.exit(2)


def check_auth():
    cred = os.environ.get("RETINA_AUTH", "")
    user, sep, password = cred.partition(":")
    if not sep or not user or len(password) < 16:
        fail("RETINA_AUTH is required as user:password with a password of at least 16 characters.")


def backend_alive():
    try:
        conn = http.client.HTTPConnection(*BACKEND, timeout=5)
        conn.request("GET", "/")
        resp = conn.getresponse()
        resp.read()
        conn.close()
        return resp.status in (200, 401)
    except OSError:
        return False


class Proxy(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "retina-render"
    sys_version = ""

    def log_message(self, fmt, *args):
        # Never log request lines (may carry nothing secret, but keep logs minimal).
        pass

    def healthz(self):
        ok = backend_alive()
        body = b'{"status":"ok"}' if ok else b'{"status":"unavailable"}'
        self.send_response(200 if ok else 503)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def proxy(self):
        if self.headers.get("Transfer-Encoding", "").lower() == "chunked":
            self.send_error(411, "Length required")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self.send_error(400, "Bad Content-Length")
            return
        body = self.rfile.read(length) if length > 0 else None
        try:
            conn = http.client.HTTPConnection(*BACKEND, timeout=300)
            conn.putrequest(self.command, self.path, skip_host=True, skip_accept_encoding=True)
            for key, value in self.headers.items():
                if key.lower() in HOP or key.lower() == "host":
                    continue
                conn.putheader(key, value)
            conn.putheader("Host", "%s:%d" % BACKEND)
            conn.endheaders(body)
            resp = conn.getresponse()
            data = resp.read()
            headers = resp.getheaders()
            conn.close()
        except OSError:
            msg = b'{"error":"backend unavailable"}'
            self.send_response(502)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(msg)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            if self.command != "HEAD":
                self.wfile.write(msg)
            return
        self.send_response_only(resp.status, resp.reason)
        has_length = False
        for key, value in headers:
            low = key.lower()
            if low in HOP:
                continue
            if low == "content-length":
                has_length = True
            self.send_header(key, value)
        no_body = self.command == "HEAD" or resp.status in (204, 304) or 100 <= resp.status < 200
        if not has_length and not (resp.status in (204, 304) or 100 <= resp.status < 200):
            self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if not no_body:
            self.wfile.write(data)

    def dispatch(self):
        if self.path.split("?", 1)[0] == "/healthz" and self.command in ("GET", "HEAD"):
            return self.healthz()
        return self.proxy()

    do_GET = do_HEAD = do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = dispatch


def main():
    check_auth()
    home = Path(os.environ.get("RETINA_HOME", "/tmp/retina-home"))
    try:
        home.mkdir(parents=True, exist_ok=True)
        probe = home / ".write-test"
        probe.write_bytes(b"")
        probe.unlink()
    except OSError as e:
        fail("RETINA_HOME is not writable: %s" % e)
    try:
        port = int(os.environ.get("PORT", "10000"))
    except ValueError:
        fail("PORT must be an integer.")

    cmd = [sys.executable, "-B", "-m", "retina_matrix", "serve",
           "--host", "127.0.0.1", "--port", "3000", "--home", str(home)]
    if os.environ.get("RETINA_EXTERNAL_WORKER") == "1":
        cmd.append("--external-worker")
    child = subprocess.Popen(cmd, cwd=APP, start_new_session=True)

    server = ThreadingHTTPServer(("0.0.0.0", port), Proxy)
    server.daemon_threads = True

    def stop(*_):
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)

    watcher_stop = threading.Event()

    def watch():
        while not watcher_stop.wait(1):
            if child.poll() is not None:
                print("render_entrypoint: Matrix process exited (%s)" % child.returncode,
                      file=sys.stderr, flush=True)
                stop()
                return

    threading.Thread(target=watch, daemon=True).start()
    print("render_entrypoint: listening on 0.0.0.0:%d" % port, flush=True)
    try:
        server.serve_forever()
    finally:
        watcher_stop.set()
        server.server_close()
        if child.poll() is None:
            try:
                os.killpg(child.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                child.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
        try:
            os.killpg(child.pid, signal.SIGKILL)  # any leftover worker in the group
        except ProcessLookupError:
            pass
    rc = child.returncode or 0
    sys.exit(128 - rc if rc < 0 else rc)


if __name__ == "__main__":
    main()
