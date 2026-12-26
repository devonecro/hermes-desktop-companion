#!/usr/bin/python3
import argparse
import array
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import time

import cairo
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_foreign("cairo")
from gi.repository import Gdk, Gio, GLib, Gtk

WIDTH, HEIGHT = 460, 112
ROOT = Path(__file__).resolve().parent.parent
LOG = Path(os.environ.get("HERMES_HOME", str(Path.home() / ".hermes"))) / "logs/agent.log"
COLORS = {
    "idle": ((.32, .68, .85), (.34, .28, .68)),
    "wake": ((.45, .94, 1), (.55, .48, 1)),
    "listening": ((.37, 1, .84), (.32, .68, 1)),
    "thinking": ((.43, .71, 1), (.57, .39, .97)),
    "speaking": ((.55, .94, 1), (.81, .45, 1)),
}
LABELS = {"wake": "JARVIS", "listening": "Listening", "thinking": "Thinking", "speaking": "Speaking"}


def clamp(value, low=0.0, high=1.0):
    return max(low, min(high, value))


def capsule(cr, x, y, w, h):
    r = h / 2
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, math.pi / 2)
    cr.arc(x + r, y + r, r, math.pi / 2, 3 * math.pi / 2)
    cr.close_path()


def render(cr, now, openness, state, levels, accent):
    openness = clamp(openness)
    w = 52 + openness * 324
    h = 8 + openness * 61
    x = (WIDTH - w) / 2
    y = -5 + openness * 18
    light, violet = COLORS[state]
    for i in range(9, 0, -1):
        spread = i * 2.1
        shadow_y = y + 4 - spread / 2
        capsule(cr, x - spread, shadow_y, w + 2 * spread, h + spread)
        cr.set_source_rgba(.015, .022, .05, .025 * openness)
        cr.fill()
    capsule(cr, x, y, w, h)
    background = cairo.LinearGradient(0, y, 0, y + h)
    background.add_color_stop_rgba(0, .079, .10, .17, .99)
    background.add_color_stop_rgba(.59, .028, .038, .073, .99)
    background.add_color_stop_rgba(1, .019, .023, .048, .99)
    cr.set_source(background)
    cr.fill_preserve()
    cr.set_source_rgba(*light, .25 + .21 * openness)
    cr.set_line_width(1.05)
    cr.stroke()
    travel = math.sin(now * 1.9)
    beam = cairo.LinearGradient(x, y, x + w, y + h / 2)
    center = .5 + .24 * travel
    beam.add_color_stop_rgba(0, *violet, 0)
    beam.add_color_stop_rgba(max(.02, center - .24), *violet, .28 * openness)
    beam.add_color_stop_rgba(center, *light, (.75 + .25 * accent) * openness)
    beam.add_color_stop_rgba(min(.98, center + .2), *violet, .55 * openness)
    beam.add_color_stop_rgba(1, *light, 0)
    for stroke, alpha in [(8, .05), (4, .14), (1.5, 1)]:
        capsule(cr, x, y, w, h)
        cr.set_source(beam)
        cr.set_line_width(stroke)
        cr.push_group()
        cr.stroke()
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)
    content = clamp((openness - .65) / .35)
    if content <= 0:
        return
    cy = y + h / 2
    orb_x = x + 34
    halo = cairo.RadialGradient(orb_x, cy, 1, orb_x, cy, 26)
    halo.add_color_stop_rgba(0, *light, .23 * content)
    halo.add_color_stop_rgba(1, *light, 0)
    cr.set_source(halo)
    cr.arc(orb_x, cy, 26, 0, math.tau)
    cr.fill()
    cr.set_line_width(1.3)
    for angle, col in [(now * 1.9, light), (-now * 1.26 + 2, violet)]:
        cr.set_source_rgba(*col, .88 * content)
        cr.arc(orb_x, cy, 13, angle, angle + 1.64)
        cr.stroke()
    cr.set_source_rgba(*light, content)
    cr.arc(orb_x, cy, 3.2 + 1.4 * accent, 0, math.tau)
    cr.fill()
    cr.select_font_face("Sans", 0, 1)
    cr.set_font_size(15)
    cr.set_source_rgba(.91, .95, 1, content)
    cr.move_to(x + 62, cy + 5)
    cr.show_text(LABELS.get(state, "JARVIS"))
    for i, level in enumerate(levels):
        pos = x + w - 132 + i * 6.8
        center_weight = 1 - .55 * abs(i - 7) / 7
        bar_h = 3.0 + 39 * clamp(level) * center_weight
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.set_line_width(2.65)
        cr.set_source_rgba(*light if i < 8 else violet, (.4 + .56 * level) * content)
        cr.move_to(pos, cy - bar_h / 2)
        cr.line_to(pos, cy + bar_h / 2)
        cr.stroke()


