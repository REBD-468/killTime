"""Controls and status shown while watching an agent play."""

from typing import ClassVar

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
)

from minesweeper.ui.agent_controller import AgentRunState
from minesweeper.ui.themes import CLASSIC, Theme


class AgentPanel(QFrame):
    """Emit playback requests and display what the agent is doing."""

    toggle_requested = Signal()
    step_requested = Signal()
    stop_requested = Signal()
    interval_changed = Signal(int)

    # Actions per second offered by the speed slider.
    SPEEDS: ClassVar[tuple[float, ...]] = (0.5, 1, 2, 4, 10, 20)
    DEFAULT_SPEED_INDEX = 2

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("agentPanel")
        self.setFrameStyle(QFrame.Shape.Panel | QFrame.Shadow.Sunken)

        self._status_label = QLabel()
        self._status_label.setObjectName("agentStatus")
        self._action_label = QLabel()
        self._action_label.setObjectName("agentAction")
        self._reason_label = QLabel()
        self._reason_label.setObjectName("agentReason")
        self._reason_label.setWordWrap(True)
        self._reason_label.setAlignment(Qt.AlignmentFlag.AlignTop)
        self._reason_label.setFixedHeight(self.fontMetrics().lineSpacing() * 2 + 4)
        for label in (self._status_label, self._action_label):
            # Changing texts must not resize the window.
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._toggle_button = self._create_button("开始", "agentToggle")
        self._toggle_button.clicked.connect(self.toggle_requested)
        self._step_button = self._create_button("单步", "agentStep")
        self._step_button.clicked.connect(self.step_requested)
        self._stop_button = self._create_button("停止", "agentStop")
        self._stop_button.clicked.connect(self.stop_requested)

        self._speed_label = QLabel()
        self._speed_slider = QSlider(Qt.Orientation.Horizontal)
        self._speed_slider.setObjectName("agentSpeed")
        self._speed_slider.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._speed_slider.setRange(0, len(self.SPEEDS) - 1)
        self._speed_slider.setPageStep(1)
        self._speed_slider.setValue(self.DEFAULT_SPEED_INDEX)
        self._speed_slider.valueChanged.connect(self._change_speed)
        self._show_speed()

        buttons = QHBoxLayout()
        for button in (self._toggle_button, self._step_button, self._stop_button):
            buttons.addWidget(button)
        speed = QHBoxLayout()
        speed.addWidget(self._speed_slider, 1)
        speed.addWidget(self._speed_label)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(7, 5, 7, 5)
        layout.setSpacing(5)
        layout.addWidget(self._status_label)
        layout.addWidget(self._action_label)
        layout.addWidget(self._reason_label)
        layout.addLayout(buttons)
        layout.addLayout(speed)

    @property
    def interval_ms(self) -> int:
        return round(1000 / self.SPEEDS[self._speed_slider.value()])

    @property
    def status_text(self) -> str:
        return self._status_label.text()

    @property
    def action_text(self) -> str:
        return self._action_label.text()

    @property
    def reason_text(self) -> str:
        return self._reason_label.text()

    def show_status(self, state: AgentRunState, text: str) -> None:
        self._status_label.setText(text)
        self._toggle_button.setText(
            {
                AgentRunState.IDLE: "开始",
                AgentRunState.RUNNING: "暂停",
                AgentRunState.PAUSED: "继续",
            }.get(state, "再来一局")
        )
        self._step_button.setEnabled(state in {AgentRunState.IDLE, AgentRunState.PAUSED})
        self._stop_button.setEnabled(state in {AgentRunState.RUNNING, AgentRunState.PAUSED})

    def show_action(self, text: str, reason: str = "") -> None:
        self._action_label.setText(text)
        self._reason_label.setText(reason)

    def set_theme(self, theme: Theme) -> None:
        disabled = theme.dark_border if theme.name == CLASSIC.name else theme.light_border
        self.setStyleSheet(
            f"QLabel {{ color: {theme.text}; }}"
            f"QPushButton {{ background: {theme.raised}; color: {theme.text}; "
            f"border: 1px solid {theme.dark_border}; padding: 4px 8px; }}"
            f"QPushButton:pressed {{ background: {theme.revealed}; }}"
            f"QPushButton:disabled {{ color: {disabled}; }}"
        )

    def _create_button(self, text: str, object_name: str) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName(object_name)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _change_speed(self) -> None:
        self._show_speed()
        self.interval_changed.emit(self.interval_ms)

    def _show_speed(self) -> None:
        self._speed_label.setText(f"{self.SPEEDS[self._speed_slider.value()]:g} 步/秒")
