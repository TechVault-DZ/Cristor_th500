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

COMMON_POWER_CODES = [
    (0x00FF, 0x12ED), (0x00FF, 0x00FF), (0x00FF, 0x48B7), (0x00FF, 0xA25D),
    (0x01FE, 0x48B7), (0x01FE, 0x12ED), (0x01FE, 0x00FF), (0x01FE, 0x807F),
    (0x807F, 0x12ED), (0x807F, 0x00FF), (0x807F, 0x807F), (0x807F, 0x48B7),
    (0x02FD, 0x48B7), (0x02FD, 0x00FF), (0x02FD, 0x12ED), (0x02FD, 0x807F),
    (0x04FB, 0x00FF), (0x04FB, 0x12ED), (0x04FB, 0x48B7), (0x08F7, 0x00FF),
    (0x10EF, 0x00FF), (0x20DF, 0x10EF), (0x20DF, 0x00FF), (0x40BF, 0x12ED),
    (0x40BF, 0x00FF), (0x40BF, 0x48B7), (0x55AA, 0x00FF), (0xAA55, 0x00FF),
    (0xFF00, 0x00FF), (0xFF00, 0x12ED), (0xFF00, 0x48B7), (0xF708, 0x12ED),
    (0xEF10, 0x00FF), (0xDF20, 0x10EF), (0xBF40, 0x12ED), (0x7F80, 0x12ED),
    (0x00BF, 0x00FF), (0x00BF, 0x12ED), (0x00DF, 0x00FF), (0x00EF, 0x12ED),
    (0x017E, 0x00FF), (0x03FC, 0x00FF), (0x07F8, 0x00FF), (0x0FF0, 0x00FF),
    (0x1FE0, 0x00FF), (0x3FC0, 0x00FF), (0x7F80, 0x00FF), (0xFE01, 0x00FF),
]

def nec_hex_to_pattern(address_hex, command_hex):
    pattern = [9000, 4500]
    full_code = (address_hex << 16) | command_hex
    for i in range(31, -1, -1):
        bit = (full_code >> i) & 1
        pattern.append(560)
        pattern.append(1690 if bit == 1 else 560)
    pattern.append(560)
    return pattern

class IRScannerApp(App):
    def build(self):
        self.index = 0
        self.scanning = False
        self.found_code = None

        layout = BoxLayout(orientation='vertical', padding=25, spacing=20)

        has_ir = ir_service and ir_service.hasIrEmitter()
        status_text = "IR Ready! Point at Cristor TH500" if has_ir else "Error: No IR Emitter"

        self.status_label = Label(
            text=status_text,
            font_size='18sp',
            halign='center'
        )
        layout.add_widget(self.status_label)

        self.btn_scan = Button(
            text="Start Auto-Scan",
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
            self.event = Clock.schedule_interval(self.send_next_code, 1.5)
        else:
            self.stop_scan()

    def send_next_code(self, dt):
        if self.index >= len(COMMON_POWER_CODES):
            self.status_label.text = "Scan finished. No match found."
            self.stop_scan()
            return

        addr, cmd = COMMON_POWER_CODES[self.index]
        self.found_code = (addr, cmd)
        self.status_label.text = (
            f"Testing ({self.index + 1}/{len(COMMON_POWER_CODES)})\n"
            f"Address: {hex(addr)} | Command: {hex(cmd)}"
        )

        pattern = nec_hex_to_pattern(addr, cmd)
        ir_service.transmit(IR_FREQUENCY, pattern)
        self.index += 1

    def stop_scan(self):
        self.scanning = False
        if hasattr(self, 'event'):
            self.event.cancel()
        self.btn_scan.text = "Restart Scan"
        self.btn_scan.background_color = (0.1, 0.6, 0.2, 1)
        if self.found_code:
            addr, cmd = self.found_code
            self.status_label.text = f"Saved Code:\nAddress: {hex(addr)} | Command: {hex(cmd)}"
            self.btn_test.disabled = False

    def test_saved_code(self, instance):
        if self.found_code:
            addr, cmd = self.found_code
            pattern = nec_hex_to_pattern(addr, cmd)
            ir_service.transmit(IR_FREQUENCY, pattern)

if __name__ == '__main__':
    IRScannerApp().run()
