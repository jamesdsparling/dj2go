"""Live test panel for the DJ2Go: run it and a browser page opens."""
import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from dj2go import ABSOLUTE, BUTTONS, LEDS, RELATIVE
from link import Link

PORT = 8427
PAGE = Path(__file__).with_name("gui.html")


class Panel:
    def __init__(self, dj):
        self.dj = dj
        self.changed = threading.Condition()
        self.version = 0
        self.values = {n: 0 for n in BUTTONS | RELATIVE} | {n: None for n in ABSOLUTE}
        self.seen = set()
        self.latched = set()  # LEDs switched on from the page
        self.last = None
        self.connections = 0
        self.connected = False

    def _bump(self):
        self.version += 1
        self.changed.notify_all()

    def _lit(self, name):
        return name in self.latched or bool(self.values[name])

    def handle(self, event):
        with self.changed:
            if event.kind == "relative":
                self.values[event.name] += event.value  # running total of steps
            else:
                self.values[event.name] = event.value
            self.seen.add(event.name)
            self.last = event._asdict()
            if event.name in LEDS:
                self.dj.led(event.name, self._lit(event.name))
            self._bump()

    def sync_connection(self):
        now = (self.dj.connected, self.dj.connections)
        if now == (self.connected, self.connections):
            return
        with self.changed:
            self.connected, self.connections = now
            for name in BUTTONS:
                self.values[name] = 0  # a release may have been lost
            for name in LEDS:
                self.dj.led(name, self._lit(name))
            self._bump()

    def toggle_led(self, name):
        with self.changed:
            self.latched ^= {name}
            self.dj.led(name, self._lit(name))
            self._bump()

    def snapshot(self):
        return json.dumps({
            "values": self.values, "seen": sorted(self.seen), "last": self.last,
            "connected": self.connected, "drops": max(0, self.connections - self.connected),
            "leds": [n for n in LEDS if self._lit(n)],
        })


def make_handler(panel):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                self._reply(200, "text/html; charset=utf-8", PAGE.read_bytes())
            elif self.path == "/events":
                self._stream()
            else:
                self._reply(404, "text/plain", b"not found")

        def do_POST(self):
            name = self.path.removeprefix("/led/")
            if name in LEDS:
                panel.toggle_led(name)
                self._reply(204)
            else:
                self._reply(404, "text/plain", b"no such LED")

        def _reply(self, status, ctype=None, body=b""):
            self.send_response(status)
            if ctype:
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _stream(self):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            sent = -1
            try:
                while True:
                    with panel.changed:
                        panel.changed.wait_for(lambda: panel.version != sent, timeout=5)
                        fresh = panel.version != sent
                        sent, data = panel.version, panel.snapshot()
                    self.wfile.write(f"data: {data}\n\n".encode() if fresh else b":\n\n")
            except (BrokenPipeError, ConnectionResetError):
                pass  # page closed

        def log_message(self, *_):
            pass

    return Handler


def serve(dj, open_browser=True):
    panel = Panel(dj)
    server = ThreadingHTTPServer(("127.0.0.1", PORT), make_handler(panel))
    server.daemon_threads = True
    stop = threading.Event()

    def read_midi():
        while not stop.wait(0.005):
            for event in dj.poll():
                panel.handle(event)
            panel.sync_connection()

    reader = threading.Thread(target=read_midi, daemon=True)
    reader.start()
    url = f"http://127.0.0.1:{PORT}/"
    print(f"DJ2Go panel at {url} (Ctrl-C to quit)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        stop.set()
        reader.join()
        server.server_close()


if __name__ == "__main__":
    with Link() as dj:
        serve(dj)
