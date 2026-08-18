#!/usr/bin/env python3
"""Serve the built React frontend and proxy API requests to the backend."""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from pathlib import Path

from flask import Flask, Response, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / "dist"
PORT = int(os.environ.get("PORT", "2730"))
HOST = os.environ.get("HOST", "0.0.0.0")
API_BASE = os.environ.get("API_BASE", "http://127.0.0.1:2731")

app = Flask(__name__, static_folder=str(DIST_DIR), static_url_path="")


@app.route("/api/<path:subpath>", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def proxy_api(subpath: str):
    url = f"{API_BASE}/api/{subpath}"
    if request.query_string:
        url = f"{url}?{request.query_string.decode()}"

    headers = {}
    if request.content_type:
        headers["Content-Type"] = request.content_type

    data = request.get_data() if request.method in {"POST", "PUT", "PATCH"} else None
    proxy_request = urllib.request.Request(
        url,
        data=data,
        headers=headers,
        method=request.method,
    )

    try:
        with urllib.request.urlopen(proxy_request, timeout=30) as resp:
            excluded = {"transfer-encoding", "connection", "content-encoding"}
            response_headers = [
                (key, value)
                for key, value in resp.headers.items()
                if key.lower() not in excluded
            ]
            return Response(resp.read(), status=resp.status, headers=response_headers)
    except urllib.error.HTTPError as exc:
        return Response(exc.read(), status=exc.code, mimetype=exc.headers.get_content_type())


@app.route("/", defaults={"path": ""})
@app.route("/<path:path>")
def serve_spa(path: str):
    if path.startswith("api/"):
        return Response("API proxy misconfigured", status=502)

    if path and (DIST_DIR / path).is_file():
        return send_from_directory(DIST_DIR, path)
    return send_from_directory(DIST_DIR, "index.html")


if __name__ == "__main__":
    if not DIST_DIR.is_dir():
        raise SystemExit(
            f"Build output not found at {DIST_DIR}. Run `npm run build` first."
        )
    app.run(host=HOST, port=PORT, debug=False)
