"""Sensor panel: temperature, light, distance gauge and MPU6050 (IMU)."""
import math
from collections import deque

import pyqtgraph as pg
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from theme import ACCENT, BORDER, GREEN, MUTED, PANEL_2, PURPLE, RED, TEAL, TEXT, YELLOW
from widgets.common import Panel

HISTORY = 60  # points (one per second) in the trend charts

pg.setConfigOptions(antialias=True, background=PANEL_2, foreground=MUTED)


def _sparkline(color, y_range=None):
    plot = pg.PlotWidget()
    plot.setMinimumHeight(40)
    plot.setMenuEnabled(False)
    plot.setMouseEnabled(False, False)
    plot.hideButtons()
    plot.showGrid(x=False, y=True, alpha=0.12)
    plot.getAxis("bottom").setStyle(showValues=False)
    plot.getAxis("bottom").setPen(pg.mkPen(BORDER))
    plot.getAxis("left").setPen(pg.mkPen(BORDER))
    plot.getAxis("left").setWidth(34)
    plot.setXRange(0, HISTORY - 1, padding=0)
    if y_range:
        plot.setYRange(*y_range, padding=0.05)
    curve = plot.plot(pen=pg.mkPen(color, width=2),
                      fillLevel=y_range[0] if y_range else None,
                      brush=pg.mkBrush(QColor(color).red(), QColor(color).green(), QColor(color).blue(), 35)
                      if y_range else None)
    return plot, curve


class _Card(QFrame):
    def __init__(self, title):
        super().__init__()
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(12, 8, 12, 10)
        self.lay.setSpacing(4)
        t = QLabel(title)
        t.setObjectName("CardTitle")
        self.lay.addWidget(t)


class StatCard(_Card):
    """Big number + unit + 60 s trend."""

    def __init__(self, title, unit, color, y_range=None, decimals=1, extra_text=None):
        super().__init__(title)
        self.decimals = decimals
        self.extra_text = extra_text
        row = QHBoxLayout()
        self.value = QLabel("--")
        self.value.setObjectName("BigValue")
        self.value.setStyleSheet(f"color: {color};")
        u = QLabel(unit)
        u.setObjectName("Unit")
        row.addWidget(self.value)
        row.addWidget(u, 0, Qt.AlignBottom)
        row.addStretch()
        self.extra = QLabel("")
        self.extra.setObjectName("Muted")
        row.addWidget(self.extra, 0, Qt.AlignBottom)
        self.lay.addLayout(row)
        self.data = deque([math.nan] * HISTORY, maxlen=HISTORY)
        self.plot, self.curve = _sparkline(color, y_range)
        self.lay.addWidget(self.plot, 1)

    def update_value(self, v):
        self.data.append(v if v is not None else math.nan)
        self.value.setText("--" if v is None else f"{v:.{self.decimals}f}")
        if self.extra_text and v is not None:
            self.extra.setText(self.extra_text(v))
        self.curve.setData(list(range(HISTORY)), list(self.data), connect="finite")


