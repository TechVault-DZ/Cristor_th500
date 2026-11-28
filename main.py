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

# أشهر عناوين وأوامر زر التشغيل لأجهزة الاستقبال (GX / Sunplus / Ali / Geant / Starsat)
RAW_CODES = [
    (0x00, 0x12), (0x00, 0x00), (0x00, 0x48), (0x00, 0x0A), (0x00, 0x1F),
    (0x01, 0x48), (0x01, 0x12), (0x01, 0x00), (0x01, 0x80), (0x01, 0x1B),
    (0x80, 0x12), (0x80, 0x00), (0x80, 0x80), (0x80, 0x48), (0x80, 0x0A),
    (0x02, 0x48), (0x02, 0x00), (0x02, 0x12), (0x02, 0x80), (0x02, 0x10),
    (0x04, 0x00), (0x04, 0x12), (0x04, 0x48), (0x08, 0x00), (0x08, 0x12),
    (0x10, 0x00), (0x20, 0x10), (0x20, 0x00), (0x40, 0x12), (0x40, 0x00),
    (0x55, 0x00), (0xAA, 0x00), (0xFF, 0x00), (0xFF, 0x12), (0xF7, 0x12),
    (0xEF, 0x00), (0xDF, 0x10), (0xBF, 0x12), (0x7F, 0x12), (0x00, 0x55),
]

def build_nec_pattern(addr, cmd, lsb_first=True):
    """
    توليد إشارة NEC صحيحة مع نبضة البداية [9000, 4500]
    """
    pattern = [9000, 4500]  # نبضة البداية الأساسية التي بدونها لا يعمل الريموت
    
    # تكوين الـ 4 بايتات القياسية لبروتوكول NEC (العنوان، معكوس العنوان، الأمر، معكوس الأمر)
    bytes_list = [addr, (~addr) & 0xFF, cmd, (~cmd) & 0xFF]
    
    for b in bytes_list:
        bit_range = range(8) if lsb_first else range(7, -1, -1)
        for i in bit_range:
            bit = (b >> i) & 1
            pattern.append(560)
            pattern.append(1690 if bit == 1 else 560)
            
    pattern.append(560)  # نبضة النهاية
    return pattern

# توليد قائمة الفحص الكاملة (LSB ثم MSB)
SCAN_LIST = []
for a, c in RAW_CODES:
    SCAN_LIST.append((a, c, True))   # NEC قياسي (LSB)
for a, c in RAW_CODES:
    SCAN_LIST.append((a, c, False))  # NEC معكوس (MSB)

class IRScannerApp(App):
    def build(self):
        self.index = 0
        self.scanning = False
        self.found_code = None

        layout = BoxLayout(orientation='vertical', padding=25, spacing=20)

        has_ir = ir_service and ir_service.hasIrEmitter()
        status_text = "IR Ready (Fixed Header)! Point at Cristor TH500" if has_ir else "Error: No IR Emitter"

        self.status_label = Label(
            text=status_text,
            font_size='18sp',
            halign='center'
        )
        layout.add_widget(self.status_label)

        self.btn_scan = Button(
            text="Start Auto-Scan (80 Codes)",
            font_size='20sp',
            background_color=(0.1, 0.6, 0.2, 1)
        )
        self.btn_scan.bind(on_press=self.toggle_scan)
        layout.add_widget(self.btn_scan)

        self.btn_test = Button(
            text="Test Saved POWER Code",
            font_size='20sp',
            disabled=True
        )
        self.btn_test.bind(on_press=self.test_saved_code)
        layout.add_widget(self.btn_test)

        return layout

    def toggle_scan(self, instance):
        if not ir_service or not ir_service.hasIrEmitter():
            self.status_label.text = "Error: IR Blaster not available"
            return

        if not self.scanning:
            self.scanning = True
            self.index = 0
            self.btn_scan.text = "STOP & SAVE (Press when TV reacts!)"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.event = Clock.schedule_interval(self.send_next_code, 1.2)
        else:
            self.stop_scan()

    def send_next_code(self, dt):
        if self.index >= len(SCAN_LIST):
            self.status_label.text = "Scan finished. No match found."
            self.stop_scan()
            return

        addr, cmd, lsb = SCAN_LIST[self.index]
        self.found_code = (addr, cmd, lsb)
        mode_str = "LSB" if lsb else "MSB"
        self.status_label.text = (
            f"Testing ({self.index + 1}/{len(SCAN_LIST)}) [{mode_str}]\n"
            f"Addr: {hex(addr)} | Cmd: {hex(cmd)}"
        )

        pattern = build_nec_pattern(addr, cmd, lsb)
        ir_service.transmit(IR_FREQUENCY, pattern)
        self.index += 1

    def stop_scan(self):
        self.scanning = False
        if hasattr(self, 'event'):
            self.event.cancel()
        self.btn_scan.text = "Restart Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)
        if self.found_code:
            addr, cmd, lsb = self.found_code
            mode_str = "LSB" if lsb else "MSB"
            self.status_label.text = f"Saved [{mode_str}]:\nAddr: {hex(addr)} | Cmd: {hex(cmd)}"
            self.btn_test.disabled = False

    def test_saved_code(self, instance):
        if self.found_code:
            addr, cmd, lsb = self.found_code
            pattern = build_nec_pattern(addr, cmd, lsb)
            ir_service.transmit(IR_FREQUENCY, pattern)

if __name__ == '__main__':
    IRScannerApp().run()
