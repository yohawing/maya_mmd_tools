"""Mirror Pose on bones whose keys live on the VMD animation layer."""

from pathlib import Path
from types import SimpleNamespace

from maya import cmds

from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.ui.mirror_actions import MirrorActionError, MirrorPoseTransaction
from mmd_tools.ui.presenters.animation_presenter import AnimationPresenter
from tests.common.maya_test_base import MayaTestBase

DATA = Path(__file__).resolve().parents[1] / "data"
LAYER = "VMD_Motion"
TRANSLATE = ("translateX", "translateY", "translateZ")
ROTATE = ("rotateX", "rotateY", "rotateZ")


class TestMirrorPoseAfterMotion(MayaTestBase):
    def setUp(self):
        super().setUp()
        cmds.undoInfo(state=True)
        self._load_model()

    def _load_model(self, **options):
        options = {"setup_rig": True, "import_physics": False, **options}
        import_mmd_file(str(DATA / "yw_test_model.pmx"), options=options)
        self.root = cmds.ls("*.mmd_model_name", objectsOnly=True, long=True)[0]
        self.joints = {
            cmds.getAttr(f"{joint}.mmd_bone_name"): joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
        }

    def _presenter(self):
        presenter = AnimationPresenter.__new__(AnimationPresenter)
        presenter.maya_adapter = MayaCmdsAdapter()
        presenter.app_state = SimpleNamespace(current_model_root=self.root)
        presenter._bone_name_to_joint = self.joints
        presenter._all_model_joints = list(self.joints.values())
        return presenter

    def _import_motion(self):
        import_mmd_file(
            str(DATA / "yw_test_model_control_rig_vmd.vmd"),
            options={"pmx_path": str(DATA / "yw_test_model.pmx"), "bake_motion": False, "target_model": self.root},
        )
        cmds.currentTime(10)

    def _mirror(self, name, node=None):
        presenter = self._presenter()
        cmds.select(node or self.joints[name], replace=True)
        mappings, _owner, model_uuid = presenter._mirror_mappings_for_selection()
        return MirrorPoseTransaction(
            presenter.maya_adapter, model_root=self.root, model_uuid=model_uuid, mappings=mappings
        ).apply()

    def _values(self, name, channels=TRANSLATE + ROTATE):
        return [cmds.getAttr(f"{self.joints[name]}.{channel}") for channel in channels]

    def _assert_close(self, actual, expected):
        for left, right in zip(actual, expected):
            self.assertAlmostEqual(left, right, places=3)

    def _at(self, name, frame):
        cmds.currentTime(frame)
        return self._values(name)

    def test_keys_the_motion_layer_on_the_current_frame_only(self):
        self._import_motion()
        foot, target = self.joints["左足ＩＫ"], self.joints["右足ＩＫ"]
        self.assertTrue(cmds.animLayer(LAYER, query=True, findCurveForPlug=f"{target}.translateX"))
        curve = cmds.animLayer(LAYER, query=True, findCurveForPlug=f"{target}.translateX")[0]
        frames = [frame for frame in cmds.keyframe(curve, query=True) if frame != 10]
        self.assertTrue(frames)
        others = [self._at("右足ＩＫ", frame) for frame in frames]
        before = self._at("右足ＩＫ", 10)
        cmds.setAttr(f"{foot}.translateY", cmds.getAttr(f"{foot}.translateY") + 2.0)
        cmds.setAttr(f"{foot}.rotate", 10, 20, 30)
        height = cmds.getAttr(f"{foot}.translateY")

        self.assertEqual(self._mirror("左足ＩＫ"), 1)
        mirrored = self._values("右足ＩＫ")
        self._assert_close((mirrored[1], *mirrored[3:]), (height, 10, -20, -30))
        cmds.undo()
        self._assert_close(self._values("右足ＩＫ"), before)
        cmds.redo()

        for frame, expected in zip(frames, others):
            self._assert_close(self._at("右足ＩＫ", frame), expected)
        self._assert_close(self._at("右足ＩＫ", 10), mirrored)

    def test_refuses_a_locked_or_muted_layer(self):
        self._import_motion()
        cmds.setAttr(f"{self.joints['左足ＩＫ']}.rotate", 10, 20, 30)
        for flag, message in (("mute", "is muted"), ("lock", "is locked")):
            with self.subTest(flag=flag):
                cmds.animLayer(LAYER, edit=True, **{flag: True})
                before = self._values("右足ＩＫ")
                with self.assertRaisesRegex(MirrorActionError, message):
                    self._mirror("左足ＩＫ")
                self._assert_close(self._values("右足ＩＫ"), before)
                cmds.animLayer(LAYER, edit=True, **{flag: False})

    def test_target_stays_attached_when_the_body_has_moved(self):
        attached = self._values("右腕", TRANSLATE)
        cmds.setAttr(f"{self.joints['センター']}.translateX", 5)
        cmds.setAttr(f"{self.joints['上半身']}.rotate", 10, 40, 5)
        cmds.setAttr(f"{self.joints['左腕']}.rotate", 10, 20, 30)

        self.assertEqual(self._mirror("左腕"), 1)

        self._assert_close(self._values("右腕", TRANSLATE), attached)
        self._assert_close(self._values("右腕", ROTATE), (10, -20, -30))

    def test_solver_result_is_not_written_to_the_opposite_control(self):
        cmds.file(new=True, force=True)
        self._load_model(create_mmd_control_rig=True)
        presenter = self._presenter()
        source, target = (presenter._preferred_rig_control(self.joints[name]) for name in ("左ひじ", "右ひじ"))
        # Stand in for an IK, append or morph node between the control and its joint.
        for channel in ROTATE:
            plug = f"{self.joints['左ひじ']}.{channel}"
            for driver in cmds.listConnections(plug, source=True, destination=False, plugs=True) or []:
                cmds.disconnectAttr(driver, plug)
        cmds.setAttr(f"{self.joints['左ひじ']}.rotate", 0, 40, 0)

        self._mirror("左ひじ", source)

        self._assert_close(cmds.getAttr(f"{target}.rotate")[0], (0, 0, 0))
