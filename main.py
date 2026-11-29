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
    pattern.append(9000)
    pattern.append(4500)
    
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

# إعادة توليد نفس القائمة السابقة وحصر الجزء بين 590 و 760 فقط!
PRIORITY_COMMANDS = [0x0A, 0x12, 0x48, 0x00]
FULL_LIST = []
for addr in range(256):
    inv_addr = (~addr) & 0xFF
    for cmd in PRIORITY_COMMANDS:
        FULL_LIST.append((addr, inv_addr, cmd, len(FULL_LIST) + 1))

# أخذ الشريحة المستهدفة فقط (من 590 إلى 760)
TARGET_LIST = FULL_LIST[589:760]

class FocusedScanner(App):
    def build(self):
        self.index = 0
        self.scanning = False

        layout = BoxLayout(orientation='vertical', padding=25, spacing=15)

        self.status = Label(
            text="Focused Scan (590 to 760)\nSlow & Accurate Mode (0.8s)",
            font_size='18sp',
            halign='center'
        )
        layout.add_widget(self.status)

        self.btn_scan = Button(
            text="Start Focused Scan",
            font_size='20sp',
            background_color=(0.1, 0.6, 0.2, 1)
        )
        self.btn_scan.bind(on_press=self.toggle_scan)
        layout.add_widget(self.btn_scan)

        self.btn_prev = Button(
            text="Step Back (-1) & Test",
            font_size='18sp'
        )
        self.btn_prev.bind(on_press=self.step_back)
        layout.add_widget(self.btn_prev)

        self.btn_repeat = Button(
            text="Repeat Current Code",
            font_size='18sp',
            background_color=(0.2, 0.4, 0.8, 1)
        )
        self.btn_repeat.bind(on_press=self.repeat_current)
        layout.add_widget(self.btn_repeat)

        self.btn_next = Button(
            text="Step Forward (+1) & Test",
            font_size='18sp'
        )
        self.btn_next.bind(on_press=self.step_forward)
        layout.add_widget(self.btn_next)

        return layout

    def toggle_scan(self, instance):
        if not self.scanning:
            self.scanning = True
            self.btn_scan.text = "STOP! (Volume Changed)"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.event = Clock.schedule_interval(self.send_next, 0.8)
        else:
            self.stop_scan()

    def send_next(self, dt):
        if self.index >= len(TARGET_LIST):
            self.status.text = "Finished target range (590-760)."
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
        ah, al, cmd, orig_num = TARGET_LIST[idx]
        self.status.text = (
            f"Original Code #{orig_num}\n"
            f"Addr: {hex(ah)} {hex(al)} | Cmd: {hex(cmd)}"
        )
        ir_service.transmit(IR_FREQUENCY, build_nec_pattern(ah, al, cmd))

    def step_back(self, instance):
        self.stop_scan()
        if self.index > 1:
            self.index -= 1
            self.test_index(self.index - 1)

    def step_forward(self, instance):
        self.stop_scan()
        if self.index < len(TARGET_LIST):
            self.test_index(self.index)
            self.index += 1

    def repeat_current(self, instance):
        self.stop_scan()
        if self.index > 0:
            self.test_index(self.index - 1)

if __name__ == '__main__':
    FocusedScanner().run()
