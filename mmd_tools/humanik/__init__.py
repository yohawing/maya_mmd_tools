"""HumanIK retargeting between MMD models and other characters.

The public classes load on first use, so that checks which need one small module do not load the session.
"""

from importlib import import_module


_EXPORT_MODULES = {
    "HumanIkSession": ".session",
    "HumanIkBinding": ".session",
    "HumanIkTargetPreview": ".preview",
    "HumanIkBakeResult": ".bake",
    "HumanIkControlRigBakeResult": ".control_rig",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str):
    """Load a public class when a caller asks for it."""
    if name not in _EXPORT_MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(_EXPORT_MODULES[name], __name__), name)
