# -*- coding: utf-8 -*-
"""IR Guesser - sends NEC codes through the phone's IR blaster (Kivy).
Sweeps address/command ranges so you can find the code the receiver reacts to.
"""
import os
import threading
import time

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.gridlayout import GridLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.spinner import Spinner
from kivy.uix.textinput import TextInput

Window.softinput_mode = "below_target"  # keyboard must not cover the fields

CARRIER = 38000


def nec_pattern(addr, cmd, ext):
    """NEC frame as a list of microsecond durations (on, off, on, ...)."""
    if ext:  # extended NEC: 16-bit address, no inverted copy
        data = [addr & 0xFF, (addr >> 8) & 0xFF, cmd & 0xFF, (~cmd) & 0xFF]
    else:    # classic NEC: address + inverted address
        data = [addr & 0xFF, (~addr) & 0xFF, cmd & 0xFF, (~cmd) & 0xFF]
    pat = [9000, 4500]
    for byte in data:
        for i in range(8):  # LSB first
            pat += [560, 1690 if (byte >> i) & 1 else 560]
    pat.append(560)  # stop bit
    return pat


class IRBlaster:
    def __init__(self):
        self.mgr = None
        self.ok = False
        self.err = ""
        try:
            from jnius import autoclass
            act = autoclass("org.kivy.android.PythonActivity").mActivity
            ctx = autoclass("android.content.Context")
            self.mgr = act.getSystemService(ctx.CONSUMER_IR_SERVICE)
            self.ok = bool(self.mgr) and bool(self.mgr.hasIrEmitter())
        except Exception as e:  # desktop or no IR service
            self.err = str(e)

    def send(self, pattern):
        if self.mgr is not None:
            self.mgr.transmit(CARRIER, pattern)


