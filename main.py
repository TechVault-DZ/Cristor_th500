from kivy.app import App
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.clock import Clock
from jnius import autoclass

PythonActivity = autoclass('org.kivy.android.PythonActivity')
Context = autoclass('android.content.Context')
activity = PythonActivity.mActivity
ir_service = activity.getSystemService(Context.CONSUMER_IR_SERVICE)

def build_nec(addr_h, addr_l, cmd, msb=False):
    pattern = [9000, 4500]
    for b in [addr_h, addr_l, cmd, (~cmd) & 0xFF]:
        bits = range(7, -1, -1) if msb else range(8)
        for i in bits:
            bit = (b >> i) & 1
            pattern.append(560)
            pattern.append(1690 if bit == 1 else 560)
    pattern.append(560)
    return pattern

def build_rc5(addr, cmd):
    # بروتوكول Philips RC5 (36kHz) المستخدم في بعض موديلات Cristor / Atlas
    # 14 بت: 2 Start + 1 Toggle + 5 Address + 6 Command
    bits = [1, 1, 0]
    for i in range(4, -1, -1):
        bits.append((addr >> i) & 1)
    for i in range(5, -1, -1):
        bits.append((cmd >> i) & 1)
    
    # تحويل Manchester Encoding إلى نبضات (889 ميكروثانية)
    raw = []
    for b in bits:
        if b == 1:
            raw.extend([0, 1]) # Low then High
        else:
            raw.extend([1, 0]) # High then Low
            
    # دمج النبضات المتشابهة المتجاورة
    pattern = []
    if raw[0] == 0:
        raw = raw[1:]
    curr = raw[0]
    dur = 889
    for val in raw[1:]:
        if val == curr:
            dur += 889
        else:
            pattern.append(dur)
            curr = val
            dur = 889
    pattern.append(dur)
    return pattern

# بناء قائمة الفحص الذكية (GX6605S MSB + LSB + RC5)
SCAN_LIST = []

GX_ADDRS = [
    (0x00, 0xFF), (0x01, 0xFE), (0x80, 0x7F), (0x02, 0xFD),
    (0x04, 0xFB), (0x08, 0xF7), (0x10, 0xEF), (0x20, 0xDF),
    (0x40, 0xBF), (0x00, 0xBF), (0x00, 0xDF), (0x00, 0xEF),
    (0x55, 0xAA), (0xAA, 0x55), (0xFF, 0x00), (0x7F, 0x80)
]
GX_CMDS = [0x0A, 0x12, 0x48, 0x00, 0x1F, 0x55, 0x1B, 0x10, 0x01, 0x02, 0x04, 0x08]

# 1. NEC MSB First (مهم جداً لمعالجات GX و Ali)
for ah, al in GX_ADDRS:
    for c in GX_CMDS:
        SCAN_LIST.append(("NEC-MSB", 38000, build_nec(ah, al, c, msb=True), f"{hex(ah)} {hex(al)} | {hex(c)}"))

# 2. NEC LSB First
for ah, al in GX_ADDRS:
    for c in GX_CMDS:
        SCAN_LIST.append(("NEC-LSB", 38000, build_nec(ah, al, c, msb=False), f"{hex(ah)} {hex(al)} | {hex(c)}"))

# 3. RC5 Protocol (36kHz)
for addr in range(32):
    for cmd in [0x0C, 0x0D, 0x10, 0x11, 0x20, 0x21, 0x00, 0x01]:
        SCAN_LIST.append(("RC5", 36000, build_rc5(addr, cmd), f"Addr:{addr} Cmd:{cmd}"))

class MultiProtocolScanner(App):
    def build(self):
        self.index = 0
        self.scanning = False

        layout = BoxLayout(orientation='vertical', padding=25, spacing=15)
        self.status = Label(text=f"Multi-Protocol Scanner Ready\nTotal: {len(SCAN_LIST)} codes", font_size='18sp', halign='center')
        layout.add_widget(self.status)

        self.btn_scan = Button(text="Start Scan (0.35s)", font_size='20sp', background_color=(0.1, 0.6, 0.2, 1))
        self.btn_scan.bind(on_press=self.toggle_scan)
        layout.add_widget(self.btn_scan)

        self.btn_prev = Button(text="Step Back (-1) & Test", font_size='18sp')
        self.btn_prev.bind(on_press=self.step_back)
        layout.add_widget(self.btn_prev)

        self.btn_repeat = Button(text="Repeat Current", font_size='18sp', background_color=(0.2, 0.4, 0.8, 1))
        self.btn_repeat.bind(on_press=self.repeat_current)
        layout.add_widget(self.btn_repeat)

        return layout

    def toggle_scan(self, instance):
        if not self.scanning:
            self.scanning = True
            self.btn_scan.text = "STOP! (Receiver Reacted)"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.event = Clock.schedule_interval(self.send_next, 0.35)
        else:
            self.stop_scan()

    def send_next(self, dt):
        if self.index >= len(SCAN_LIST):
            self.status.text = "Finished all protocols."
            self.stop_scan()
            return
        self.test_index(self.index)
        self.index += 1

    def stop_scan(self):
        self.scanning = False
        if hasattr(self, 'event'):
            self.event.cancel()
        self.btn_scan.text = "Resume Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)

    def test_index(self, idx):
        proto, freq, pattern, desc = SCAN_LIST[idx]
        self.status.text = f"#{idx + 1}/{len(SCAN_LIST)} [{proto}]\n{desc}"
        ir_service.transmit(freq, pattern)

    def step_back(self, instance):
        self.stop_scan()
        if self.index > 1:
            self.index -= 1
            self.test_index(self.index - 1)

    def repeat_current(self, instance):
        self.stop_scan()
        if self.index > 0:
            self.test_index(self.index - 1)

if __name__ == '__main__':
    MultiProtocolScanner().run()
