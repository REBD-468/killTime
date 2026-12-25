import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from minesweeper.main import create_application
from minesweeper.ui.main_window import MainWindow


def test_application_and_main_window_can_be_created() -> None:
    application = create_application([])
    window = MainWindow()

    assert application.applicationName() is not None
    assert window.windowTitle() == "经典扫雷"
    assert window.centralWidget() is not None
    assert window.board.rows == 9
    assert window.board.columns == 9
    assert window.mine_counter_text == "010"

    window.show()
    application.processEvents()
    assert window.isVisible()
    window.close()
