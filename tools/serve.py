#!/usr/bin/env python3
"""Serve the page locally. Python's own http.server cannot send part of a file, which films need in order to loop and seek.

    tools/serve.py [PORT]
"""
import http.server
import io
import os
import re
import sys
from pathlib import Path


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args):
        super().__init__(*args, directory=Path(__file__).resolve().parent.parent / "docs")

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")  # always show the newest results
        super().end_headers()

    def send_head(self):
        wanted, path = re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", "")), self.translate_path(self.path)
        if not wanted or not os.path.isfile(path):
            return super().send_head()
        size = os.path.getsize(path)
        first, last = int(wanted[1]), min(int(wanted[2] or size - 1), size - 1)
        if first > last:
            self.send_error(416)
            return None
        with open(path, "rb") as f:
            f.seek(first)
            part = f.read(last - first + 1)
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(path))
        self.send_header("Content-Range", f"bytes {first}-{last}/{size}")
        self.send_header("Content-Length", str(len(part)))
        self.end_headers()
        return io.BytesIO(part)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8790), Handler).serve_forever()
