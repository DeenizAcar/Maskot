# Maskot

A small creature that lives on your taskbar, eats your files, and carries them to a friend's screen. Windows and Android. **[Download the latest release](https://github.com/DeenizAcar/Maskot/releases/latest)** (interface in Turkish)

![Mascot poses drawn by the app's own renderer: walking, eating a file, parachuting, full cheeks, riding a rocket](docs/screenshots/poses.png)

Sending a file is a throw. Drop a file on the mascot and its cheeks puff up. Fling it off the edge of your screen and it walks in from the edge of your friend's screen, meets their mascot on the taskbar and hands the file over. Then it comes home. The coloured strip on each edge tells you whether anyone is there to catch it.

## Small things that make it feel alive

- Throw it upwards and it opens a parachute on the way down.
- Leave it at a friend's place for ten seconds and it gets on a rocket and flies home.
- It delivers messages as speech bubbles, wears hats you draw yourself, and hides when a game or video goes full screen.
- It walks across all your monitors, each with its own floor height.

## Under the hood

- **Desktop:** one Python file, [`maskot.py`](maskot.py), using tkinter and the Windows API directly for per-pixel transparent windows.
- **Android:** a Kotlin client with the same sprites and protocol ([`android/`](android/)).
- **Network:** direct on a shared network, otherwise through a small Cloudflare Worker ([`server/`](server/)). Friends pair with a four-part code such as `mavi-kedi-elma-42`. Interrupted transfers resume.
- **Tests** for physics, drawing, networking and compatibility between versions run on every push ([`testler/`](testler/)).

## Run it

```bash
py -m pip install tkinterdnd2 pillow websocket-client
py maskot.py
```

The complete Turkish guide is in [BENIOKU.md](BENIOKU.md).

Made by Deniz Acar. Code written with Claude Code.
