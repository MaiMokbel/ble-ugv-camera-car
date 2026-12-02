"""
UGV Control Station - desktop dashboard for the BLE camera car.

Run:   python GUI/app.py            (real car over Bluetooth LE)
       python GUI/app.py --demo     (simulated car, no hardware needed)
       python GUI/app.py --address a9:4b:b8:d0:98:44

Driving (click the window first):
  hold arrow keys / pad buttons = drive, release = stop
  1-9 = speed, Space = stop
The car stops by itself if the window loses focus or the link drops.
"""
import argparse
import csv
import os
import re
import sys
import time

# make "import theme", "import widgets..." work however the script is started
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from PySide6.QtCore import QEvent, QObject, Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QMainWindow,  # noqa: E402
                               QVBoxLayout, QWidget)

import theme  # noqa: E402
from ble_link import CarLink, DemoLink  # noqa: E402
from ugv_parser import classify_event, parse_sensor_line  # noqa: E402
from widgets.drive import DrivePanel  # noqa: E402
from widgets.event_log import EventLog  # noqa: E402
from widgets.header import HeaderBar  # noqa: E402
from widgets.placeholders import CameraPanel, SimulationPanel  # noqa: E402
from widgets.sensors import SensorPanel  # noqa: E402

FALLBACK_ADDRESS = "a9:4b:b8:d0:98:44"
SPEEDS = [35, 45, 55, 70, 90, 120, 160, 210, 255]
ARROWS = {Qt.Key_Up: "F", Qt.Key_Down: "B", Qt.Key_Left: "L", Qt.Key_Right: "R"}


def default_address():
    """Use DEVICE_ADDRESS from ble_drive.py so the address lives in one place."""
    path = os.path.join(HERE, "..", "ble_drive.py")
    try:
        with open(path, encoding="utf-8") as f:
            m = re.search(r'DEVICE_ADDRESS\s*=\s*"([^"]+)"', f.read())
            if m:
                return m.group(1)
    except OSError:
        pass
    return FALLBACK_ADDRESS


class KeyFilter(QObject):
    """Catches arrow / digit / space keys anywhere in the app."""

    def __init__(self, window):
        super().__init__()
        self.w = window

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QEvent.KeyPress, QEvent.KeyRelease):
            if ev.isAutoRepeat():
                return ev.key() in ARROWS
            return self.w.handle_key(ev.key(), t == QEvent.KeyPress)
        return False


