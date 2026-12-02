"""
Bluetooth LE link to the car (same protocol and timing as ble_drive.py).

Runs bleak in its own thread with its own asyncio loop, so the window never freezes.
The window only calls set_drive() / set_speed(); this class keeps re-sending the
current command every 0.15 s while driving (the Arduino stops after 0.6 s of silence).

DemoLink has the same signals and methods but makes up sensor data, so the
interface can be shown without the car.
"""
import asyncio
import math
import queue
import random
import threading
import time

from PySide6.QtCore import QObject, QTimer, Signal

NOTIFY_UUID = "0000ffe1-0000-1000-8000-00805f9b34fb"  # module -> laptop
WRITE_UUID = "0000ffe2-0000-1000-8000-00805f9b34fb"   # laptop -> module

REPEAT_WHILE_HELD = 0.15  # s: resend the drive command while a key is held
REPEAT_WHEN_IDLE = 0.5    # s: resend "S" when nothing is held
LOOP_DELAY = 0.02         # s: 50 checks per second


class CarLink(QObject):
    # state: "searching" | "connecting" | "connected" | "disconnected"
    status_changed = Signal(str, str)
    line_received = Signal(str)
    command_sent = Signal(str)

    def __init__(self, address: str):
        super().__init__()
        self.address = address
        self._drive = "S"
        self._speed_q = queue.SimpleQueue()
        self._running = False
        self._thread = None
        self._rx_buf = ""
        self.bytes_received = 0

    # ---- called from the window (any thread) ----
    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._thread_main, daemon=True)
        self._thread.start()

    def shutdown(self):
        self._drive = "S"
        self._running = False
        if self._thread:
            self._thread.join(timeout=3)

    def set_drive(self, cmd: str):
        self._drive = cmd if cmd in "FBLRS" else "S"

    def set_speed(self, level: int):
        if 1 <= level <= 9:
            self._speed_q.put(str(level))

    # ---- Bluetooth thread ----
    def _thread_main(self):
        asyncio.run(self._main())

    def _on_rx(self, _, data: bytearray):
        self.bytes_received += len(data)
        self._rx_buf += data.decode("utf-8", errors="ignore")
        while "\n" in self._rx_buf:
            line, self._rx_buf = self._rx_buf.split("\n", 1)
            line = line.strip()
            if line:
                self.line_received.emit(line)
        if len(self._rx_buf) > 500:          # garbage without newlines
            self._rx_buf = ""

    async def _main(self):
        from bleak import BleakError  # noqa: F401  (import check)
        while self._running:
            try:
                await self._session()
            except Exception as e:  # keep reconnecting whatever happens
                self.status_changed.emit("disconnected", f"Connection error: {e}")
            if self._running:
                await asyncio.sleep(1.0)

    async def _session(self):
        from bleak import BleakClient, BleakScanner, BleakError

        self.status_changed.emit("searching", f"Scanning for {self.address} ...")
        device = await BleakScanner.find_device_by_address(self.address, timeout=5.0)
        if not device:
            self.status_changed.emit("disconnected", "Car not found - retrying")
            return

        self.status_changed.emit("connecting", "Connecting ...")
        async with BleakClient(device) as client:
            await asyncio.sleep(0.3)
            chars = {}
            for service in client.services:
                for char in service.characteristics:
                    chars[char.uuid.lower()] = char

            notify_char = chars.get(NOTIFY_UUID)
            write_char = chars.get(WRITE_UUID)
            if write_char is None or not ({"write", "write-without-response"} & set(write_char.properties)):
                write_char = notify_char
            if not write_char:
                self.status_changed.emit("disconnected", "UART characteristic FFE1/FFE2 not found")
                return

            use_response = "write-without-response" not in write_char.properties
            self.status_changed.emit("connecting", "Found: " + ", ".join(
                f"{u[4:8].upper()}[{'/'.join(c.properties)}]" for u, c in chars.items()
                if u[4:8].upper() in ("FFE1", "FFE2")))
            if notify_char and ({"notify", "indicate"} & set(notify_char.properties)):
                self._rx_buf = ""
                await client.start_notify(notify_char, self._on_rx)
                self.status_changed.emit("connecting", "Listening for car data on FFE1")
            else:
                self.status_changed.emit("disconnected", "FFE1 cannot send data (no notify) - check module")

            last_sent = 0.0

            async def send(cmd: str):
                nonlocal last_sent
                await client.write_gatt_char(write_char, cmd.encode(), response=use_response)
                last_sent = time.monotonic()
                self.command_sent.emit(cmd)

            self.status_changed.emit("connected", f"Connected to {self.address}")
            last_state = "S"
            await send("S")

            while self._running and client.is_connected:
                while not self._speed_q.empty():
                    key = self._speed_q.get()
                    await send(key)
                    await asyncio.sleep(0.03)
                    await send(key)  # twice: the Arduino can miss a byte while sending data

                state = self._drive
                repeat = REPEAT_WHILE_HELD if state != "S" else REPEAT_WHEN_IDLE
                if state != last_state or time.monotonic() - last_sent >= repeat:
                    await send(state)
                    last_state = state
                await asyncio.sleep(LOOP_DELAY)

            if client.is_connected:
                try:
                    await send("S")
                except BleakError:
                    pass

        if self._running:
            self.status_changed.emit("disconnected", "Connection lost - car stops by itself. Reconnecting ...")


