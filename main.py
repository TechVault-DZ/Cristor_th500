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

IR_FREQUENCY = 38000

def build_nec_pattern(addr_h, addr_l, cmd):
    pattern = []
    # نبضة البداية القياسية لبروتوكول NEC (مفصولة لضمان بقائها)
    pattern.append(9000)
    pattern.append(4500)
    
    # البايتات الأربعة لإشارة NEC
    for b in [addr_h, addr_l, cmd, (~cmd) & 0xFF]:
        for i in range(8):
            bit = (b >> i) & 1
            pattern.append(560)
            if bit == 1:
                pattern.append(1690)
            else:
                pattern.append(560)
                
    pattern.append(560)
    return pattern

# توليد قائمة ذكية: تجربة جميع العناوين القياسية (0x00 إلى 0xFF) مع أهم 4 أوامر في معالجات GX6605S
# ملاحظة: 0x0A و 0x12 و 0x48 و 0x00 هي أشهر أكواد Power / Menu في GX6605S
PRIORITY_COMMANDS = [0x0A, 0x12, 0x48, 0x00]
SCAN_LIST = []

# أولاً: العناوين المتناظرة القياسية (addr, ~addr) من 0x00 إلى 0xFF
for addr in range(256):
    inv_addr = (~addr) & 0xFF
    for cmd in PRIORITY_COMMANDS:
        SCAN_LIST.append((addr, inv_addr, cmd))

class GX6605Scanner(App):
    def build(self):
        self.index = 0
        self.scanning = False

        layout = BoxLayout(orientation='vertical', padding=25, spacing=15)

        self.status = Label(
            text=f"GX6605S Full Scanner Ready\nTotal: {len(SCAN_LIST)} codes",
            font_size='18sp',
            halign='center'
        )
        layout.add_widget(self.status)

        self.btn_scan = Button(
            text="Start Full Scan (0.25s)",
            font_size='20sp',
            background_color=(0.1, 0.6, 0.2, 1)
        )
        self.btn_scan.bind(on_press=self.toggle_scan)
        layout.add_widget(self.btn_scan)

        self.btn_prev = Button(
            text="Step Back (-1) & Test",
            font_size='18sp',
            disabled=True
        )
        self.btn_prev.bind(on_press=self.step_back)
        layout.add_widget(self.btn_prev)

        self.btn_next = Button(
            text="Step Forward (+1) & Test",
            font_size='18sp',
            disabled=True
        )
        self.btn_next.bind(on_press=self.step_forward)
        layout.add_widget(self.btn_next)

        return layout

    def toggle_scan(self, instance):
        if not self.scanning:
            self.scanning = True
            self.btn_scan.text = "STOP! (Screen Reacted)"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.event = Clock.schedule_interval(self.send_next, 0.25)
        else:
            self.stop_scan()

    def send_next(self, dt):
        if self.index >= len(SCAN_LIST):
            self.status.text = "Finished all 1024 codes."
            self.stop_scan()
            return

        ah, al, cmd = SCAN_LIST[self.index]
        self.status.text = (
            f"Scanning ({self.index + 1}/{len(SCAN_LIST)})\n"
            f"Addr: {hex(ah)} {hex(al)} | Cmd: {hex(cmd)}"
        )
        ir_service.transmit(IR_FREQUENCY, build_nec_pattern(ah, al, cmd))
        self.index += 1

    def stop_scan(self):
        self.scanning = False
        if hasattr(self, 'event'):
            self.event.cancel()
        self.btn_scan.text = "Resume Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)
        self.btn_prev.disabled = False
        self.btn_next.disabled = False

    def step_back(self, instance):
        if self.index > 1:
            self.index -= 1
            self.test_current()

    def step_forward(self, instance):
        if self.index < len(SCAN_LIST):
            self.index += 1
            self.test_current()

    def test_current(self):
        ah, al, cmd = SCAN_LIST[self.index - 1]
        self.status.text = (
            f"Manual Test (#{self.index}):\n"
            f"Addr: {hex(ah)} {hex(al)} | Cmd: {hex(cmd)}"
        )
        ir_service.transmit(IR_FREQUENCY, build_nec_pattern(ah, al, cmd))

if __name__ == '__main__':
    GX6605Scanner().run()
