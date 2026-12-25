"""Editing imported bones that carry a fixed or local axis."""

from dataclasses import replace
from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_bone_authoring import apply_bone_value_patch
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.core.constants import ATTR_MMD_BONE_INDEX, ATTR_MMD_FIXED_AXIS, ATTR_MMD_LOCAL_X_AXIS
from mmd_tools.core.model_authoring_spec import MmdBoneSpec
from mmd_tools.core.pmx_data.bone import PmxBoneFlag
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

FIXTURE = Path(__file__).resolve().parents[1] / "data" / "for_unit_test" / "test_fix_axis.pmx"


class TestImportedBoneAxisEdit(MayaTestBase):
    def test_axis_of_imported_bone_can_be_edited(self):
        root = import_mmd_file(str(FIXTURE), options={"setup_rig": False})
        root = cmds.ls(root, long=True)[0]
        joints = cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)
        for attr, field, flag in (
            (ATTR_MMD_FIXED_AXIS, "fixed_axis", PmxBoneFlag.AXIS_FIXED),
            (ATTR_MMD_LOCAL_X_AXIS, "local_axis_x", PmxBoneFlag.LOCAL_AXIS),
        ):
            joint = next(j for j in joints if cmds.attributeQuery(attr, node=j, exists=True))
            old = MmdBoneSpec(
                index=cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_INDEX}"),
                name="bone",
                flags=int(flag),
                binding_identity=joint,
                **{field: (1.0, 0.0, 0.0)},
            )
            apply_bone_value_patch(
                root, old, replace(old, **{field: (0.0, 1.0, 0.0)}), MayaCmdsAdapter()
            )
            self.assertEqual(cmds.getAttr(f"{joint}.{attr}")[0], (0.0, 1.0, 0.0))
