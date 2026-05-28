"""
human_rpa — Human-like Playwright automation with WindMouse trajectories.

The algorithm layer (WindMouseConfig, generate_mouse_path) has no external
dependencies and is always importable.  The Playwright layer (HumanRPA,
RpaConfig, human_move, …) is only imported when playwright is available.

Minimal import (no playwright needed)::

    from human_rpa.wind_mouse import WindMouseConfig, generate_mouse_path

Full import (requires playwright)::

    from human_rpa import HumanRPA, RpaConfig, WindMouseConfig
"""

# Algorithm layer — pure Python, no external deps
from .wind_mouse import WindMouseConfig, generate_mouse_path

__all__ = [
    "WindMouseConfig",
    "generate_mouse_path",
]

# Playwright layer — optional; only available when playwright is installed
try:
    from .rpa import HumanRPA, RpaConfig
    from .actions import human_move, human_click, human_type, human_scroll

    __all__ += [
        "HumanRPA",
        "RpaConfig",
        "human_move",
        "human_click",
        "human_type",
        "human_scroll",
    ]
except ImportError:
    pass
