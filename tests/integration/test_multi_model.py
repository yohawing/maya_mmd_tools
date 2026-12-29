"""Operations on one model must work when another model is in the scene."""

from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig, read_mmd_control_rig_metadata
from mmd_tools.core.mmd_control_rig_motion import enter_mmd_control_rig_edit
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

MODEL = str(Path(__file__).resolve().parents[1] / "data" / "mmt_test_model.pmx")


class TestMultiModel(MayaTestBase):
    """Two models share bone and control names."""

    def test_second_model_can_be_set_up(self):
        roots = [import_mmd_file(MODEL, options={"setup_rig": True, "import_physics": False}) for _ in range(2)]
        for root in roots:
            build_mmd_control_rig(root)
            enter_mmd_control_rig_edit(root)
        for root in roots:
            metadata = read_mmd_control_rig_metadata(root)
            self.assertEqual(metadata["state"], "EDIT")
            group = cmds.ls(metadata["controlGroupUuid"], long=True)[0]
            for uuid in metadata["controls"].values():
                self.assertTrue(cmds.ls(uuid, long=True)[0].startswith(group + "|"))

    def test_broken_rig_does_not_block_motion_import_on_another_model(self):
        motion = str(Path(MODEL).with_name("yw_test_model_control_rig_vmd.vmd"))
        model = str(Path(MODEL).with_name("yw_test_model.pmx"))
        roots = [import_mmd_file(model, options={"setup_rig": True, "import_physics": False}) for _ in range(2)]
        for root in roots:
            build_mmd_control_rig(root)
            enter_mmd_control_rig_edit(root)
        journal = read_mmd_control_rig_metadata(roots[0])["journal"]["channels"]
        row = next(row for row in journal if "translateBaseline" in row)
        cmds.delete(cmds.ls(row["controlRef"]["nodeUuid"], long=True)[0])
        before = len(cmds.ls(type="animCurve"))
        self.assertTrue(import_mmd_file(motion, options={"target_model": roots[1], "pmx_path": model}))
        self.assertGreater(len(cmds.ls(type="animCurve")), before)
