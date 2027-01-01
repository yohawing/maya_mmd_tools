"""Rules a model's display frames must follow."""

import copy

import pytest

from mmd_tools.core.display_frame_metadata import display_frames_error

FRAMES = [
    {"name": "Root", "name_english": "Root", "special_flag": 1, "elements": [{"type": 0, "index": 0}]},
    {"name": "表情", "name_english": "Exp", "special_flag": 1, "elements": [{"type": 1, "index": 0}]},
    {"name": "腕", "name_english": "", "special_flag": 0, "elements": [{"type": 0, "index": 1}]},
]


def _edited(index, **values):
    frames = copy.deepcopy(FRAMES)
    frames[index].update(values)
    return frames


@pytest.mark.parametrize(
    "frames, message",
    (
        (FRAMES, ""),
        ([], "At least one display frame"),
        (_edited(2, name=" "), "Display frame 3 requires a name"),
        (_edited(0, name="Custom", name_english="Custom"), "Root and facial"),
        (_edited(1, special_flag=0), "Root and facial"),
        (_edited(0, elements=[]), "at least one bone"),
        (_edited(1, elements=[{"type": 0, "index": 0}]), "only morphs"),
        (_edited(2, elements=[{"type": 0, "index": 999}]), "Display frame 3 contains a missing bone index: 999"),
        (_edited(2, elements=[{"type": 1, "index": 5}]), "missing morph index: 5"),
    ),
)
def test_display_frames_error(frames, message):
    error = display_frames_error(frames, {0, 1}, {0})
    assert error == message if not message else message in error
