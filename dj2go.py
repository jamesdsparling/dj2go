"""Numark DJ2Go input and LED control. Protocol: docs/numark-dj2go-midi-spec.pdf

Run directly to print every event; lit buttons glow while held.
"""
from typing import NamedTuple

import mido

LEDS = {  # these are also buttons; the LED uses the button's note number
    "a.cue": 0x33, "a.play": 0x3B, "a.sync": 0x40, "a.pfl": 0x65,
    "b.cue": 0x3C, "b.play": 0x42, "b.sync": 0x47, "b.pfl": 0x66,
}
BUTTONS = LEDS | {
    "a.load": 0x4B, "a.bend+": 0x43, "a.bend-": 0x44,
    "b.load": 0x34, "b.bend+": 0x45, "b.bend-": 0x46,
    "back": 0x59, "enter": 0x5A,
}
ABSOLUTE = {  # knobs and faders, 0..127
    "a.volume": 0x08, "b.volume": 0x09, "crossfader": 0x0A,
    "headphone": 0x0B, "a.pitch": 0x0D, "b.pitch": 0x0E, "master": 0x17,
}
RELATIVE = {"b.wheel": 0x18, "a.wheel": 0x19, "browse": 0x1A}  # signed steps

_NOTES = {n: name for name, n in BUTTONS.items()}
_ABS = {n: name for name, n in ABSOLUTE.items()}
_REL = {n: name for name, n in RELATIVE.items()}


class Event(NamedTuple):
    kind: str   # "button", "absolute" or "relative"
    name: str
    value: int  # button: 1 down / 0 up; absolute: 0..127; relative: signed steps


def decode(msg):
    """Turn a mido message into an Event, or None if it is not a known control."""
    if msg.type in ("note_on", "note_off") and msg.note in _NOTES:
        down = msg.type == "note_on" and msg.velocity > 0
        return Event("button", _NOTES[msg.note], int(down))
    if msg.type == "control_change":
        if msg.control in _ABS:
            return Event("absolute", _ABS[msg.control], msg.value)
        if msg.control in _REL:
            step = msg.value - 128 if msg.value >= 64 else msg.value
            return Event("relative", _REL[msg.control], step)
    return None


class DJ2Go:
    def __init__(self, port="Numark DJ2Go"):
        self._in = mido.open_input(self._find(mido.get_input_names(), port))
        try:
            self._out = mido.open_output(self._find(mido.get_output_names(), port))
        except Exception:
            self._in.close()
            raise

    @staticmethod
    def _find(names, wanted):
        for name in names:
            if wanted in name:
                return name
        raise OSError(f"{wanted!r} not found; MIDI ports: {names}")

    def led(self, name, on=True):
        self._out.send(mido.Message("note_on", note=LEDS[name], velocity=127 if on else 0))

    def all_leds(self, on=True):
        for name in LEDS:
            self.led(name, on)

    def events(self):
        """Block, yielding Events forever."""
        for msg in self._in:
            if event := decode(msg):
                yield event

    def poll(self):
        """Yield Events already waiting, without blocking."""
        for msg in self._in.iter_pending():
            if event := decode(msg):
                yield event

    def close(self):
        self.all_leds(False)
        self._in.close()
        self._out.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


if __name__ == "__main__":
    with DJ2Go() as dj:
        print("Listening; Ctrl-C to quit")
        try:
            for event in dj.events():
                print(f"{event.kind:9} {event.name:11} {event.value}", flush=True)
                if event.name in LEDS:
                    dj.led(event.name, event.value)
        except KeyboardInterrupt:
            pass