class DistanceGauge(QWidget):
    """Half-circle gauge, 0-200 cm, red zone below the stop distance."""

    def __init__(self, max_cm=200, stop_cm=20):
        super().__init__()
        self.max_cm = max_cm
        self.stop_cm = stop_cm
        self.value = None
        self.blocked = False
        self.setMinimumSize(180, 100)

    def set_value(self, cm, blocked):
        self.value = cm
        self.blocked = blocked
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        size = max(60.0, min(w - 30, (h - 34) * 2))
        thick = max(10.0, size / 13)
        rect = QRectF((w - size) / 2, 8, size, size)
        cx, cy = rect.center().x(), rect.center().y()
        ring = rect.adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)

        def arc(start_frac, end_frac, color):
            p.setPen(QPen(QColor(color), thick, Qt.SolidLine, Qt.FlatCap))
            a0 = 180 - start_frac * 180
            span = -(end_frac - start_frac) * 180
            p.drawArc(ring, int(a0 * 16), int(span * 16))

        arc(0, 1, BORDER)
        arc(0, self.stop_cm / self.max_cm, "#5a2424")
        col = MUTED
        if self.value is not None:
            frac = min(self.value, self.max_cm) / self.max_cm
            col = RED if self.value < self.stop_cm else (YELLOW if self.value < 50 else GREEN)
            arc(0, max(frac, 0.01), col)

        f = QFont(self.font())
        f.setBold(True)
        f.setPointSizeF(max(14.0, size / 9))
        p.setFont(f)
        p.setPen(QColor(TEXT if self.value is not None else MUTED))
        txt = "--" if self.value is None else f"{self.value:.0f}"
        p.drawText(QRectF(cx - size / 2, cy - size * 0.30, size, size * 0.20), Qt.AlignCenter, txt)

        f.setBold(self.blocked)
        f.setPointSizeF(max(8.5, size / 24))
        p.setFont(f)
        if self.blocked:
            p.setPen(QColor(RED))
            sub = "cm  ·  BLOCKED"
        else:
            p.setPen(QColor(MUTED))
            sub = "cm" if self.value is not None else "nothing in range"
        p.drawText(QRectF(cx - size / 2, cy - size * 0.10, size, size * 0.09), Qt.AlignCenter, sub)

        f.setBold(False)
        f.setPointSizeF(8.5)
        p.setFont(f)
        p.setPen(QColor(MUTED))
        p.drawText(QRectF(ring.left() - 20, cy + 4, 40, 16), Qt.AlignCenter, "0")
        p.drawText(QRectF(ring.right() - 20, cy + 4, 40, 16), Qt.AlignCenter, str(self.max_cm))
        p.drawText(QRectF(cx - 60, cy + 4, 120, 16), Qt.AlignCenter, f"stop < {self.stop_cm} cm")


class TiltIndicator(QWidget):
    """Simple artificial horizon from the accelerometer (roll and pitch)."""

    def __init__(self):
        super().__init__()
        self.roll = 0.0
        self.pitch = 0.0
        self.setMinimumSize(90, 90)

    def set_tilt(self, roll, pitch):
        self.roll, self.pitch = roll, pitch
        self.update()

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        s = min(self.width(), self.height()) - 8
        cx, cy = self.width() / 2, self.height() / 2
        r = s / 2
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#13202d"))
        p.drawEllipse(QPointF(cx, cy), r, r)

        # ground (rotated by roll, shifted by pitch)
        p.save()
        p.translate(cx, cy)
        p.rotate(-self.roll)
        shift = max(-r, min(r, self.pitch / 45 * r))
        circle = QPainterPath()
        circle.addEllipse(QRectF(-r, -r, 2 * r, 2 * r))
        p.setClipPath(circle)
        p.setBrush(QColor("#3b2f22"))
        poly = QPolygonF([QPointF(-2 * r, shift), QPointF(2 * r, shift), QPointF(2 * r, 2 * r), QPointF(-2 * r, 2 * r)])
        p.drawPolygon(poly)
        p.setPen(QPen(QColor(TEAL), 2))
        p.drawLine(QPointF(-r, shift), QPointF(r, shift))
        p.restore()

        # fixed aircraft mark + ring
        p.setPen(QPen(QColor(YELLOW), 3))
        p.drawLine(QPointF(cx - r * 0.45, cy), QPointF(cx - r * 0.12, cy))
        p.drawLine(QPointF(cx + r * 0.12, cy), QPointF(cx + r * 0.45, cy))
        p.drawPoint(QPointF(cx, cy))
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(BORDER), 2))
        p.drawEllipse(QPointF(cx, cy), r, r)


