"""Rigid bodies, joints, simulation and physics controllers of a model.

The public functions load on first use, because some modules here must import without Maya.
"""

from importlib import import_module


_EXPORT_MODULES = {
    "read_rigid_bodies": ".bodies",
    "read_physics_joints": ".bodies",
    "update_rigid_body": ".bodies",
    "update_physics_joint": ".bodies",
    "create_rigid_body": ".bodies",
    "create_physics_joint": ".bodies",
    "duplicate_rigid_body": ".bodies",
    "duplicate_physics_joint": ".bodies",
    "delete_rigid_body": ".bodies",
    "delete_physics_joint": ".bodies",
    "set_physics_enabled": ".bodies",
    "is_physics_enabled": ".bodies",
    "build_physics_controls": ".controls",
    "bake_physics_controls": ".controls",
    "remove_physics_controls": ".controls",
    "inspect_physics_controls": ".controls",
    "set_group_visibility": ".controls",
    "rename_group": ".controls",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str):
    """Load a public function or class when a caller asks for it."""
    if name not in _EXPORT_MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return getattr(import_module(_EXPORT_MODULES[name], __name__), name)
