"""Copy, paste, reset and mirror poses, and switch the leg IK of a model.

The public functions load on first use, so that importing one helper module does not load the others.
"""

from importlib import import_module


_EXPORT_MODULES = {
    "copy_pose": ".actions",
    "paste_pose": ".actions",
    "reset_pose": ".actions",
    "mirror_pose": ".actions",
    "PoseTransform": ".actions",
    "inspect_leg_ik": ".leg_ik",
    "set_leg_ik_enabled": ".leg_ik",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str):
    """Load a public function or class when a caller asks for it."""
    if name not in _EXPORT_MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(_EXPORT_MODULES[name], __name__), name)
