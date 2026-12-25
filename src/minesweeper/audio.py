"""Non-blocking sound effects for accepted game actions."""

from importlib.resources import files
from typing import Protocol

from PySide6.QtCore import QObject, QUrl
from PySide6.QtMultimedia import QSoundEffect


class SoundPlayer(Protocol):
    """Injectable audio boundary used by the main window."""

    def play(self, event: str) -> None: ...


class QtSoundPlayer(QObject):
    """Preload and play packaged WAV effects without blocking the UI."""

    EVENTS = ("reveal", "flag", "win", "loss")

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        sound_root = files("minesweeper.assets.sounds")
        self._effects: dict[str, QSoundEffect] = {}
        for event in self.EVENTS:
            effect = QSoundEffect(self)
            resource = sound_root.joinpath(f"{event}.wav")
            effect.setSource(QUrl.fromLocalFile(str(resource)))
            effect.setVolume(0.35)
            self._effects[event] = effect

    def play(self, event: str) -> None:
        effect = self._effects.get(event)
        if effect is not None:
            effect.play()
