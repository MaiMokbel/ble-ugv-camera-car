from PySide6.QtWidgets import QFrame, QLabel, QVBoxLayout


class Panel(QFrame):
    """Rounded dark panel with a small caps title."""

    def __init__(self, title: str = "", parent=None):
        super().__init__(parent)
        self.setObjectName("Panel")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(14, 10, 14, 12)
        self.body.setSpacing(8)
        if title:
            self.title_label = QLabel(title.upper())
            self.title_label.setObjectName("PanelTitle")
            self.body.addWidget(self.title_label)


def restyle(widget):
    """Re-apply the style sheet after changing a dynamic property."""
    widget.style().unpolish(widget)
    widget.style().polish(widget)
