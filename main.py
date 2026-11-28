from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label

try:
    from jnius import autoclass
    PythonActivity = autoclass('org.kivy.android.PythonActivity')
    Context = autoclass('android.content.Context')
    activity = PythonActivity.mActivity
    ir_service = activity.getSystemService(Context.CONSUMER_IR_SERVICE)
    IR_ERROR = ""
    if ir_service is None or not ir_service.hasIrEmitter():
        ir_service = None
        IR_ERROR = "No IR blaster found on this phone"
except Exception as e:
    ir_service = None
    IR_ERROR = "IR init failed: %s" % e

IR_FREQUENCY = 38000
INTERVAL = 0.25  # seconds between codes

# ---------------------------------------------------------------
# Address order: the most common NEC addresses first, then the rest.
# Each entry is a standard pair (addr, ~addr).
# ---------------------------------------------------------------
COMMON_ADDRS = [0x00, 0x80, 0x40, 0xC0, 0x01, 0x02, 0x04, 0x08,
                0x10, 0x20, 0x18, 0x48, 0x50, 0x7F, 0xFF]
ADDR_ORDER = COMMON_ADDRS + [a for a in range(256) if a not in COMMON_ADDRS]
CMDS_PER_ADDR = 256
TOTAL = len(ADDR_ORDER) * CMDS_PER_ADDR


def build_nec_pattern(addr_h, addr_l, cmd):
    pattern = [9000, 4500]
    for b in (addr_h, addr_l, cmd, (~cmd) & 0xFF):
        for i in range(8):  # LSB first
            pattern.append(560)
            pattern.append(1690 if (b >> i) & 1 else 560)
    pattern.append(560)  # final mark
    return pattern


def decode(pos):
    addr = ADDR_ORDER[pos // CMDS_PER_ADDR]
    cmd = pos % CMDS_PER_ADDR
    return addr, (~addr) & 0xFF, cmd


class IRScanner(App):
    def build(self):
        self.pos = -1          # index of the last code sent
        self.scanning = False
        self.event = None

        root = BoxLayout(orientation='vertical', padding=20, spacing=12)

        self.status = Label(font_size='18sp', halign='center', valign='middle')
        self.status.bind(size=lambda w, s: setattr(w, 'text_size', s))
        root.add_widget(self.status)

        self.btn_scan = Button(text="Start Scan", font_size='20sp',
                               background_color=(0.1, 0.6, 0.2, 1))
        self.btn_scan.bind(on_press=self.toggle_scan)
        root.add_widget(self.btn_scan)

        row = BoxLayout(spacing=10)
        self.btn_prev = Button(text="< Back", font_size='18sp')
        self.btn_prev.bind(on_press=lambda *_: self.step(-1))
        self.btn_next = Button(text="Forward >", font_size='18sp')
        self.btn_next.bind(on_press=lambda *_: self.step(1))
        row.add_widget(self.btn_prev)
        row.add_widget(self.btn_next)
        root.add_widget(row)

        self.btn_resend = Button(text="Resend current", font_size='18sp')
        self.btn_resend.bind(on_press=lambda *_: self.send_current())
        root.add_widget(self.btn_resend)

        self.btn_addr = Button(text="Next address >>", font_size='18sp')
        self.btn_addr.bind(on_press=self.next_address)
        root.add_widget(self.btn_addr)

        self.set_buttons(False)
        if ir_service is None:
            self.status.text = "IR unavailable\n%s" % IR_ERROR
            self.btn_scan.disabled = True
        else:
            self.status.text = ("Ready\n%d addresses x 256 commands\n"
                                "Press Start, stop when the receiver reacts"
                                % len(ADDR_ORDER))
        return root

    # ---------------- helpers ----------------
    def set_buttons(self, enabled):
        for b in (self.btn_prev, self.btn_next, self.btn_resend, self.btn_addr):
            b.disabled = not enabled or ir_service is None

    def show(self, prefix):
        ah, al, cmd = decode(self.pos)
        self.status.text = (
            "%s (%d/%d)\nAddr: 0x%02X 0x%02X\nCmd: 0x%02X"
            % (prefix, self.pos + 1, TOTAL, ah, al, cmd))

    def transmit(self):
        ah, al, cmd = decode(self.pos)
        try:
            ir_service.transmit(IR_FREQUENCY, build_nec_pattern(ah, al, cmd))
            return True
        except Exception as e:
            self.stop_scan()
            self.status.text = "Transmit error:\n%s" % e
            return False

    # ---------------- scanning ----------------
    def toggle_scan(self, *_):
        if self.scanning:
            self.stop_scan()
        else:
            self.scanning = True
            self.btn_scan.text = "STOP (receiver reacted)"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.set_buttons(False)
            self.event = Clock.schedule_interval(self.scan_tick, INTERVAL)

    def scan_tick(self, dt):
        if self.pos + 1 >= TOTAL:
            self.status.text = "Finished all codes."
            self.stop_scan()
            return
        self.pos += 1
        if self.transmit():
            self.show("Scanning")

    def stop_scan(self):
        self.scanning = False
        if self.event is not None:
            self.event.cancel()
            self.event = None
        self.btn_scan.text = "Resume Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)
        self.set_buttons(True)

    # ---------------- manual control ----------------
    def step(self, delta):
        new = self.pos + delta
        if 0 <= new < TOTAL:
            self.pos = new
            if self.transmit():
                self.show("Manual")

    def send_current(self):
        if self.pos >= 0 and self.transmit():
            self.show("Resent")

    def next_address(self, *_):
        # Jump to the first command of the next address
        nxt = ((self.pos // CMDS_PER_ADDR) + 1) * CMDS_PER_ADDR - 1
        if nxt + 1 < TOTAL:
            self.pos = nxt
            self.status.text = ("Jumped to next address.\n"
                                "Press Resume Scan to continue.")


if __name__ == '__main__':
    IRScanner().run()
