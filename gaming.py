"""Gaming mode: keyboard and mouse to multi-touch, through a control-only scrcpy server."""
import json, random, re, socket, struct, subprocess, time
from pathlib import Path

import evdev
from evdev import ecodes as e
from PySide6.QtCore import Qt, QSocketNotifier
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor
from PySide6.QtWidgets import *

PROFILES = Path.home() / "DroidDesk" / "profiles"
DOWN, UP, MOVE = 0, 1, 2
WASD = {e.KEY_W: (0, -1), e.KEY_A: (-1, 0), e.KEY_S: (0, 1), e.KEY_D: (1, 0)}
MOUSE = {Qt.LeftButton: e.BTN_LEFT, Qt.RightButton: e.BTN_RIGHT, Qt.MiddleButton: e.BTN_MIDDLE,
         Qt.BackButton: e.BTN_SIDE, Qt.ForwardButton: e.BTN_EXTRA}


def adb(serial, *args):
    return subprocess.run(["adb", "-s", serial, *args], capture_output=True,
                          timeout=10, check=True).stdout


class Engine:
    def __init__(self, serial, profile, say):
        self.serial, self.profile, self.say = serial, profile, say
        self.grabbed, self.fingers, self.held, self.notifiers = False, {}, set(), []
        self.devices = []
        for path in evdev.list_devices():
            dev = evdev.InputDevice(path)
            caps = dev.capabilities()
            keys = caps.get(e.EV_KEY, [])
            if e.KEY_W in keys or (e.BTN_LEFT in keys and e.EV_REL in caps):
                self.devices.append(dev)
        if not self.devices:
            raise RuntimeError("Cannot read keyboard or mouse. Add yourself to the input group "
                               "(see README), then log out and in.")
        self.start_server()
        for dev in self.devices:
            n = QSocketNotifier(dev.fd, QSocketNotifier.Read)
            n.activated.connect(lambda *_, d=dev: self.read(d))
            self.notifiers.append(n)

    def start_server(self):
        jar = next(p for p in ("/usr/share/scrcpy/scrcpy-server",
                               "/usr/local/share/scrcpy/scrcpy-server") if Path(p).exists())
        version = subprocess.check_output(["scrcpy", "--version"], text=True).split()[1]
        scid = f"{random.randrange(1, 2**31):08x}"
        adb(self.serial, "push", jar, "/data/local/tmp/droiddesk-server.jar")
        self.port = adb(self.serial, "forward", "tcp:0",
                        f"localabstract:scrcpy_{scid}").decode().strip()
        self.server = subprocess.Popen(
            ["adb", "-s", self.serial, "shell",
             "CLASSPATH=/data/local/tmp/droiddesk-server.jar", "app_process", "/",
             "com.genymobile.scrcpy.Server", version, f"scid={scid}", "tunnel_forward=true",
             "video=false", "audio=false", "control=true", "clipboard_autosync=false"],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(30):
            time.sleep(0.1)
            self.sock = socket.create_connection(("127.0.0.1", int(self.port)), timeout=2)
            if self.sock.recv(1):  # dummy byte: the server is listening
                return
            self.sock.close()
        self.stop_server()
        raise RuntimeError("The touch server did not start on the phone.")

    def touch(self, pointer, action, x, y):
        w, h = self.size
        x, y = int(min(max(x, 0), w - 1)), int(min(max(y, 0), h - 1))
        self.sock.sendall(struct.pack(">BBQiiHHHII", 2, action, pointer, x, y, w, h,
                                      0 if action == UP else 0xFFFF, 0, 0))

    def press(self, pointer, x, y):
        self.touch(pointer, MOVE if pointer in self.fingers else DOWN, x, y)
        self.fingers[pointer] = (x, y)

    def lift(self, pointer):
        if pointer in self.fingers:
            self.touch(pointer, UP, *self.fingers.pop(pointer))

    def point(self, pos):
        return pos[0] * self.size[0], pos[1] * self.size[1]

    def toggle(self):
        if self.grabbed:
            for p in list(self.fingers):
                self.lift(p)
            self.held.clear()
            for d in self.devices:
                d.ungrab()
        else:
            out = adb(self.serial, "shell", "dumpsys", "window", "displays").decode()
            self.size = tuple(map(int, re.search(r"cur=(\d+)x(\d+)", out).groups()))
            for d in self.devices:
                d.grab()
        self.grabbed = not self.grabbed
        self.say("Game controls ON (F12 to release)" if self.grabbed else "Game controls off")

    def read(self, dev):
        try:
            dx = dy = 0
            for ev in dev.read():
                if ev.type == e.EV_KEY and ev.code == e.KEY_F12:
                    if ev.value == 0:
                        self.toggle()
                elif self.grabbed and ev.type == e.EV_KEY and ev.value != 2:
                    self.key(ev.code, ev.value == 1)
                elif self.grabbed and ev.type == e.EV_REL:
                    dx += ev.value if ev.code == e.REL_X else 0
                    dy += ev.value if ev.code == e.REL_Y else 0
            if dx or dy:
                self.aim(dx, dy)
        except Exception as error:
            self.say(f"Gaming mode stopped: {error}")
            self.close()

    def key(self, code, down):
        joy = self.profile.get("joystick")
        if joy and code in WASD:
            self.held.add(code) if down else self.held.discard(code)
            if not self.held:
                return self.lift(1)
            x, y = self.point(joy)
            if 1 not in self.fingers:
                self.press(1, x, y)
            radius = self.size[1] * 0.14
            self.press(1, x + radius * sum(WASD[k][0] for k in self.held),
                       y + radius * sum(WASD[k][1] for k in self.held))
        for i, (button, *pos) in enumerate(self.profile.get("buttons", [])[:8]):
            if button == code:
                self.press(10 + i, *self.point(pos)) if down else self.lift(10 + i)

    def aim(self, dx, dy):
        if "aim" not in self.profile:
            return
        cx, cy = self.point(self.profile["aim"])
        if 2 not in self.fingers:
            self.press(2, cx, cy)
        x, y = self.fingers[2]
        s = self.profile.get("sensitivity", 1.0)
        x, y = x + dx * s, y + dy * s
        # Finger travelled too far: lift it and start again from the middle.
        if abs(x - cx) > self.size[0] * 0.2 or abs(y - cy) > self.size[1] * 0.3:
            self.lift(2)
            self.press(2, cx, cy)
            x, y = cx + dx * s, cy + dy * s
        self.press(2, x, y)

    def stop_server(self):
        self.server.terminate()
        subprocess.run(["adb", "-s", self.serial, "forward", "--remove", f"tcp:{self.port}"])

    def close(self):
        for n in self.notifiers:
            n.setEnabled(False)
        try:
            if self.grabbed:
                self.toggle()
        except Exception:
            pass
        for d in self.devices:
            d.close()  # also releases any grab
        self.devices, self.notifiers, self.grabbed = [], [], False
        self.sock.close()
        self.stop_server()


class Canvas(QLabel):
    """Screenshot of the game; click to place controls."""
    def __init__(self, owner):
        super().__init__()
        self.owner, self.waiting = owner, None
        self.setFocusPolicy(Qt.StrongFocus)

    def mousePressEvent(self, ev):
        if self.waiting:
            return self.bind(MOUSE.get(ev.button()))
        pos = [ev.position().x() / self.width(), ev.position().y() / self.height()]
        kind = self.owner.tool.currentIndex()
        if kind == 2:
            self.waiting = pos
            self.owner.hint.setText("Now press the key or mouse button for this spot.")
            self.setFocus()
        else:
            self.owner.profile["joystick" if kind == 0 else "aim"] = pos
            self.update()

    def keyPressEvent(self, ev):
        if self.waiting:
            self.bind(ev.nativeScanCode() - 8)  # Linux scancode to evdev code

    def bind(self, code):
        if code and code != e.KEY_F12:
            self.owner.profile.setdefault("buttons", []).append([code, *self.waiting])
            self.waiting = None
            self.owner.hint.setText("Added. Click another spot, then Save.")
            self.update()

    def paintEvent(self, ev):
        super().paintEvent(ev)
        p, prof = QPainter(self), self.owner.profile
        p.setPen(QPen(QColor("#4de1ff"), 2))
        marks = [(prof.get("joystick"), "WASD"), (prof.get("aim"), "AIM")]
        for code, *pos in prof.get("buttons", []):
            name = e.BTN.get(code) or e.KEY.get(code, code)
            name = name[0] if isinstance(name, (list, tuple)) else str(name)
            marks.append((pos, name.split("_", 1)[-1]))
        for pos, text in marks:
            if pos:
                x, y = int(pos[0] * self.width()), int(pos[1] * self.height())
                p.drawEllipse(x - 24, y - 24, 48, 48)
                p.drawText(x - 24, y - 24, 48, 48, Qt.AlignCenter, text)


class GamingDialog(QDialog):
    def __init__(self, serial, say, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Gaming mode")
        self.serial, self.say, self.engine, self.profile = serial, say, None, {}
        PROFILES.mkdir(parents=True, exist_ok=True)
        root = QVBoxLayout(self)
        top = QHBoxLayout()
        self.name = QComboBox(editable=True)
        self.name.addItems(sorted(p.stem for p in PROFILES.glob("*.json")) or ["my-game"])
        self.name.currentTextChanged.connect(self.load)
        self.tool = QComboBox()
        self.tool.addItems(["Place WASD stick", "Place aim area", "Place button"])
        self.sens = QDoubleSpinBox(minimum=0.1, maximum=5, singleStep=0.1, value=1,
                                   prefix="Sensitivity ")
        for widget in (self.name, self.tool, self.sens):
            top.addWidget(widget)
        for text, slot in (("New screenshot", self.shot), ("Clear", self.clear),
                           ("Save", self.save), ("Start", self.start), ("Stop", self.stop)):
            b = QPushButton(text, autoDefault=False)
            b.clicked.connect(lambda _=False, f=slot: f())
            top.addWidget(b)
        root.addLayout(top)
        self.hint = QLabel("Open your game on the phone, press New screenshot, place controls, "
                           "Save, Start. F12 turns controls on and off.")
        root.addWidget(self.hint)
        self.canvas = Canvas(self)
        root.addWidget(self.canvas, alignment=Qt.AlignCenter)
        self.load(self.name.currentText())
        self.finished.connect(lambda _: self.stop())

    def path(self):
        return PROFILES / (re.sub(r"[^\w -]", "_", self.name.currentText()) + ".json")

    def load(self, _):
        try:
            self.profile = json.loads(self.path().read_text())
        except (OSError, ValueError):
            self.profile = {}
        self.sens.setValue(self.profile.get("sensitivity", 1.0))
        self.canvas.update()

    def save(self):
        self.profile["sensitivity"] = self.sens.value()
        self.path().write_text(json.dumps(self.profile))
        self.hint.setText("Saved.")

    def clear(self):
        self.profile, self.canvas.waiting = {}, None
        self.canvas.update()

    def shot(self):
        try:
            pix = QPixmap()
            pix.loadFromData(adb(self.serial, "exec-out", "screencap", "-p"))
            pix = pix.scaled(1100, 600, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.canvas.setPixmap(pix)
            self.canvas.setFixedSize(pix.size())
            self.adjustSize()
        except Exception as error:
            self.hint.setText(f"Screenshot failed: {error}")

    def start(self):
        self.stop()
        self.profile["sensitivity"] = self.sens.value()
        try:
            self.engine = Engine(self.serial, self.profile, self.say)
            self.hint.setText("Ready. Click Connect in the main window if the phone screen "
                              "is not open, then press F12.")
        except Exception as error:
            self.hint.setText(f"Could not start: {error}")

    def stop(self):
        if self.engine:
            self.engine.close()
            self.engine = None