class ImuCard(_Card):
    def __init__(self):
        super().__init__("IMU  ·  MPU6050")
        top = QHBoxLayout()
        self.tilt = TiltIndicator()
        top.addWidget(self.tilt, 0)

        grid = QGridLayout()
        grid.setHorizontalSpacing(22)
        grid.setVerticalSpacing(2)
        heads = ["", "X", "Y", "Z"]
        for c, h in enumerate(heads):
            lbl = QLabel(h)
            lbl.setObjectName("CardTitle")
            lbl.setAlignment(Qt.AlignRight)
            grid.addWidget(lbl, 0, c)
        self.cells = {}
        for r, (name, unit) in enumerate((("Accel", "g"), ("Gyro", "°/s")), start=1):
            lbl = QLabel(f"{name} ({unit})")
            lbl.setObjectName("Muted")
            grid.addWidget(lbl, r, 0)
            for c in range(3):
                v = QLabel("--")
                v.setAlignment(Qt.AlignRight)
                v.setStyleSheet("font-family: Consolas, monospace; font-size: 11pt;")
                grid.addWidget(v, r, c + 1)
                self.cells[(name, c)] = v
        self.tilt_label = QLabel("Roll --°   Pitch --°")
        self.tilt_label.setStyleSheet("font-size: 11pt; font-weight: 600;")
        grid.addWidget(self.tilt_label, 3, 0, 1, 4)
        self.status = QLabel("")
        self.status.setObjectName("Muted")
        grid.addWidget(self.status, 4, 0, 1, 4)
        top.addLayout(grid)
        top.addStretch(1)
        self.lay.addLayout(top)

        # accel trend (3 lines)
        self.plot = pg.PlotWidget()
        self.plot.setMinimumHeight(40)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(False, False)
        self.plot.hideButtons()
        self.plot.showGrid(x=False, y=True, alpha=0.12)
        self.plot.getAxis("bottom").setStyle(showValues=False)
        self.plot.getAxis("left").setWidth(34)
        self.plot.setXRange(0, HISTORY - 1, padding=0)
        self.plot.setYRange(-1.5, 1.5)
        self.series = [deque([math.nan] * HISTORY, maxlen=HISTORY) for _ in range(3)]
        self.curves = [self.plot.plot(pen=pg.mkPen(c, width=1.6), name=n)
                       for c, n in ((RED, "X"), (GREEN, "Y"), (ACCENT, "Z"))]
        self.lay.addWidget(self.plot, 1)

    def update_values(self, accel_g, gyro_dps, mpu_state):
        """accel_g: (x, y, z) in g or None; gyro_dps: (x, y, z) in deg/s or None."""
        if accel_g is None:
            if mpu_state in ("missing", "error"):
                self.status.setText("MPU6050 not found" if mpu_state == "missing" else "MPU6050 read error")
                self.status.setStyleSheet(f"color: {RED};")
                for s in self.series:
                    s.append(math.nan)
                for c in range(3):
                    self.curves[c].setData(list(range(HISTORY)), list(self.series[c]), connect="finite")
            return
        self.status.setText("")
        for c in range(3):
            self.cells[("Accel", c)].setText(f"{accel_g[c]:+.2f}")
            self.cells[("Gyro", c)].setText("--" if gyro_dps is None else f"{gyro_dps[c]:+.1f}")
            self.series[c].append(accel_g[c])
        ax, ay, az = accel_g
        roll = math.degrees(math.atan2(ay, az))
        pitch = math.degrees(math.atan2(-ax, math.hypot(ay, az)))
        self.tilt.set_tilt(roll, pitch)
        self.tilt_label.setText(f"Roll {roll:+.1f}°   Pitch {pitch:+.1f}°")
        for c in range(3):
            self.curves[c].setData(list(range(HISTORY)), list(self.series[c]), connect="finite")


class SensorPanel(Panel):
    def __init__(self):
        super().__init__("Sensors")
        grid = QGridLayout()
        grid.setSpacing(10)

        self.temp = StatCard("TEMPERATURE  ·  LM35", "°C", YELLOW, (15, 45))
        self.light = StatCard("LIGHT  ·  LDR", "/ 1023", PURPLE, (0, 1023), decimals=0,
                              extra_text=lambda v: f"{v / 1023 * 100:.0f} %")

        dist_card = _Card("DISTANCE  ·  HC-SR04 (front)")
        self.gauge = DistanceGauge()
        dist_card.lay.addWidget(self.gauge, 1)

        self.imu = ImuCard()

        grid.addWidget(self.temp, 0, 0)
        grid.addWidget(self.light, 0, 1)
        grid.addWidget(dist_card, 0, 2)
        grid.addWidget(self.imu, 1, 0, 1, 3)
        grid.setRowStretch(0, 1)
        grid.setRowStretch(1, 1)
        for c in range(3):
            grid.setColumnStretch(c, 1)
        self.body.addLayout(grid, 1)

    def update_readings(self, r: dict):
        """r may hold only some readings (see ugv_parser.parse_sensor_line)."""
        if "temp" in r:
            self.temp.update_value(r["temp"])
        if "light" in r:
            self.light.update_value(float(r["light"]))
        if "dist" in r:
            self.gauge.set_value(r["dist"], r.get("blocked", False))
        if "accel_g" in r or r.get("mpu") in ("missing", "error"):
            self.imu.update_values(r.get("accel_g"), r.get("gyro_dps"), r.get("mpu"))
