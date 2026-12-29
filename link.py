"""Keeps a DJ2Go usable across USB dropouts (macOS only).

The MIDI port lives in a child process that is replaced whenever the device
re-enumerates: a running process can keep a stale CoreMIDI port list and a dead
connection, while a new one always starts clean.
"""
import multiprocessing
import re
import signal
import subprocess
import time

from dj2go import DJ2Go

CHECK_EVERY = 0.5  # seconds between USB checks


def usb_id():
    """Registry ID of the attached device; it changes on every reconnect."""
    out = subprocess.run(["ioreg", "-p", "IOUSB", "-w0"], capture_output=True, text=True).stdout
    match = re.search(r"Numark DJ2Go@.*?id (0x[0-9a-f]+)", out)
    return match and match[1]


def _worker(conn):
    signal.signal(signal.SIGINT, signal.SIG_IGN)  # the parent decides when to stop
    try:
        with DJ2Go() as dj:
            conn.send("ready")
            while True:
                while conn.poll(0.005):
                    dj.led(*conn.recv())
                for event in dj.poll():
                    conn.send(event)
    except (OSError, EOFError):
        pass  # port not there yet, or the parent has gone; the parent retries


class Link:
    """Same led()/poll() interface as DJ2Go, but survives reconnects."""

    def __init__(self):
        self.connected = False
        self.connections = 0
        self._proc = self._conn = self._id = None
        self._next_check = 0

    def _start(self, device):
        ctx = multiprocessing.get_context("spawn")
        self._conn, theirs = ctx.Pipe()
        self._proc = ctx.Process(target=_worker, args=(theirs,), daemon=True)
        self._proc.start()
        theirs.close()
        self._id = device

    def close(self):
        self.connected = False
        if self._proc:
            self._conn.close()  # the worker sees EOF, clears the LEDs and exits
            self._proc.join(1)
            if self._proc.is_alive():
                self._proc.kill()
                self._proc.join()
            self._proc = self._conn = None

    def _check(self):
        if time.monotonic() < self._next_check:
            return
        self._next_check = time.monotonic() + CHECK_EVERY
        device = usb_id()
        if self._proc and (device != self._id or not self._proc.is_alive()):
            self.close()
        if device and not self._proc:
            self._start(device)

    def led(self, name, on=True):
        if self.connected:
            try:
                self._conn.send((name, bool(on)))
            except OSError:
                self.connected = False  # _check() replaces the worker

    def poll(self):
        self._check()
        try:
            while self._conn and self._conn.poll():
                item = self._conn.recv()
                if item == "ready":
                    self.connected = True
                    self.connections += 1
                else:
                    yield item
        except (OSError, EOFError):
            self.connected = False

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