class Playback:
    """Monitor a single local Hermes playback stream through PipeWire Pulse."""
    def __init__(self):
        self.target = None
        self.changed = 0.0
        self.level = 0.0
        self.peak = 0.0
        self.proc = None
        self.stop = threading.Event()
        self.armed = threading.Event()
        threading.Thread(target=self.watch, daemon=True).start()

    @staticmethod
    def command(*args):
        return subprocess.check_output(args, stderr=subprocess.DEVNULL, timeout=1.3)

    @staticmethod
    def belongs(pid, roots):
        for _ in range(8):
            if pid in roots:
                return True
            if pid <= 1:
                break
            try:
                data = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
                pid = int(data[1])
            except (OSError, IndexError, ValueError):
                break
        return False

    def streams(self):
        roots = {int(row.split()[0]) for row in
                 self.command("ps", "-C", "hermes", "-o", "pid=,tty=").decode().splitlines()
                 if "pts/" in row}
        inputs = json.loads(self.command("pactl", "-f", "json", "list", "sink-inputs"))
        sinks = {x["index"]: x for x in json.loads(self.command("pactl", "-f", "json", "list", "sinks"))}
        nodes = {}
        if any(not s["properties"].get("application.process.id") for s in inputs):
            objects = json.loads(self.command("pw-dump"))
            clients = {o["id"]: (o.get("info", {}).get("props") or {}) for o in objects
                       if o["type"].endswith(":Client")}
            for obj in objects:
                props = obj.get("info", {}).get("props") or {}
                serial = props.get("object.serial")
                if serial is not None:
                    nodes[int(serial)] = clients.get(props.get("client.id"), {})
        for s in reversed(inputs):
            props = s["properties"]
            if s["corked"] or s.get("mute", False):
                continue
            raw_pid = props.get("application.process.id") or nodes.get(s["index"], {}).get("pipewire.sec.pid") or 0
            demo = props.get("media.name") == "JARVIS Island Preview" or props.get("application.name") == "JARVIS Island Preview"
            if demo or self.belongs(int(raw_pid), roots):
                if sink := sinks.get(s["sink"]):
                    return s["index"], sink["name"] + ".monitor"
        return None

    def watch(self):
        while not self.stop.is_set():
            try:
                target = self.streams() if self.armed.is_set() else None
                if target != self.target or (target and (not self.proc or self.proc.poll() is not None)):
                    self.close_stream()
                    self.target = target
                    if target:
                        self.proc = subprocess.Popen(
                            ["parec", "--raw", "--format=s16le", "--channels=1", "--rate=16000",
                             "--latency-msec=35", f"--device={target[1]}", f"--monitor-stream={target[0]}"],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
                        threading.Thread(target=self.read, args=(self.proc,), daemon=True).start()
            except (OSError, ValueError, KeyError, subprocess.SubprocessError):
                pass
            self.stop.wait(.23)
        self.close_stream()

    def close_stream(self):
        proc, self.proc = self.proc, None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=.6)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()

    def read(self, proc):
        while self.proc is proc:
            block = proc.stdout.read(640)
            if not block:
                break
            pcm = array.array("h")
            pcm.frombytes(block[:len(block) - len(block) % 2])
            if not pcm:
                continue
            rms = math.sqrt(sum(v * v for v in pcm) / len(pcm)) / 32768
            peak = max(abs(v) for v in pcm) / 32768
            self.level = clamp(rms ** .60 * 2.5)
            self.peak = clamp((peak - rms) * 2)
            if rms > .009:
                self.changed = time.monotonic()
        proc.stdout.close()


