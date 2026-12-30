"""Visual Minesweeper board."""

from dataclasses import dataclass

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QMouseEvent, QPainter, QPaintEvent, QPen, QPolygonF
from PySide6.QtWidgets import QSizePolicy, QWidget

from minesweeper.core import CellState, GameStatus, Position, PublicCell, PublicGameState
from minesweeper.ui.themes import CLASSIC, Theme


@dataclass(frozen=True, slots=True)
class _Look:
    """What a cell looks like: a state name, and a color for its number or symbol."""

    state: str = "hidden"
    text: str = ""
    color: str = "#000000"


class BoardWidget(QWidget):
    """Paint a public game snapshot, scaled to the widget, and emit player requests.

    The whole board is one widget: only changed cells are repainted, and mouse presses are
    acknowledged at once.
    """

    reveal_requested = Signal(Position)
    flag_requested = Signal(Position)
    chord_requested = Signal(Position)

    CELL_SIZE = 28
    MIN_CELL_SIZE = 12
    MARGIN = 4
    HIGHLIGHT_COLOR = "#ff8c00"
    FLAG_COLOR = "#d00000"

    def __init__(
        self, rows: int, columns: int, *, theme: Theme = CLASSIC, cell_size: int = CELL_SIZE
    ) -> None:
        super().__init__()
        self.setObjectName("board")
        self._rows = rows
        self._columns = columns
        self._preferred_cell_size = cell_size
        self._theme = theme
        self._last_state: PublicGameState | None = None
        self._last_exploded: Position | None = None
        self._highlighted: Position | None = None
        self._pressed: Position | None = None
        self._looks = {
            Position(row, column): _Look() for row in range(rows) for column in range(columns)
        }
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.resize(self.sizeHint())

    @property
    def rows(self) -> int:
        return self._rows

    @property
    def columns(self) -> int:
        return self._columns

    @property
    def cell_size(self) -> int:
        """The current size of a cell, limited by the space the widget has."""
        space = 2 * self.MARGIN
        return max(
            1,
            min((self.width() - space) // self._columns, (self.height() - space) // self._rows),
        )

    @property
    def highlighted(self) -> Position | None:
        return self._highlighted

    @property
    def accepts_input(self) -> bool:
        return self._last_state is None or self._last_state.status not in {
            GameStatus.WON,
            GameStatus.LOST,
        }

    def cell_state(self, position: Position) -> str:
        """Name how a cell is drawn, such as ``hidden``, ``flagged``, or ``exploded``."""
        return self._looks[position].state

    def cell_text(self, position: Position) -> str:
        """Return the number shown on a cell, if any."""
        return self._looks[position].text

    def cell_color(self, position: Position) -> str:
        return self._looks[position].color

    def cell_rect(self, position: Position) -> QRect:
        """Return the area of a cell in widget coordinates."""
        size = self.cell_size
        origin = self._origin(size)
        return QRect(
            origin.x() + position.column * size, origin.y() + position.row * size, size, size
        )

    def position_at(self, point: QPoint) -> Position | None:
        """Return the cell under a point, or ``None`` outside the board."""
        size = self.cell_size
        offset = point - self._origin(size)
        row, column = offset.y() // size, offset.x() // size
        if 0 <= row < self._rows and 0 <= column < self._columns:
            return Position(row, column)
        return None

    def size_for(self, cell_size: int) -> QSize:
        """Return the widget size that gives cells of the given size."""
        space = 2 * self.MARGIN
        return QSize(self._columns * cell_size + space, self._rows * cell_size + space)

    @property
    def preferred_cell_size(self) -> int:
        return self._preferred_cell_size

    def set_preferred_cell_size(self, cell_size: int) -> None:
        self._preferred_cell_size = max(self.MIN_CELL_SIZE, cell_size)
        self.updateGeometry()

    def sizeHint(self) -> QSize:
        return self.size_for(self._preferred_cell_size)

    def minimumSizeHint(self) -> QSize:
        return self.size_for(self.MIN_CELL_SIZE)

    def set_highlight(self, position: Position | None) -> None:
        """Outline one cell, replacing the previous outline."""
        previous, self._highlighted = self._highlighted, position
        self._repaint_cells(previous, position)

    def set_theme(self, theme: Theme) -> None:
        """Apply a theme and redraw the latest immutable snapshot."""
        self._theme = theme
        if self._last_state is not None:
            self.render_state(self._last_state, exploded=self._last_exploded)
        self.update()

    def render_state(self, state: PublicGameState, *, exploded: Position | None = None) -> None:
        """Show an immutable snapshot, repainting only the cells that changed."""
        if state.rows != self._rows or state.columns != self._columns:
            raise ValueError("snapshot dimensions do not match board widget")

        self._last_state = state
        self._last_exploded = exploded
        if not self.accepts_input:
            self._set_pressed(None)
        for row in state.cells:
            for cell in row:
                look = self._look_of(cell, state.status, exploded)
                if self._looks[cell.position] != look:
                    self._looks[cell.position] = look
                    self._repaint_cells(cell.position)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        event.accept()
        position = self.position_at(event.position().toPoint())
        if position is None or not self.accepts_input:
            return
        if event.button() is Qt.MouseButton.LeftButton:
            self._set_pressed(position)
        elif event.button() is Qt.MouseButton.RightButton:
            self._handle_right_press(position)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        # The press follows the pointer, so a click that slides is not lost.
        if self._pressed is not None:
            position = self.position_at(event.position().toPoint())
            if position is not None:
                self._set_pressed(position)
        event.accept()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        event.accept()
        if event.button() is not Qt.MouseButton.LeftButton or self._pressed is None:
            return
        self._set_pressed(None)
        position = self.position_at(event.position().toPoint())
        if position is not None:
            self.reveal_requested.emit(position)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        """Open around a number; anywhere else this is just another fast click."""
        position = self.position_at(event.position().toPoint())
        if (
            event.button() is Qt.MouseButton.LeftButton
            and position is not None
            and self.accepts_input
            and self._looks[position].state == "revealed"
        ):
            event.accept()
            self.chord_requested.emit(position)
            return
        self.mousePressEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:
        size = self.cell_size
        origin = self._origin(size)
        painter = QPainter(self)
        font = QFont("Consolas")
        font.setBold(True)
        font.setPixelSize(max(6, round(size * 0.6)))
        painter.setFont(font)
        area = event.region()
        dirty = area.boundingRect().translated(-origin)
        for row in range(max(0, dirty.top() // size), min(self._rows, dirty.bottom() // size + 1)):
            for column in range(
                max(0, dirty.left() // size), min(self._columns, dirty.right() // size + 1)
            ):
                rect = QRect(origin.x() + column * size, origin.y() + row * size, size, size)
                if area.intersects(rect):
                    self._paint_cell(painter, rect, Position(row, column))
        painter.setPen(QColor(self._theme.dark_border))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(
            origin.x() - 1, origin.y() - 1, self._columns * size + 1, self._rows * size + 1
        )

    def _paint_cell(self, painter: QPainter, rect: QRect, position: Position) -> None:
        theme, look = self._theme, self._looks[position]
        raised = look.state in {"hidden", "flagged"}
        if raised and position != self._pressed:
            self._paint_raised(painter, rect)
        else:
            background = {
                "mine": theme.mine,
                "wrong-flag": theme.wrong_flag,
                "exploded": theme.exploded,
            }.get(look.state, theme.revealed)
            painter.fillRect(rect, QColor(theme.dark_border))
            painter.fillRect(rect.adjusted(0, 0, -1, -1), QColor(background))

        if look.state == "flagged":
            self._paint_flag(painter, rect)
        elif look.state in {"mine", "exploded", "wrong-flag"}:
            self._paint_mine(painter, rect, crossed=look.state == "wrong-flag")
        elif look.text:
            painter.setPen(QColor(look.color))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, look.text)
        if position == self._highlighted:
            width = max(2, rect.width() // 9)
            painter.setPen(
                QPen(
                    QColor(self.HIGHLIGHT_COLOR),
                    width,
                    Qt.PenStyle.SolidLine,
                    Qt.PenCapStyle.SquareCap,
                    Qt.PenJoinStyle.MiterJoin,
                )
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            inset = width // 2
            painter.drawRect(rect.adjusted(inset, inset, -width + inset, -width + inset))

    def _paint_raised(self, painter: QPainter, rect: QRect) -> None:
        edge = max(1, round(rect.width() * 3 / self.CELL_SIZE))
        left, top, right, bottom = (
            rect.x(),
            rect.y(),
            rect.x() + rect.width(),
            rect.y() + rect.height(),
        )
        painter.setPen(Qt.PenStyle.NoPen)
        painter.fillRect(rect, QColor(self._theme.dark_border))
        painter.setBrush(QColor(self._theme.light_border))
        painter.drawPolygon(
            QPolygonF(
                [
                    QPointF(left, top),
                    QPointF(right, top),
                    QPointF(right - edge, top + edge),
                    QPointF(left + edge, bottom - edge),
                    QPointF(left, bottom),
                ]
            )
        )
        painter.fillRect(rect.adjusted(edge, edge, -edge, -edge), QColor(self._theme.raised))

    def _paint_flag(self, painter: QPainter, rect: QRect) -> None:
        def at(x: float, y: float) -> QPointF:
            return QPointF(rect.x() + rect.width() * x, rect.y() + rect.height() * y)

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._theme.text))
        painter.drawRect(QRectF(at(0.53, 0.22), at(0.6, 0.72)))
        painter.drawRect(QRectF(at(0.32, 0.7), at(0.74, 0.79)))
        painter.setBrush(QColor(self.FLAG_COLOR))
        painter.drawPolygon(QPolygonF([at(0.6, 0.2), at(0.6, 0.52), at(0.26, 0.36)]))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    def _paint_mine(self, painter: QPainter, rect: QRect, *, crossed: bool) -> None:
        size = rect.width()
        center = QRectF(rect).center()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor("#000000"), max(1.0, size * 0.07)))
        reach, diagonal = size * 0.34, size * 0.24
        for x, y in ((reach, 0), (0, reach), (diagonal, diagonal), (diagonal, -diagonal)):
            painter.drawLine(center - QPointF(x, y), center + QPointF(x, y))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#000000"))
        painter.drawEllipse(center, size * 0.23, size * 0.23)
        painter.setBrush(QColor("#ffffff"))
        painter.drawEllipse(center - QPointF(size * 0.08, size * 0.08), size * 0.05, size * 0.05)
        if crossed:
            painter.setPen(QPen(QColor(self.FLAG_COLOR), max(1.5, size * 0.1)))
            painter.drawLine(center - QPointF(reach, reach), center + QPointF(reach, reach))
            painter.drawLine(center - QPointF(reach, -reach), center + QPointF(reach, -reach))
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

    def _look_of(self, cell: PublicCell, status: GameStatus, exploded: Position | None) -> _Look:
        if status is GameStatus.LOST and cell.terminal_has_mine is True:
            return _Look("exploded" if cell.position == exploded else "mine")
        if cell.state is CellState.FLAGGED:
            wrong = status is GameStatus.LOST and cell.terminal_has_mine is False
            return _Look("wrong-flag" if wrong else "flagged")
        if cell.state is CellState.REVEALED:
            if cell.adjacent_mines:
                number = cell.adjacent_mines
                return _Look("revealed", str(number), self._theme.number_colors[number])
            return _Look("revealed")
        return _Look()

    def _handle_right_press(self, position: Position) -> None:
        """Open the neighbors of a revealed number; otherwise toggle a flag."""
        if self._looks[position].text:
            self.chord_requested.emit(position)
        else:
            self.flag_requested.emit(position)

    def _set_pressed(self, position: Position | None) -> None:
        if position != self._pressed:
            previous, self._pressed = self._pressed, position
            self._repaint_cells(previous, position)

    def _repaint_cells(self, *positions: Position | None) -> None:
        for position in positions:
            if position is not None:
                self.update(self.cell_rect(position))

    def _origin(self, cell_size: int) -> QPoint:
        """Center the cells in the space that is left over."""
        return QPoint(
            (self.width() - cell_size * self._columns) // 2,
            (self.height() - cell_size * self._rows) // 2,
        )
