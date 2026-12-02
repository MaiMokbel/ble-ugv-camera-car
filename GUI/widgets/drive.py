"""Drive panel: arrow pad, speed 1-9, current car state and obstacle banner."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QWidget

from theme import GREEN, MUTED, RED
from widgets.common import Panel, restyle


class DrivePanel(Panel):
    pad_pressed = Signal(str)     # "F" "B" "L" "R"  (mouse held on a pad button)
    pad_released = Signal()
    speed_selected = Signal(int)
    stop_clicked = Signal()

    def __init__(self):
        super().__init__("Drive")

        # ---- arrow pad ----
        pad = QWidget()
        grid = QGridLayout(pad)
        grid.setSpacing(6)
        grid.setContentsMargins(0, 0, 0, 0)
        self.pad_buttons = {}
        for cmd, text, row, col in (("F", "▲", 0, 1), ("L", "◀", 1, 0), ("R", "▶", 1, 2), ("B", "▼", 2, 1)):
            b = QPushButton(text)
            b.setObjectName("DPad")
            b.setFocusPolicy(Qt.NoFocus)
            b.pressed.connect(lambda c=cmd: self.pad_pressed.emit(c))
            b.released.connect(self.pad_released.emit)
            grid.addWidget(b, row, col)
            self.pad_buttons[cmd] = b
        stop = QPushButton("■")
        stop.setObjectName("DPad")
        stop.setFocusPolicy(Qt.NoFocus)
        stop.setToolTip("Stop (Space)")
        stop.clicked.connect(self.stop_clicked.emit)
        grid.addWidget(stop, 1, 1)
        row = QHBoxLayout()
        row.addStretch()
        row.addWidget(pad)
        row.addStretch()
        self.body.addLayout(row)

        hint = QLabel("Hold arrow keys or buttons  ·  Space = stop")
        hint.setObjectName("Muted")
        hint.setAlignment(Qt.AlignCenter)
        self.body.addWidget(hint)

        # ---- speed ----
        sp_title = QLabel("SPEED")
        sp_title.setObjectName("CardTitle")
        self.body.addWidget(sp_title)
        sp_row = QHBoxLayout()
        sp_row.setSpacing(4)
        self.speed_buttons = []
        for i in range(1, 10):
            b = QPushButton(str(i))
            b.setObjectName("Speed")
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _=False, n=i: self.speed_selected.emit(n))
            sp_row.addWidget(b)
            self.speed_buttons.append(b)
        sp_row.addStretch()
        self.body.addLayout(sp_row)
        self.pwm_label = QLabel("")
        self.pwm_label.setObjectName("Muted")
        self.body.addWidget(self.pwm_label)

        # ---- state ----
        st = QHBoxLayout()
        cap = QLabel("CAR STATE")
        cap.setObjectName("CardTitle")
        st.addWidget(cap)
        st.addStretch()
        self.state_label = QLabel("STOPPED")
        self.state_label.setStyleSheet("font-size: 13pt; font-weight: 700;")
        st.addWidget(self.state_label)
        self.body.addLayout(st)

        self.banner = QLabel("⚠  OBSTACLE - FORWARD BLOCKED")
        self.banner.setAlignment(Qt.AlignCenter)
        self.banner.setWordWrap(True)
        self.banner.setStyleSheet(
            f"background: {RED}; color: white; font-weight: 700; border-radius: 6px; padding: 6px;")
        self.banner.setVisible(False)
        self.body.addWidget(self.banner)
        self.body.addStretch()

        self.set_speed(1)

    # ---- updates from the window ----
    def set_active(self, cmd: str):
        for c, b in self.pad_buttons.items():
            want = "true" if c == cmd else "false"
            if b.property("active") != want:
                b.setProperty("active", want)
                restyle(b)

    def set_speed(self, level: int, pwm: int = None):
        for i, b in enumerate(self.speed_buttons, start=1):
            b.setChecked(i == level)
        self.pwm_label.setText(f"Level {level}" + (f"  ·  PWM {pwm}" if pwm is not None else ""))

    def set_car_state(self, text: str):
        names = {"Forward": "FORWARD", "Backward": "BACKWARD", "Turn left": "SPIN LEFT",
                 "Turn right": "SPIN RIGHT", "Stop": "STOPPED"}
        label = names.get(text, text.upper())
        color = MUTED if label == "STOPPED" else GREEN
        self.state_label.setText(label)
        self.state_label.setStyleSheet(f"font-size: 13pt; font-weight: 700; color: {color};")

    def set_blocked(self, blocked: bool):
        self.banner.setVisible(blocked)
        self.pad_buttons["F"].setEnabled(not blocked)