class Island:
    def __init__(self):
        self.state = "idle"
        self.since = time.monotonic()
        self.amount = 0.0
        self.velocity = 0.0
        self.bars = [0.0] * 15
        self.accent = 0.0
        self.file = None
        self.audio = Playback()
        self.demo = None
        self.demo_started = 0.0
        self.last = self.since
        self.was_speaking = False
        self.app = Gtk.Application(application_id="local.hermes.VoiceIsland")
        self.app.connect("activate", self.activate)
        self.app.connect("shutdown", lambda *_: self.audio.stop.set())
        self.app.add_main_option("demo", 0, GLib.OptionFlags.NONE, GLib.OptionArg.NONE, "Preview the animation", None)
        self.app.connect("handle-local-options", self.options)
        action = Gio.SimpleAction.new("demo", None)
        action.connect("activate", lambda *_: self.preview())
        self.app.add_action(action)
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.app.quit())
        self.app.add_action(quit_action)

    def options(self, _app, options):
        if options.contains("demo"):
            self.app.register()
            self.app.activate_action("demo", None)
            if self.app.get_is_remote():
                return 0
        return -1

    def activate(self, app):
        if app.get_active_window():
            return
        win = Gtk.ApplicationWindow(application=app, title="JARVIS Voice Island")
        win.set_decorated(False)
        win.set_resizable(False)
        win.set_default_size(WIDTH, HEIGHT)
        win.add_css_class("jarvis-island")
        gi.require_version("Gtk4LayerShell", "1.0")
        from gi.repository import Gtk4LayerShell as Layer
        if not Layer.is_supported():
            raise RuntimeError("This desktop does not advertise Wayland layer shell.")
        Layer.init_for_window(win)
        Layer.set_namespace(win, "jarvis-island")
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_anchor(win, Layer.Edge.TOP, True)
        Layer.set_exclusive_zone(win, -1)
        Layer.set_margin(win, Layer.Edge.TOP, int(os.environ.get("HERMES_ISLAND_TOP_MARGIN", "31")))
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.NONE)
        css = Gtk.CssProvider()
        css.load_from_string("window.jarvis-island, window.jarvis-island > * { background: transparent; box-shadow: none; }")
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.area = Gtk.DrawingArea()
        self.area.set_draw_func(self.draw)
        win.set_child(self.area)
        win.connect("realize", lambda w: self.input_region(w))
        click = Gtk.GestureClick.new()
        click.set_button(1)
        click.connect("released", lambda *_: self.preview())
        self.area.add_controller(click)
        win.present()
        GLib.timeout_add(75, self.events)
        GLib.timeout_add(16, self.tick)
        print("JARVIS Wayland island mapped", flush=True)

    def input_region(self, win):
        region = cairo.Region(cairo.RectangleInt(WIDTH // 2 - 27, 0, 54, 17))
        win.get_surface().set_input_region(region)

    def change(self, status):
        if status != self.state:
            self.state = status
            self.since = time.monotonic()
            if status in ("thinking", "speaking"):
                self.audio.armed.set()
            else:
                self.audio.armed.clear()
            print(f"Voice island: {status}", flush=True)

    def preview(self):
        if self.demo is not None:
            return
        if not (ROOT / "data/island-preview.wav").is_file():
            print("Run install-pocket-tts to enable the spoken preview.", flush=True)
            return
        self.demo = "warmup"
        self.demo_started = time.monotonic()
        self.change("wake")

    def events(self):
        try:
            current = LOG.stat()
            if self.file is None or os.fstat(self.file.fileno()).st_ino != current.st_ino or self.file.tell() > current.st_size:
                if self.file:
                    self.file.close()
                self.file = LOG.open()
                self.file.seek(0, os.SEEK_END)
            for line in iter(self.file.readline, ""):
                if self.demo:
                    continue
                if "wake word: phrase detected" in line:
                    self.change("wake")
                elif "Voice recording started" in line:
                    self.change("listening")
                elif "Voice recording stopped" in line:
                    self.change("thinking")
                elif "wake word: listening" in line and self.state != "speaking":
                    self.change("idle")
        except OSError:
            pass
        return True

    def tick(self):
        now = time.monotonic()
        dt = clamp(now - self.last, .008, .04)
        self.last = now
        if self.demo == "warmup":
            elapsed = now - self.demo_started
            if 0.6 < elapsed < 1.5:
                self.change("listening")
            elif 1.5 <= elapsed < 2.25:
                self.change("thinking")
            elif elapsed >= 2.25:
                self.demo = subprocess.Popen(["pw-play", "--volume=.4", "--properties",
                                              '{"media.name":"JARVIS Island Preview","application.name":"JARVIS Island Preview"}',
                                              str(ROOT / "data/island-preview.wav")],
                                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        elif self.demo and self.demo.poll() is not None:
            self.demo = None
            self.change("idle")

        audio_age = now - self.audio.changed
        speaking = audio_age < .38 and (self.demo or self.state in ("thinking", "speaking"))
        if speaking:
            self.change("speaking")
        elif self.was_speaking and now - self.since > .46 and not self.audio.target:
            self.change("idle")
        elif self.state == "speaking" and audio_age > 1.8:
            self.change("idle")
        self.was_speaking = speaking
        if self.state in ("wake", "listening", "thinking") and now - self.since > 55:
            self.change("idle")
        goal = float(self.state != "idle")
        self.velocity += (220 * (goal - self.amount) - 23 * self.velocity) * dt
        self.amount += self.velocity * dt
        for i, old in enumerate(self.bars):
            if speaking:
                target = self.audio.level * (.56 + .44 * (.5 + .5 * math.sin(now * 18 + i * 1.43)))
            elif self.state == "listening":
                target = .19 + .16 * (.5 + .5 * math.sin(now * 5 - i * .56))
            elif self.state == "thinking":
                target = .08 + .38 * max(0, math.cos(now * 5 - i * .49)) ** 3
            else:
                target = .04
            self.bars[i] = old + (target - old) * (.45 if target > old else .19)
        target_peak = self.audio.peak if speaking else 0
        self.accent += (target_peak - self.accent) * .25
        if goal or abs(self.amount) > .001 or abs(self.velocity) > .002:
            self.area.queue_draw()
        return True

    def draw(self, _widget, cr, _width, _height):
        render(cr, time.monotonic(), self.amount, self.state, self.bars, self.accent)


if __name__ == "__main__":
    Island().app.run()
