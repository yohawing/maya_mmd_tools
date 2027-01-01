"""The MMD Control Rig: setup, IK/FK, bake and restore.

The public functions load on first use, so that importing one helper module does not load the whole rig.
"""

from importlib import import_module


_EXPORT_MODULES = {
    "setup_mmd_control_rig": ".motion",
    "bake_mmd_control_rig": ".motion",
    "restore_mmd_control_rig": ".motion",
    "restore_and_remove_mmd_control_rig": ".motion",
    "inspect_mmd_control_rig": ".builder",
    "MmdControlRigBuildResult": ".builder",
    "read_control_joints": ".builder",
    "bake_rig_range": ".range_bake",
    "bake_limbs": ".range_bake",
    "enable_arm_ik": ".arm_ik",
    "disable_arm_ik": ".arm_ik",
    "inspect_arm_ik": ".arm_ik",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str):
    """Load a public function or class when a caller asks for it."""
    if name not in _EXPORT_MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(_EXPORT_MODULES[name], __name__), name)
