"""Dialog for selecting a validated custom board."""

from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from minesweeper.core import Difficulty


class CustomDifficultyDialog(QDialog):
    """Collect dimensions within the supported classic desktop range."""

    MIN_ROWS = 9
    MAX_ROWS = 24
    MIN_COLUMNS = 9
    MAX_COLUMNS = 30
    MIN_MINES = 10
    MAX_MINES = 668

    def __init__(self, difficulty: Difficulty | None = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("自定义难度")
        self.setObjectName("customDifficultyDialog")

        initial = difficulty if difficulty and difficulty.name == "custom" else Difficulty(9, 9, 10)
        self._rows = self._spin_box("rowsSpinBox", self.MIN_ROWS, self.MAX_ROWS, initial.rows)
        self._columns = self._spin_box(
            "columnsSpinBox", self.MIN_COLUMNS, self.MAX_COLUMNS, initial.columns
        )
        self._mines = self._spin_box("minesSpinBox", self.MIN_MINES, self.MAX_MINES, initial.mines)
        self._validation = QLabel()
        self._validation.setObjectName("validationLabel")

        form = QFormLayout()
        form.addRow("行数:", self._rows)
        form.addRow("列数:", self._columns)
        form.addRow("雷数:", self._mines)

        self._buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        self._buttons.accepted.connect(self.accept)
        self._buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self._validation)
        layout.addWidget(self._buttons)

        self._rows.valueChanged.connect(self._update_limits)
        self._columns.valueChanged.connect(self._update_limits)
        self._mines.valueChanged.connect(self._validate)
        self._update_limits()

    @property
    def difficulty(self) -> Difficulty:
        return Difficulty(
            rows=self._rows.value(),
            columns=self._columns.value(),
            mines=self._mines.value(),
            name="custom",
        )

    @property
    def maximum_mines(self) -> int:
        return self._mines.maximum()

    def _update_limits(self) -> None:
        maximum = min(self.MAX_MINES, self._rows.value() * self._columns.value() - 1)
        self._mines.setMaximum(maximum)
        self._validate()

    def _validate(self) -> None:
        try:
            difficulty = self.difficulty
        except ValueError as error:
            self._validation.setText(str(error))
            valid = False
        else:
            self._validation.setText(
                f"{difficulty.rows} x {difficulty.columns}, {difficulty.mines} 个雷"
            )
            valid = True
        button = self._buttons.button(QDialogButtonBox.StandardButton.Ok)
        if button is not None:
            button.setEnabled(valid)

    @staticmethod
    def _spin_box(name: str, minimum: int, maximum: int, value: int) -> QSpinBox:
        spin_box = QSpinBox()
        spin_box.setObjectName(name)
        spin_box.setRange(minimum, maximum)
        spin_box.setValue(min(maximum, max(minimum, value)))
        return spin_box
