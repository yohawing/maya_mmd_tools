"""Settings of the MMD Render viewport renderer."""

import os
from pathlib import Path

from maya import cmds


def set_render_shader(path=None) -> None:
    """Draw MMD Render with another ``.fx`` file, in every panel, until Maya closes.

    None goes back to the default shader. Pass the same file again after editing it. If the file cannot be used, the
    shader in use stays. Needs the DirectX 11 viewport.

    Raises:
        ValueError: The file is missing or does not compile. The message has the compiler error.
        RuntimeError: MMD Render is not available.
    """
    command = getattr(cmds, "mmdOrderedRenderWitness", None)
    if command is None:
        raise RuntimeError("MMD Render needs the MMD Tools plug-in and the DirectX 11 viewport")
    shader = ""
    if path is not None:
        shader = Path(os.path.abspath(os.fspath(path))).as_posix()
        if not os.path.isfile(shader):
            raise ValueError(f"Shader file not found: {shader}")
    error = command(shader=shader)
    if error:
        raise ValueError(error)
