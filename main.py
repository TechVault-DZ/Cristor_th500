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
    # نبضة البداية القياسية لبروتوكول NEC (9000 ميكروثانية تشغيل + 4500 إيقاف)
    pattern = [9000, 4500]
    
    bytes_list = [addr, (~addr) & 0xFF, cmd, (~cmd) & 0xFF]
    
    for b in bytes_list:
        bit_range = range(8) if lsb_first else range(7, -1, -1)
        for i in bit_range:
            bit = (b >> i) & 1
            pattern.append(560)
            pattern.append(1690 if bit == 1 else 560)
            
    pattern.append(560)
    return pattern

SCAN_LIST = [(a, c, True) for a, c in RAW_CODES] + [(a, c, False) for a, c in RAW_CODES]

class IRScannerApp(App):
    def build(self):
        self.index = 0
        self.scanning = False
        self.found_code = None

        layout = BoxLayout(orientation='vertical', padding=25, spacing=20)

        has_ir = bool(ir_service and ir_service.hasIrEmitter())
        status_text = "IR Emitter Detected! Ready." if has_ir else "ERROR: No IR Emitter found!"

        self.status_label = Label(text=status_text, font_size='18sp', halign='center')
        layout.add_widget(self.status_label)

        self.btn_scan = Button(text="Start Auto-Scan", font_size='20sp', background_color=(0.1, 0.6, 0.2, 1))
        self.btn_scan.bind(on_press=self.toggle_scan)
        layout.add_widget(self.btn_scan)

        self.btn_test = Button(text="Test Saved POWER Code", font_size='20sp', disabled=True)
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
            self.btn_scan.text = "STOP & SAVE"
            self.btn_scan.background_color = (0.8, 0.1, 0.1, 1)
            self.event = Clock.schedule_interval(self.send_next_code, 1.2)
        else:
            self.stop_scan()

    def send_next_code(self, dt):
        if self.index >= len(SCAN_LIST):
            self.status_label.text = "Scan finished."
            self.stop_scan()
            return

        addr, cmd, lsb = SCAN_LIST[self.index]
        self.found_code = (addr, cmd, lsb)
        mode_str = "LSB" if lsb else "MSB"
        self.status_label.text = f"Sending ({self.index + 1}/{len(SCAN_LIST)}) [{mode_str}]\nAddr: {hex(addr)} | Cmd: {hex(cmd)}"

        try:
            pattern = build_nec_pattern(addr, cmd, lsb)
            ir_service.transmit(IR_FREQUENCY, pattern)
        except Exception as e:
            self.status_label.text = f"Transmit Error:\n{str(e)}"
            self.stop_scan()
            return

        self.index += 1

    def stop_scan(self):
        self.scanning = False
        if hasattr(self, 'event'):
            self.event.cancel()
        self.btn_scan.text = "Restart Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)
        if self.found_code:
            addr, cmd, lsb = self.found_code
            self.status_label.text = f"Saved:\nAddr: {hex(addr)} | Cmd: {hex(cmd)} (LSB={lsb})"
            self.btn_test.disabled = False

    def test_saved_code(self, instance):
        if self.found_code:
            addr, cmd, lsb = self.found_code
            pattern = build_nec_pattern(addr, cmd, lsb)
            ir_service.transmit(IR_FREQUENCY, pattern)

if __name__ == '__main__':
    IRScannerApp().run()