class IRApp(App):
    def build(self):
        self.title = "IR Guesser"
        self.ir = IRBlaster()
        self.running = False
        self.idx = 0
        self.total = 0
        self.found = []

        root = ScrollView()
        box = BoxLayout(orientation="vertical", size_hint_y=None,
                        spacing=dp(6), padding=dp(8))
        box.bind(minimum_height=box.setter("height"))

        txt = "IR emitter: OK" if self.ir.ok else "No IR emitter found on this phone"
        self.status = Label(text=txt, size_hint_y=None, height=dp(36))
        box.add_widget(self.status)

        self.mode = Spinner(text="NEC 8-bit address",
                            values=("NEC 8-bit address", "NEC 16-bit address"),
                            size_hint_y=None, height=dp(44))
        self.sweep = Spinner(text="All commands per address",
                             values=("All commands per address",
                                     "All addresses per command"),
                             size_hint_y=None, height=dp(44))
        box.add_widget(self.mode)
        box.add_widget(self.sweep)

        grid = GridLayout(cols=2, size_hint_y=None, spacing=dp(4))
        grid.bind(minimum_height=grid.setter("height"))
        self.addr_from = self.field(grid, "Address from (hex)", "00")
        self.addr_to = self.field(grid, "Address to (hex)", "FF")
        self.cmd_from = self.field(grid, "Command from (hex)", "00")
        self.cmd_to = self.field(grid, "Command to (hex)", "FF")
        self.delay = self.field(grid, "Delay between codes (ms)", "120")
        self.repeat = self.field(grid, "Repeats per code", "1")
        box.add_widget(grid)

        self.info = Label(text="", size_hint_y=None, height=dp(60))
        box.add_widget(self.info)

        box.add_widget(self.row(("Start", self.start), ("Stop", self.stop),
                                ("Reset", self.reset)))
        box.add_widget(self.row(("-1", self.back), ("Resend", self.resend),
                                ("+1", self.forward)))
        box.add_widget(self.row(("Mark as FOUND", self.mark)))

        self.log = Label(text="Found codes:", size_hint_y=None, height=dp(160),
                         halign="left", valign="top")
        self.log.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
        box.add_widget(self.log)

        root.add_widget(box)
        self.refresh_total()
        return root

    # ---- UI helpers ----
    def field(self, grid, label, default):
        grid.add_widget(Label(text=label, size_hint_y=None, height=dp(44)))
        ti = TextInput(text=default, multiline=False, size_hint_y=None,
                       height=dp(44))
        grid.add_widget(ti)
        return ti

    def row(self, *buttons):
        r = BoxLayout(size_hint_y=None, height=dp(52), spacing=dp(6))
        for name, cb in buttons:
            r.add_widget(Button(text=name, on_release=lambda _b, f=cb: f()))
        return r

    def set_info(self, text):
        Clock.schedule_once(lambda dt: setattr(self.info, "text", text))

    # ---- range / code mapping ----
    def read_params(self):
        ext = self.mode.text.endswith("16-bit address")
        amax = 0xFFFF if ext else 0xFF
        a0 = min(int(self.addr_from.text, 16), amax)
        a1 = min(int(self.addr_to.text, 16), amax)
        c0 = min(int(self.cmd_from.text, 16), 0xFF)
        c1 = min(int(self.cmd_to.text, 16), 0xFF)
        if a1 < a0 or c1 < c0:
            raise ValueError("'to' must be >= 'from'")
        delay = max(int(self.delay.text or "120"), 80)
        rep = max(int(self.repeat.text or "1"), 1)
        return ext, a0, a1, c0, c1, delay, rep

    def refresh_total(self):
        try:
            ext, a0, a1, c0, c1, delay, rep = self.read_params()
            self.total = (a1 - a0 + 1) * (c1 - c0 + 1)
            mins = self.total * delay * rep / 60000.0
            self.set_info("Codes: %d  (~%.1f min)" % (self.total, mins))
        except Exception as e:
            self.set_info("Check values: %s" % e)

    def code_at(self, idx):
        ext, a0, a1, c0, c1, delay, rep = self.read_params()
        na, nc = a1 - a0 + 1, c1 - c0 + 1
        if self.sweep.text.startswith("All commands"):
            return ext, a0 + idx // nc, c0 + idx % nc
        return ext, a0 + idx % na, c0 + idx // na

    # ---- sending ----
    def fire(self, idx):
        ext, a, c = self.code_at(idx)
        _e, _a0, _a1, _c0, _c1, delay, rep = self.read_params()
        pat = nec_pattern(a, c, ext)
        for _ in range(rep):
            self.ir.send(pat)
            time.sleep(delay / 1000.0)
        return a, c

    def show(self, idx, a, c):
        w = 4 if a > 0xFF else 2
        self.set_info("%d / %d\naddr=0x%0*X  cmd=0x%02X" %
                      (idx + 1, self.total, w, a, c))

    def loop(self):
        try:
            while self.running and self.idx < self.total:
                a, c = self.fire(self.idx)
                self.show(self.idx, a, c)
                self.idx += 1
        except Exception as e:
            self.set_info("Error: %s" % e)
        self.running = False

    # ---- buttons ----
    def start(self):
        if self.running:
            return
        self.refresh_total()
        if self.total == 0:
            return
        self.running = True
        threading.Thread(target=self.loop, daemon=True).start()

    def stop(self):
        self.running = False

    def reset(self):
        self.running = False
        self.idx = 0
        self.refresh_total()

    def _one(self, idx):
        self.running = False
        if 0 <= idx < self.total:
            self.idx = idx

            def work():
                a, c = self.fire(idx)
                self.show(idx, a, c)

            threading.Thread(target=work, daemon=True).start()

    def back(self):
        self._one(max(self.idx - 1, 0) if not self.running else self.idx - 1)

    def forward(self):
        self._one(min(self.idx + 1, self.total - 1))

    def resend(self):
        self._one(self.idx)

    def mark(self):
        try:
            ext, a, c = self.code_at(min(self.idx, self.total - 1))
        except Exception as e:
            self.set_info("Error: %s" % e)
            return
        line = "addr=0x%0*X cmd=0x%02X (%s)" % (
            4 if ext else 2, a, c, "NEC-ext" if ext else "NEC")
        self.found.append(line)
        self.log.text = "Found codes:\n" + "\n".join(self.found[-8:])
        try:
            with open(os.path.join(self.user_data_dir, "found_codes.txt"), "a") as f:
                f.write(line + "\n")
        except Exception:
            pass


if __name__ == "__main__":
    IRApp().run()
