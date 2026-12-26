#!/usr/bin/env python3
"""DroidDesk MVP: a control panel for a real Android phone, using adb and scrcpy."""
import logging, re, shutil, sys, time
from pathlib import Path

from PySide6.QtCore import QProcess, QTimer
from PySide6.QtWidgets import *

OUT = Path.home() / "DroidDesk"
OUT.mkdir(exist_ok=True)
logging.basicConfig(filename=OUT / "droiddesk.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

STYLE = """
QWidget{background:#141226;color:#e9e7ff;font-size:14px}
QPushButton{background:#27234a;border:0;border-radius:8px;padding:9px 14px}
QPushButton:hover{background:#3b3478} QPushButton:focus{border:1px solid #8ea2ff}
QPushButton:disabled{color:#66628a}
QPushButton#primary{background:#6c4df6;font-weight:bold}
QComboBox,QPlainTextEdit{background:#1d1a36;border-radius:8px;padding:6px}
QLabel#title{font-size:26px;font-weight:bold}
"""

PRESETS = {  # max size, fps, bitrate
    "Old PC (1024p, 30 FPS)": ("1024", "30", "4M"),
    "Balanced (1280p, 60 FPS)": ("1280", "60", "8M"),
    "Sharp (1920p, 60 FPS)": ("1920", "60", "16M"),
}


class DroidDesk(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("DroidDesk")
        self.resize(640, 620)
        self.scrcpy = None
        self.wanted = None  # serial the user wants mirrored
        self.devices = {}
        self.scanning = False

        root = QVBoxLayout(self)
        title = QLabel("DroidDesk")
        title.setObjectName("title")
        root.addWidget(title)
        self.picker = QComboBox()
        self.picker.currentIndexChanged.connect(self.refresh_info)
        root.addWidget(self.picker)
        self.info = QLabel("Looking for a phone…")
        self.info.setWordWrap(True)
        root.addWidget(self.info)

        self.preset = QComboBox()
        self.preset.addItems(PRESETS)
        root.addWidget(self.preset)
        row = QHBoxLayout()
        self.fullscreen = QCheckBox("Fullscreen")
        self.audio = QCheckBox("Audio (Android 11+)")
        self.record = QCheckBox("Record session")
        for box in (self.fullscreen, self.audio, self.record):
            row.addWidget(box)
        root.addLayout(row)

        self.actions = []
        self.add_row(root, [("Connect", self.connect_phone), ("Disconnect", self.disconnect_phone)])
        self.add_row(root, [("Back", lambda: self.key(4)), ("Home", lambda: self.key(3)),
                            ("Recent apps", lambda: self.key(187))])
        self.add_row(root, [("Volume down", lambda: self.key(25)), ("Volume up", lambda: self.key(24)),
                            ("Power", lambda: self.key(26))])
        self.add_row(root, [("Screenshot", self.screenshot), ("Install APK", self.install_apk),
                            ("Send file", self.send_file)])
        self.add_row(root, [("Gaming mode", self.gaming_mode)])
        self.add_row(root, [("Connect by Wi-Fi", self.wifi)])
        self.actions[0].setObjectName("primary")

        self.log = QPlainTextEdit(readOnly=True)
        self.log.setMaximumBlockCount(500)
        root.addWidget(self.log)

        missing = [t for t in ("adb", "scrcpy") if not shutil.which(t)]
        if missing:
            self.info.setText(f"Missing: {', '.join(missing)}. Run install.sh, then restart.")
            for b in self.actions:
                b.setEnabled(False)
            return
        self.timer = QTimer(self, interval=2000)
        self.timer.timeout.connect(self.scan)
        self.timer.start()
        self.scan()

    def add_row(self, root, items):
        row = QHBoxLayout()
        for text, slot in items:
            button = QPushButton(text)
            button.clicked.connect(lambda _=False, f=slot: f())
            row.addWidget(button)
            self.actions.append(button)
        root.addLayout(row)

    def say(self, text):
        logging.info(text)
        self.log.appendPlainText(text)

    def run(self, args, done=None, outfile=None):
        """Run adb without blocking the interface."""
        proc = QProcess(self)
        if outfile:
            proc.setStandardOutputFile(str(outfile))

        def finished(code, _status):
            out = "" if outfile else bytes(proc.readAllStandardOutput()).decode(errors="replace")
            err = bytes(proc.readAllStandardError()).decode(errors="replace")
            if done:
                done(code, out + err)
            proc.deleteLater()

        proc.finished.connect(finished)
        proc.start("adb", args)

    def serial(self):
        s = self.picker.currentData()
        return s if self.devices.get(s) == "device" else None

    def scan(self):
        if not self.scanning:
            self.scanning = True
            self.run(["devices"], self.got_devices)

    def got_devices(self, code, out):
        self.scanning = False
        found = dict(re.findall(r"^(\S+)\t(.+?)\s*$", out, re.M))
        if found != self.devices:
            old = self.picker.currentData()
            self.devices = found
            self.picker.blockSignals(True)
            self.picker.clear()
            for s, state in found.items():
                self.picker.addItem(f"{s} ({state})", s)
            self.picker.setCurrentIndex(max(0, self.picker.findData(old)))
            self.picker.blockSignals(False)
        self.refresh_info()
        if self.wanted and not self.scrcpy and found.get(self.wanted) == "device":
            self.say("Phone is back. Reconnecting…")
            self.start_scrcpy(self.wanted)

    def refresh_info(self):
        state = self.devices.get(self.picker.currentData())
        if state is None:
            self.info.setText("No phone found. Use Connect by Wi-Fi, or plug it in with a data cable. On the phone, tap "
                              "Build number 7 times in About phone, then turn on USB debugging "
                              "in Developer options.")
        elif state == "unauthorized":
            self.info.setText("Unlock your phone and tap Allow on the USB debugging prompt.")
        elif state != "device":
            self.info.setText(f"Phone state: {state}. Unplug the cable and plug it in again.")
        else:
            s = self.picker.currentData()
            cmd = ("getprop ro.product.manufacturer; getprop ro.product.model; "
                   "getprop ro.build.version.release; dumpsys battery")

            def show(code, out):
                lines = out.splitlines()
                if code or len(lines) < 3 or s != self.picker.currentData():
                    return
                level = re.search(r"level: (\d+)", out)
                temp = re.search(r"temperature: (\d+)", out)
                self.info.setText(
                    f"{lines[0]} {lines[1]}, Android {lines[2]}\n"
                    f"Battery {level[1] if level else '?'}%, "
                    f"battery temperature {int(temp[1]) / 10 if temp else '?'} °C")

            self.run(["-s", s, "shell", cmd], show)

    def connect_phone(self):
        s = self.serial()
        if not s:
            return self.say("No authorised phone selected.")
        if self.scrcpy:
            return self.say("Already mirroring. Disconnect first.")
        self.wanted = s
        self.start_scrcpy(s)

    def start_scrcpy(self, s):
        size, fps, rate = PRESETS[self.preset.currentText()]
        args = ["-s", s, "--max-size", size, "--max-fps", fps, "--video-bit-rate", rate,
                "--stay-awake", "--window-title", "DroidDesk phone screen"]
        if self.fullscreen.isChecked():
            args.append("--fullscreen")
        if not self.audio.isChecked():
            args.append("--no-audio")
        if self.record.isChecked():
            args += ["--record", str(OUT / f"recording-{time.strftime('%Y%m%d-%H%M%S')}.mkv")]
        proc = self.scrcpy = QProcess(self)
        proc.setProcessChannelMode(QProcess.MergedChannels)
        proc.readyReadStandardOutput.connect(
            lambda: self.say(bytes(proc.readAllStandardOutput()).decode(errors="replace").strip()))
        proc.finished.connect(self.scrcpy_ended)
        proc.start("scrcpy", args)

    def scrcpy_ended(self, code, _status):
        self.scrcpy.deleteLater()
        self.scrcpy = None
        if code != 2:  # scrcpy uses 2 for "device disconnected"
            self.wanted = None
        self.say(f"Mirroring stopped (code {code}).")

    def disconnect_phone(self):
        self.wanted = None
        if self.scrcpy:
            self.scrcpy.terminate()

    def key(self, code):
        if s := self.serial():
            self.run(["-s", s, "shell", "input", "keyevent", str(code)])

    def screenshot(self):
        if s := self.serial():
            path = OUT / f"screenshot-{time.strftime('%Y%m%d-%H%M%S')}.png"
            self.run(["-s", s, "exec-out", "screencap", "-p"],
                     lambda c, o: self.say(f"Saved {path}" if c == 0 else o), outfile=path)

    def install_apk(self):
        s = self.serial()
        if not s:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Choose an APK", "", "APK (*.apk)")
        if path and QMessageBox.question(self, "Install APK", f"Install {Path(path).name} on {s}?") \
                == QMessageBox.Yes:
            self.say("Installing…")
            self.run(["-s", s, "install", "-r", path], lambda c, o: self.say(o.strip()))

    def send_file(self):
        s = self.serial()
        if not s:
            return
        path, _ = QFileDialog.getOpenFileName(self, "Send to the phone's Download folder")
        if path:
            self.run(["-s", s, "push", path, "/sdcard/Download/"], lambda c, o: self.say(o.strip()))

    def ask(self, title, label, text=""):
        value, ok = QInputDialog.getText(self, title, label, text=text)
        return value.strip() if ok else ""

    def wifi(self):
        """Android 11+ wireless debugging. No cable needed."""
        last = OUT / "wifi.txt"
        if QMessageBox.question(self, "Wi-Fi", "Pair first? Choose Yes the first time.") \
                == QMessageBox.Yes:
            addr = self.ask("Pair", "On the phone: Wireless debugging > Pair device with "
                            "pairing code.\nIP address and port shown in that popup:")
            code = self.ask("Pair", "Six-digit pairing code:") if addr else ""
            if not code:
                return
            self.run(["pair", addr, code], lambda c, o: self.wifi_connect(last, o))
        else:
            self.wifi_connect(last)

    def wifi_connect(self, last, result=""):
        if result:
            self.say(result.strip())
            if "Successfully" not in result:
                return
        addr = self.ask("Connect", "IP address and port on the main Wireless debugging "
                        "screen\n(the port differs from the pairing one):",
                        last.read_text() if last.exists() else "")
        if addr:
            last.write_text(addr)
            self.run(["connect", addr], lambda c, o: self.say(o.strip()))

    def gaming_mode(self):
        s = self.serial()
        if not s:
            return self.say("No authorised phone selected.")
        try:
            from gaming import GamingDialog
        except ImportError:
            return self.say("Install python-evdev first (run install.sh again).")
        self.games = GamingDialog(s, self.say, self)
        self.games.show()

    def closeEvent(self, event):
        if hasattr(self, "games"):
            self.games.stop()
        self.disconnect_phone()
        if self.scrcpy:
            self.scrcpy.waitForFinished(3000)
        event.accept()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setStyleSheet(STYLE)
    window = DroidDesk()
    window.show()
    sys.exit(app.exec())
