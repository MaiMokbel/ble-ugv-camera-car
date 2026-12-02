"""Scrolling event log with coloured entries."""
import time

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QListWidget, QListWidgetItem

from theme import ACCENT, GREEN, MUTED, RED, TEXT, YELLOW
from widgets.common import Panel

KIND_COLORS = {"info": TEXT, "move": ACCENT, "speed": MUTED, "warn": YELLOW,
               "error": RED, "ok": GREEN, "ready": GREEN, "link": MUTED}
MAX_ITEMS = 400


class EventLog(Panel):
    def __init__(self):
        super().__init__("Event log")
        self.list = QListWidget()
        self.list.setFocusPolicy(Qt.NoFocus)
        self.body.addWidget(self.list, 1)

    def add(self, kind, text):
        item = QListWidgetItem(f"{time.strftime('%H:%M:%S')}   {text}")
        item.setForeground(QColor(KIND_COLORS.get(kind, TEXT)))
        self.list.addItem(item)
        while self.list.count() > MAX_ITEMS:
            self.list.takeItem(0)
        self.list.scrollToBottom()
