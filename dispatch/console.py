"""Generate the offline timeline or serve a loopback-only read-only monitor."""

import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from .engine import ROOT, parse, Stream, read


def page(live=False):
    stream = Stream()
    frames = []
    for line in (ROOT / "events.jsonl").read_text().splitlines():
        event = parse(line)
        change = stream.apply(event)
        data = stream.decision()
        if data["status"] == "advisory":
            frames.append(
                dict(
                    **data,
                    event=f"{event.source} / {event.key} · rev {event.revision} · {event.at} · {change}",
                )
            )
    payload = json.dumps(None if live else frames).replace("<", "\\u003c")
    return (ROOT / "template.html").read_text().replace("__FRAMES__", payload)


def watch(path):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get("Host") not in {"127.0.0.1:38754", "localhost:38754"}:
                return self.send_error(403)
            if self.path == "/":
                body, kind = page(True), "text/html"
            elif self.path == "/snapshot":
                try:
                    state = read(path)
                except (OSError, ValueError):
                    state = {"status": "review", "reason": "invalid or missing feed"}
                body, kind = json.dumps(state), "application/json"
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Type", kind + "; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body.encode())

    with HTTPServer(("127.0.0.1", 38754), Handler) as http:
        print("http://127.0.0.1:38754", flush=True)
        http.serve_forever()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--watch", type=Path)
    args = p.parse_args()
    if args.watch:
        watch(args.watch)
    else:
        (ROOT.parent / "dispatch.html").write_text(page())
