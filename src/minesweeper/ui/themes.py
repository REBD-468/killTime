"""Central visual themes for the desktop interface."""

from dataclasses import dataclass
from typing import Final

from minesweeper.persistence import CLASSIC_THEME, DARK_THEME


@dataclass(frozen=True, slots=True)
class Theme:
    name: str
    panel: str
    raised: str
    revealed: str
    text: str
    counter_background: str
    counter_text: str
    light_border: str
    dark_border: str
    mine: str
    wrong_flag: str
    exploded: str
    accent: str
    number_colors: dict[int, str]


CLASSIC: Final = Theme(
    name=CLASSIC_THEME,
    panel="#c0c0c0",
    raised="#c0c0c0",
    revealed="#c0c0c0",
    text="#101010",
    counter_background="#101010",
    counter_text="#ff2020",
    light_border="#ffffff",
    dark_border="#707070",
    mine="#c0c0c0",
    wrong_flag="#ffd5d5",
    exploded="#ff3030",
    accent="#ffff80",
    number_colors={
        1: "#0000ff",
        2: "#008000",
        3: "#ff0000",
        4: "#000080",
        5: "#800000",
        6: "#008080",
        7: "#000000",
        8: "#666666",
    },
)

DARK: Final = Theme(
    name=DARK_THEME,
    panel="#25272b",
    raised="#36393f",
    revealed="#24262a",
    text="#f1f1f1",
    counter_background="#080909",
    counter_text="#ff5a5a",
    light_border="#6a6f78",
    dark_border="#111214",
    mine="#3d4046",
    wrong_flag="#682f38",
    exploded="#d73737",
    accent="#d49a24",
    number_colors={
        1: "#6aa9ff",
        2: "#72d68b",
        3: "#ff7272",
        4: "#a4a8ff",
        5: "#ff9ea5",
        6: "#66d9d2",
        7: "#f4f4f4",
        8: "#b7bcc5",
    },
)

THEMES: Final = {CLASSIC.name: CLASSIC, DARK.name: DARK}


def get_theme(name: str) -> Theme:
    return THEMES.get(name, CLASSIC)