class DemoLink(QObject):
    """Fake car for showing the interface without hardware."""
    status_changed = Signal(str, str)
    line_received = Signal(str)
    command_sent = Signal(str)

    SPEEDS = [35, 45, 55, 70, 90, 120, 160, 210, 255]

    def __init__(self):
        super().__init__()
        self._drive = "S"
        self._mode = "S"
        self._speed = 1
        self._dist = 120.0
        self._blocked = False
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._report = QTimer(self)
        self._report.timeout.connect(self._send_report)

    def start(self):
        self.status_changed.emit("connected", "DEMO MODE - simulated car")
        self.line_received.emit("UGV READY - MPU6050 OK")
        self._timer.start(100)
        self._report.start(1000)

    def shutdown(self):
        self._timer.stop()
        self._report.stop()

    def set_drive(self, cmd: str):
        if cmd == "F" and self._blocked:
            cmd = "S"
        self._drive = cmd

    def set_speed(self, level: int):
        if 1 <= level <= 9 and level != self._speed:
            self._speed = level
            self.command_sent.emit(str(level))
            self.line_received.emit(f"Speed {level} (PWM {self.SPEEDS[level - 1]})")

    def _tick(self):
        self._t += 0.1
        if self._drive != self._mode:
            self._mode = self._drive
            self.command_sent.emit(self._mode)
            names = {"F": "Forward", "B": "Backward", "L": "Turn left", "R": "Turn right", "S": "Stop"}
            self.line_received.emit(names[self._mode])

        v = self.SPEEDS[self._speed - 1] / 255 * 3.0
        if self._mode == "F":
            self._dist -= v
        elif self._mode == "B":
            self._dist += v
        elif self._mode in "LR":
            self._dist += random.uniform(-6, 6)
        else:
            self._dist += random.uniform(-0.3, 0.3)
        if self._dist > 220 and self._mode != "B":
            self._dist = random.uniform(60, 180)
        self._dist = max(5.0, min(260.0, self._dist))

        if not self._blocked and self._dist < 20:
            self._blocked = True
            if self._mode == "F":
                self._drive = self._mode = "S"
                self.line_received.emit(f"OBSTACLE {self._dist:.1f}cm - STOPPED")
            else:
                self.line_received.emit(f"OBSTACLE {self._dist:.1f}cm - forward blocked")
        elif self._blocked and self._dist > 25:
            self._blocked = False
            self.line_received.emit("Path clear")

    def _send_report(self):
        t = self._t
        temp = 26 + 1.5 * math.sin(t / 20) + random.uniform(-0.2, 0.2)
        light = int(600 + 250 * math.sin(t / 13) + random.uniform(-15, 15))
        moving = self._mode != "S"
        shake = 900 if moving else 120
        ax = int(2500 * math.sin(t / 7) + random.uniform(-shake, shake))
        ay = int(1800 * math.sin(t / 9) + random.uniform(-shake, shake))
        az = int(16000 + random.uniform(-shake, shake))
        turn = {"L": 4000, "R": -4000}.get(self._mode, 0)
        gx, gy = int(random.uniform(-200, 200)), int(random.uniform(-200, 200))
        gz = int(turn + random.uniform(-150, 150))
        d = "--" if self._dist > 250 else f"{self._dist:.1f}"
        line = f"T:{temp:.1f}C L:{max(0, min(1023, light))} D:{d}cm A:{ax},{ay},{az} G:{gx},{gy},{gz}"
        if self._blocked:
            line += " BLOCKED"
        self.line_received.emit(line)
