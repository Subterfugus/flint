#!/usr/bin/env python3
"""Tiny web server the test VM talks to (test tool, not part of the package).

Usage: serve.py DIR [PORT]      (default port 47613)

In the VM, the host is http://10.0.2.2:PORT. The server offers:
  GET /f/NAME   a file from DIR/files/ (the program, the unit, the agent)
  GET /next     the next job: DIR/queue/next.sh, handed out once
  PUT /r/NAME   the job's output, saved as DIR/results/NAME
Only listens on this machine (127.0.0.1); QEMU's user network forwards the
VM's requests to it.
"""
import http.server
import os
import sys

BASE = os.path.abspath(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 47613
for d in ("files", "queue", "results"):
    os.makedirs(os.path.join(BASE, d), exist_ok=True)


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, data=b""):
        self.send_response(code)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/next":
            path = os.path.join(BASE, "queue", "next.sh")
            if not os.path.exists(path):
                return self._send(404)
            data = open(path, "rb").read()
            os.remove(path)
            return self._send(200, data)
        if self.path.startswith("/f/"):
            path = os.path.join(BASE, "files", os.path.basename(self.path))
            if os.path.isfile(path):
                return self._send(200, open(path, "rb").read())
        self._send(404)

    def do_PUT(self):
        data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        path = os.path.join(BASE, "results", os.path.basename(self.path))
        with open(path + ".tmp", "wb") as f:
            f.write(data)
        os.replace(path + ".tmp", path)
        self._send(200)

    def log_message(self, *args):
        pass


http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
