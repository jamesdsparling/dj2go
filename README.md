# dj2go

Read the controls of a Numark DJ2Go and switch its LEDs from Python.

| File | What it does |
|---|---|
| `dj2go.py` | The `DJ2Go` class: button, knob, fader and wheel events, and LED control |
| `link.py` | `Link`, with the same `led()` and `poll()`, which survives USB dropouts (macOS only) |
| `gui.py` | A test panel in the browser that shows every control live and switches the LEDs (macOS only, as it uses `link.py`) |

![The test panel, with every control of the DJ2Go](docs/screenshots/panel.png)

## Setup

Needs Python 3.9 or later.

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

## Use

```sh
.venv/bin/python dj2go.py     # print every event; buttons with an LED light up while held
.venv/bin/python gui.py       # open the test panel at http://127.0.0.1:8427
```

```python
from dj2go import DJ2Go

with DJ2Go() as dj:
    dj.led("a.play")
    for event in dj.events():
        print(event.kind, event.name, event.value)
```

- `button`: 1 when pressed, 0 when released.
- `absolute` (faders and knobs): 0 to 127.
- `relative` (wheels and browse): signed steps.

The control names, such as `a.play` and `crossfader`, are listed at the top of `dj2go.py`. Not affiliated with Numark.

## Licence

Copyright © 2026 James Sparling. Free software under the [GNU General Public License v3.0](LICENSE) only: you may use,
change and share it, and anything you publish that is based on it must be under the same licence, with its source.
