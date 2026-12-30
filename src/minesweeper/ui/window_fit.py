"""Size windows with boards to suit the screen."""

from collections.abc import Sequence

from PySide6.QtCore import QRect
from PySide6.QtWidgets import QLayout, QWidget

from minesweeper.ui.board_widget import BoardWidget

# Room for the title bar and borders of a window that has not been shown yet.
FRAME_WIDTH = 16
FRAME_HEIGHT = 40
SECOND_BOARD_RATIO = 0.5


def fit_window(
    window: QWidget,
    boards: Sequence[BoardWidget],
    *,
    cell_size: int | None = None,
    shrink_second: bool = False,
) -> None:
    """Give the boards the largest comfortable cells that fit, and size the window to match.

    ``boards`` are shown side by side. With ``shrink_second``, the second one gives way first
    when space is short. A maximized window keeps its size, and the boards fill it.
    """
    if window.isMaximized() or window.isFullScreen():
        return
    for widget in window.findChildren(QWidget):
        widget.ensurePolished()  # Style sheets change size hints, normally only when shown.
    available = window.screen().availableGeometry()
    preferred = cell_size or min(40, max(BoardWidget.CELL_SIZE, available.height() // 30))

    def measure(cell: int, second: int) -> tuple[int, int]:
        """Return the size of everything around the boards."""
        for index, board in enumerate(boards):
            board.set_preferred_cell_size(second if index else cell)
            _refresh_layouts(board, window)
        hint = window.sizeHint()
        hints = [board.sizeHint() for board in boards]
        return (
            hint.width() - sum(size.width() for size in hints),
            hint.height() - max(size.height() for size in hints),
        )

    extra_width, extra_height = measure(preferred, preferred)
    width = available.width() - FRAME_WIDTH - extra_width - 8 * len(boards)
    height = available.height() - FRAME_HEIGHT - extra_height - 8
    columns, rows = boards[0].columns, boards[0].rows
    cell = second = min(preferred, width // (columns * len(boards)), height // rows)
    if shrink_second and len(boards) > 1 and cell < preferred:
        cell = min(preferred, int(width / (columns * (1 + SECOND_BOARD_RATIO))), height // rows)
        second = min(cell, width // columns - cell)
    measure(cell, second)

    layout = window.layout()
    if layout is not None:
        layout.activate()  # Update the minimum size, which could otherwise block shrinking.
    window.resize(window.sizeHint())
    _keep_on_screen(window, available)


def _invalidate(layout: QLayout) -> None:
    for index in range(layout.count()):
        item = layout.itemAt(index)
        nested = None if item is None else item.layout()
        if nested is not None:
            _invalidate(nested)
    layout.invalidate()


def _refresh_layouts(widget: QWidget, window: QWidget) -> None:
    """Drop cached size hints from a widget up to its window; Qt does so only later."""
    parent = widget.parentWidget()
    while parent is not None:
        layout = parent.layout()
        if layout is not None:
            _invalidate(layout)
        parent.updateGeometry()
        if parent is window:
            return
        parent = parent.parentWidget()


def _keep_on_screen(window: QWidget, available: QRect) -> None:
    if not window.isVisible():
        frame = QRect(0, 0, window.width() + FRAME_WIDTH, window.height() + FRAME_HEIGHT)
        frame.moveCenter(available.center())
        window.move(frame.topLeft())
        return
    frame = window.frameGeometry()
    x = max(available.left(), min(frame.x(), available.right() + 1 - frame.width()))
    y = max(available.top(), min(frame.y(), available.bottom() + 1 - frame.height()))
    if (x, y) != (frame.x(), frame.y()):
        window.move(x, y)
