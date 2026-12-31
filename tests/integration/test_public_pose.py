"""Maya checks for morph weights, poses and leg IK called from Python."""
import json
from pathlib import Path

from maya import cmds

from mmd_tools.core.mmd_control_rig_builder import build_mmd_control_rig
from mmd_tools.core.mmd_control_rig_motion import activate_mmd_control_rig
from mmd_tools.core.morph_weights import get_morph_weight_plugs
from mmd_tools.io import import_model
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]


class TestPublicPose(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        cmds.undoInfo(state=True)
        self._load("yw_test_model_control_rig_bone_morph.pmx")

    def _load(self, name):
        cmds.file(new=True, force=True)
        self.root = import_model(str(ROOT / "tests/data" / name)).model_root
        self.joints = {
            cmds.getAttr(f"{joint}.mmd_bone_name"): joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
        }

    def _build_control_rig(self):
        build_mmd_control_rig(self.root)
        activate_mmd_control_rig(self.root)

    def test_morph_weight_plugs_drive_the_model(self):
        self._load("test_morph_model.pmx")
        blend_shape = cmds.ls(type="blendShape")[0]
        names = json.loads(cmds.getAttr(f"{blend_shape}.mmd_blendshape_morph_names_json"))
        weight, entry = next(iter(names.items()))
        (plug,) = get_morph_weight_plugs(self.root, entry["name"])
        self.assertIn(".inputWeight[", plug)
        cmds.setAttr(plug, 0.5)
        self.assertAlmostEqual(cmds.getAttr(f"{blend_shape}.weight[{weight}]"), 0.5)

        # Without a controller the morph's own targets hold the weight.
        cmds.delete(plug.split(".")[0])
        plugs = get_morph_weight_plugs(self.root, entry["name"])
        self.assertIn(f"{blend_shape}.weight[{weight}]", plugs)
        with self.assertRaises(ValueError):
            get_morph_weight_plugs(self.root, "missing")