class MainWindow(QMainWindow):
    def __init__(self, link, demo):
        super().__init__()
        self.link = link
        self.demo = demo
        self.setWindowTitle("UGV Control Station" + ("  [DEMO]" if demo else ""))
        self.resize(1440, 920)

        self.keys_held = []          # arrow commands in press order
        self.mouse_cmd = None
        self.speed = 1
        self.blocked = False
        self.connected_at = None
        self.last_data = None
        self.ready_count = 0
        self.csv_file = None
        self.csv_writer = None
        self.pending = {}            # latest readings, merged across lines
        self.last_rx = None
        self.warned_quiet = False

        # ---------- layout ----------
        self.header = HeaderBar()
        self.camera = CameraPanel()
        self.simulation = SimulationPanel()
        self.drive = DrivePanel()
        self.sensors = SensorPanel()
        self.log = EventLog()
        self.drive.setFixedWidth(300)
        self.log.setFixedHeight(92)
        for panel in (self.camera, self.simulation):
            panel.setMinimumHeight(140)

        top = QHBoxLayout()
        top.setSpacing(10)
        top.addWidget(self.camera, 1)
        top.addWidget(self.simulation, 1)

        bottom = QHBoxLayout()
        bottom.setSpacing(10)
        bottom.addWidget(self.drive)
        bottom.addWidget(self.sensors, 1)

        root = QVBoxLayout()
        root.setContentsMargins(10, 10, 10, 10)
        root.setSpacing(10)
        root.addWidget(self.header)
        root.addLayout(top, 1)
        root.addLayout(bottom, 1)
        root.addWidget(self.log)
        central = QWidget()
        central.setLayout(root)
        self.setCentralWidget(central)

        # ---------- signals ----------
        self.drive.pad_pressed.connect(self.on_pad_pressed)
        self.drive.pad_released.connect(self.on_pad_released)
        self.drive.speed_selected.connect(self.set_speed)
        self.drive.stop_clicked.connect(self.stop_all)
        self.header.stop_clicked.connect(self.stop_all)
        self.header.record_toggled.connect(self.toggle_record)

        link.status_changed.connect(self.on_status)
        link.line_received.connect(self.on_line)

        QApplication.instance().applicationStateChanged.connect(self.on_app_state)

        self.clock = QTimer(self)
        self.clock.timeout.connect(self.on_clock)
        self.clock.start(250)

        self.log.add("info", "Dashboard started" + (" in DEMO mode" if demo else f" - car {getattr(link, 'address', '')}"))

    # ---------- driving ----------
    def current_command(self):
        if self.mouse_cmd:
            return self.mouse_cmd
        held = set(self.keys_held)
        left, right = "L" in held, "R" in held
        up, down = "F" in held, "B" in held
        # same priority as ble_drive.py: turning wins
        if left and not right:
            return "L"
        if right and not left:
            return "R"
        if up and not down:
            return "F"
        if down and not up:
            return "B"
        return "S"

    def update_drive(self):
        cmd = self.current_command()
        self.link.set_drive(cmd)
        self.drive.set_active(cmd)

    def handle_key(self, key, pressed):
        if key in ARROWS:
            cmd = ARROWS[key]
            if pressed and cmd not in self.keys_held:
                self.keys_held.append(cmd)
            elif not pressed and cmd in self.keys_held:
                self.keys_held.remove(cmd)
            self.update_drive()
            return True
        if pressed and Qt.Key_1 <= key <= Qt.Key_9:
            self.set_speed(key - Qt.Key_0)
            return True
        if pressed and key == Qt.Key_Space:
            self.stop_all()
            return True
        return False

    def on_pad_pressed(self, cmd):
        self.mouse_cmd = cmd
        self.update_drive()

    def on_pad_released(self):
        self.mouse_cmd = None
        self.update_drive()

    def stop_all(self):
        self.keys_held.clear()
        self.mouse_cmd = None
        self.update_drive()

    def set_speed(self, level):
        self.speed = level
        self.link.set_speed(level)
        self.drive.set_speed(level, SPEEDS[level - 1])

    def on_app_state(self, state):
        if state != Qt.ApplicationActive:
            self.stop_all()      # never keep driving when the window is not in front

    # ---------- data from the car ----------
    def on_status(self, state, text):
        self.header.set_status(state, text)
        if state == "connected":
            self.connected_at = time.monotonic()
            self.last_rx = None
            self.warned_quiet = False
            self.log.add("ok", text)
            # tell the car the speed shown on screen
            if not self.demo:
                self.link.set_speed(self.speed)
        else:
            if self.connected_at is not None:
                self.drive.set_car_state("Stop")
            self.connected_at = None
            self.log.add("error" if state == "disconnected" else "link", text)

    def on_line(self, line):
        self.last_rx = time.monotonic()
        self.warned_quiet = False
        try:
            print("RX:", line, flush=True)   # raw data, visible in the black window
        except Exception:
            pass
        r = parse_sensor_line(line)
        if r:
            self.last_data = time.monotonic()
            self.sensors.update_readings(r)
            if "blocked" in r:
                self.set_blocked(r["blocked"])
            self.write_csv(r)
            return

        kind, text = classify_event(line)
        if kind == "move":
            self.drive.set_car_state(text)
        elif kind == "warn" and text.upper().startswith("OBSTACLE"):
            self.set_blocked(True)
            if "STOPPED" in text.upper():
                self.drive.set_car_state("Stop")
        elif kind == "ok" and text.upper().startswith("PATH CLEAR"):
            self.set_blocked(False)
        elif kind == "speed":
            m = re.match(r"Speed (\d)\s*\(PWM (\d+)\)", text)
            if m:
                self.speed = int(m.group(1))
                self.drive.set_speed(self.speed, int(m.group(2)))
        elif kind == "ready":
            self.ready_count += 1
            if self.connected_at and time.monotonic() - self.connected_at > 3:
                kind, text = "error", text + "  ⚠ Arduino reset - check battery / power wiring"
        self.log.add(kind, text)

    def set_blocked(self, blocked):
        if blocked != self.blocked:
            self.blocked = blocked
            self.drive.set_blocked(blocked)

    def on_clock(self):
        # watchdog: connected but nothing arrives
        if self.connected_at and not self.demo:
            quiet = time.monotonic() - (self.last_rx or self.connected_at)
            if quiet > 5 and not self.warned_quiet:
                self.warned_quiet = True
                got = getattr(self.link, "bytes_received", 0)
                self.log.add("error", f"No data from the car for 5 s (bytes received so far: {got}). "
                                      "Is the Arduino on and running the car sketch?")
        self.header.set_uptime(None if self.connected_at is None else time.monotonic() - self.connected_at)
        self.header.set_data_age(None if self.last_data is None else time.monotonic() - self.last_data)

    # ---------- CSV recording ----------
    def toggle_record(self, on):
        if on:
            folder = os.path.join(HERE, "logs")
            os.makedirs(folder, exist_ok=True)
            path = os.path.join(folder, time.strftime("ugv_%Y%m%d_%H%M%S.csv"))
            self.csv_file = open(path, "w", newline="", encoding="utf-8")
            self.csv_writer = csv.writer(self.csv_file)
            self.csv_writer.writerow(["time", "temp_c", "light", "distance_cm",
                                      "ax_g", "ay_g", "az_g", "gx_dps", "gy_dps", "gz_dps", "blocked"])
            self.log.add("ok", f"Recording to {os.path.relpath(path, os.path.join(HERE, '..'))}")
        elif self.csv_file:
            self.csv_file.close()
            self.log.add("info", "Recording stopped")
            self.csv_file = self.csv_writer = None

    def write_csv(self, r):
        """One row per second: readings are collected and written with the main T/L/D line."""
        self.pending.update(r)
        if not self.csv_writer or not r.get("main"):
            return
        p = self.pending
        a = p.get("accel_g") or ("", "", "")
        g = p.get("gyro_dps") or ("", "", "")
        a = [f"{v:.3f}" if v != "" else "" for v in a]
        g = [f"{v:.2f}" if v != "" else "" for v in g]
        dist = p.get("dist")
        self.csv_writer.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), p.get("temp", ""), p.get("light", ""),
                                  "" if dist is None else dist, *a, *g, int(p.get("blocked", False))])
        self.csv_file.flush()

    def closeEvent(self, ev):
        self.stop_all()
        self.link.shutdown()
        if self.csv_file:
            self.csv_file.close()
        super().closeEvent(ev)


def main():
    ap = argparse.ArgumentParser(description="UGV Control Station")
    ap.add_argument("--demo", action="store_true", help="simulated car, no Bluetooth")
    ap.add_argument("--address", default=None, help="BLE address of the car's module")
    args = ap.parse_args()

    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setStyleSheet(theme.STYLE)

    link = DemoLink() if args.demo else CarLink(args.address or default_address())
    win = MainWindow(link, args.demo)
    key_filter = KeyFilter(win)
    app.installEventFilter(key_filter)
    screen = app.primaryScreen().availableGeometry()
    if screen.width() < 1500 or screen.height() < 950:
        win.showMaximized()
    else:
        win.show()
    link.start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
