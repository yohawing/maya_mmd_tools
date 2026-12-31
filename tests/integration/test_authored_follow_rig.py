"""作成モデルの回転付与と、骨モーション読込時の解除を検証する。"""

from pathlib import Path
import tempfile
from unittest.mock import patch

import maya.cmds as cmds

from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.adapters.maya_vmd_prepare_backend import create_maya_bake_timeline_vmd_action
from mmd_tools.converters.authored_follow_rig import build_authored_follow_rig, remove_authored_follow_rig
from mmd_tools.converters.bone_morph_runtime import build_bone_morph_graph, resolve_owned_bone_morph_base_routes
from mmd_tools.converters.vmd_converter import VmdConverter
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.core.humanik_retarget import HumanIkImportLock
from mmd_tools.core.model_registry import REGISTRY_CATEGORY_MORPH, get_model_registry, register_model_members
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_plugin_setup import load_mmd_tools_plugin
from tests.common.maya_test_base import MayaTestBase
from tests.integration import test_vmd_authored_scene_derived_bones as derived
from tests.integration import test_bone_morph_runtime as bone_morph
from tests.integration.test_ik_animation_layers import add_joint_layer
from tests.integration.test_pose_layers import curve_snapshot, select_layer

LEG = ("左足", "左ひざ", "左足首")


def _create(name):
    return MayaModelTemplateInitializer(MayaCmdsAdapter(cmds_module=cmds)).create(
        "pmx20-semistandard-v1", name, name
    ).root


def _appends():
    return cmds.ls(type="mmdAppend") or []


def _input(plug):
    return cmds.connectionInfo(plug, sourceFromDestination=True)


class TestAuthoredFollowRig(MayaTestBase):
    _joint = derived.TestVmdAuthoredSceneDerivedBones._joint

    def setUp(self):
        super().setUp()
        load_mmd_tools_plugin(Path(__file__).resolve().parents[2], cmds_module=cmds)
        self.root = _create("Authored")

    def _assert_follow(self, angle):
        for index, name in enumerate(LEG):
            source = self._joint(name)
            target = self._joint(name + "D")
            rotation = (angle + index, -5 + index, 3 + index)
            cmds.setAttr(f"{source}.rotate", *rotation)
            for actual, expected in zip(cmds.getAttr(f"{target}.rotate")[0], rotation):
                self.assertAlmostEqual(actual, expected, delta=1e-4, msg=name)

    def test_rotation_only_follow_before_and_after_translation(self):
        self.assertEqual(len(_appends()), 24)
        self.assertFalse(cmds.ls(type="mmdCcdIk"))
        for node in _appends():
            self.assertTrue(cmds.getAttr(f"{node}.affectRotation"))
            self.assertFalse(cmds.getAttr(f"{node}.affectTranslation"))
            self.assertTrue(cmds.getAttr(f"{node}.mmd_authored_follow"))
        self._assert_follow(20)
        for name in ("左足", "左足D"):
            cmds.move(1, 2, 3, self._joint(name), relative=True, worldSpace=True)
        self._assert_follow(-15)

    def test_rotation_and_creation_undo_redo(self):
        source = self._joint("左足")
        target = self._joint("左足D")
        cmds.setAttr(f"{source}.rotateX", 30)
        self.assertAlmostEqual(cmds.getAttr(f"{target}.rotateX"), 30, delta=1e-4)
        cmds.undo()
        self.assertAlmostEqual(cmds.getAttr(f"{target}.rotateX"), 0, delta=1e-4)
        cmds.undo()
        self.assertFalse(cmds.objExists(self.root))
        self.assertFalse(_appends())
        cmds.redo()
        self.assertEqual(len(_appends()), 24)
        self._assert_follow(10)

    def test_follow_after_reopening_scene(self):
        with tempfile.TemporaryDirectory() as directory:
            for ext, kind in (("ma", "mayaAscii"), ("mb", "mayaBinary")):
                with self.subTest(ext=ext):
                    path = str(Path(directory) / f"model.{ext}")
                    cmds.file(rename=path)
                    cmds.file(save=True, type=kind, force=True)
                    cmds.file(new=True, force=True)
                    cmds.file(path, open=True, force=True)
                    self.assertEqual(len(_appends()), 24)
                    self._assert_follow(12 if ext == "ma" else -21)

    def test_rebuild_twice(self):
        for angle in (10, 20):
            nodes = build_authored_follow_rig(self.root)
            self.assertEqual(len(nodes), 24)
            self.assertCountEqual(nodes, _appends())
            self._assert_follow(angle)

    def test_remove_preserves_curve_and_unconnected_base_rotation(self):
        target = self._joint("左足D")
        node = _input(f"{target}.rotateX").split(".")[0]
        cmds.setAttr(f"{self._joint('左足')}.rotateY", 30)
        cmds.setAttr(f"{node}.baseRotateY", 7)
        for frame, value in ((0, 11), (15, -17)):
            cmds.setKeyframe(f"{node}.baseRotateX", time=frame, value=value)
        curve = _input(f"{node}.baseRotateX")
        self.assertTrue(curve)
        self.assertNotAlmostEqual(cmds.getAttr(f"{target}.rotateY"), 7, delta=1e-4)

        build_authored_follow_rig(self.root)
        self.assertEqual(remove_authored_follow_rig(self.root), 24)
        self.assertFalse(_appends())
        self.assertEqual(_input(f"{target}.rotateX"), curve)
        self.assertAlmostEqual(cmds.getAttr(f"{target}.rotateY"), 7, delta=1e-4)
        for frame, expected in ((0, 11), (15, -17)):
            self.assertAlmostEqual(cmds.getAttr(f"{target}.rotateX", time=frame), expected, delta=1e-4)

    def test_remove_preserves_layer_input(self):
        target = self._joint("左足D")
        node = _input(f"{target}.rotateZ").split(".")[0]
        base = f"{node}.baseRotateZ"
        layer = cmds.animLayer("FootLayer", attribute=base)
        cmds.currentTime(15)
        cmds.setKeyframe(base, animLayer=layer, time=15, value=13, noResolve=True)
        self.assertAlmostEqual(cmds.getAttr(base, time=15), 13, delta=1e-4)
        source = _input(base)
        self.assertTrue(cmds.nodeType(source.split(".")[0]).startswith("animBlendNode"))

        remove_authored_follow_rig(self.root)
        self.assertEqual(_input(f"{target}.rotateZ"), source)
        self.assertAlmostEqual(cmds.getAttr(f"{target}.rotateZ", time=15), 13, delta=1e-4)

    def test_remove_leaves_other_root_and_unmarked_append_connected(self):
        before = set(_appends())
        other = _create("Other")
        others = set(_appends()) - before
        self.assertEqual(len(others), 24)
        target = self._joint("左足D")
        plug = f"{target}.rotateX"
        source = _input(plug)
        unmarked = source.split(".")[0]
        cmds.deleteAttr(f"{unmarked}.mmd_authored_follow")

        self.assertEqual(remove_authored_follow_rig(self.root), 23)
        self.assertEqual(set(_appends()), others | {unmarked})
        self.assertEqual(_input(plug), source)
        self.root = other
        self._assert_follow(16)

    def test_humanik_refusal_preserves_follow(self):
        data = VmdData()
        frame = VmdBoneFrame()
        frame.bone_name = "左足"
        data.bone_frames.append(frame)
        lock = HumanIkImportLock(blocked="target_preview", character="Character", input_source="Source")
        with patch("mmd_tools.core.humanik_retarget.describe_humanik_import_lock", return_value=lock):
            with self.assertRaises(MMDImportException):
                VmdConverter().convert(data, target_model=self.root)
        self.assertEqual(len(_appends()), 24)
        self._assert_follow(20)

    def test_failed_vmd_import_preserves_follow(self):
        data = VmdData()
        frame = VmdBoneFrame()
        frame.bone_name = "左足"
        frame.rotation = (0.0, 0.0, 0.0, 1.0)
        data.bone_frames.append(frame)
        target = f"{self._joint('左足D')}.rotateX"
        cmds.setAttr(f"{_input(target).split('.')[0]}.baseRotateX", 7)
        # The unexported model has no PMX source, so the preflight refuses the Control Rig.
        with self.assertRaises(MMDImportException):
            VmdConverter().convert(data, target_model=self.root, create_mmd_control_rig=True)
        self.assertEqual(len(_appends()), 24)
        self.assertAlmostEqual(cmds.getAttr(target), 7, delta=1e-4)
        with patch.object(VmdConverter, "_convert_legacy_bone_frames", side_effect=RuntimeError("late failure")):
            self.assertFalse(VmdConverter().convert(data, target_model=self.root))
        self.assertEqual(len(_appends()), 24)
        self.assertAlmostEqual(cmds.getAttr(target), 7, delta=1e-4)

    def test_missing_node_type_warns_once_and_allows_creation(self):
        types = [name for name in cmds.allNodeTypes() if name != "mmdAppend"]
        with patch.object(cmds, "allNodeTypes", return_value=types), patch.object(cmds, "warning") as warning:
            root = _create("WithoutPlugin")
            self.assertTrue(cmds.objExists(root))
            warning.assert_called_once()
            warning.reset_mock()
            self.assertEqual(build_authored_follow_rig(root), [])
            warning.assert_called_once()


class TestFollowRigVmd(MayaTestBase):
    def setUp(self):
        super().setUp()
        self.scene = derived.TestVmdAuthoredSceneDerivedBones()
        self.addCleanup(self.scene.doCleanups)
        self.scene.setUp()
        self.addCleanup(self.scene.tearDown)
        self.assertEqual(len(_appends()), 24)

    def _import_with_joint_layer(self, override):
        scene = self.scene
        cmds.currentUnit(time="ntsc")
        joint = scene._joint("左足D")
        node = _input(f"{joint}.rotateX").split(".")[0]
        cmds.setAttr(f"{node}.baseRotateY", 7)
        for time, value in ((0, 11), (15, -17)):
            cmds.setKeyframe(f"{node}.baseRotateX", time=time, value=value)
        curve = _input(f"{node}.baseRotateX")
        layer = add_joint_layer(scene.root, override=override)
        blend = _input(f"{joint}.rotateX").split(".")[0]
        self.assertEqual(_input(f"{blend}.inputAX"), f"{node}.outputRotateX")
        cmds.setKeyframe(f"{joint}.rotateZ", time=30, value=5, animLayer=layer, noResolve=True)
        snapshot = curve_snapshot()
        manual = {c: snapshot[c] for c in cmds.animLayer(layer, query=True, animCurves=True)}
        self.assertTrue(manual)
        select_layer(cmds.animLayer(query=True, root=True))

        vmd = scene._vmd("foot", [("左足D", (0, 0, 0), (20, 0))])
        scene._import(vmd, use_animation_layers=True)

        self.assertFalse(_appends())
        self.assertTrue(cmds.objExists(layer))
        after = curve_snapshot()
        self.assertEqual({c: after[c] for c in manual}, manual)
        self.assertEqual(_input(f"{blend}.inputAX"), curve)
        self.assertAlmostEqual(cmds.getAttr(f"{blend}.inputAY"), 7, delta=1e-4)
        cmds.currentTime(30)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateX"), -10, delta=1e-4)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateZ"), 5, delta=1e-4)
        cmds.setAttr("VMD_Motion.mute", True)
        cmds.setAttr(f"{layer}.mute", True)
        for time, value in ((0, 11), (15, -17)):
            cmds.currentTime(time)
            self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateX"), value, delta=1e-4)

    def test_import_preserves_additive_joint_layer(self):
        self._import_with_joint_layer(override=False)

    def test_import_preserves_override_joint_layer(self):
        self._import_with_joint_layer(override=True)

    def test_import_keys_owned_bone_morph_input_on_append_target(self):
        scene = self.scene
        joint = scene._joint("左足D")
        node = _input(f"{joint}.rotateX").split(".")[0]
        offset = {
            "bone_index": cmds.getAttr(f"{joint}.mmd_bone_index"),
            "translation": [0, 0, 0],
            "rotation": derived._quaternion(10),
        }
        morph = bone_morph.TestBoneMorphRuntime()._create_bone_morph_node("foot_boneMorph", 0, [offset], scene.root)
        register_model_members(get_model_registry(scene.root), REGISTRY_CATEGORY_MORPH, [morph])
        result = build_bone_morph_graph(scene.root)
        self.assertTrue(result["success"], result)
        accumulator, = result["accumulator_nodes"]
        output = f"{accumulator}.outputRotate"
        self.assertEqual(_input(f"{node}.baseRotate"), output)

        scene._import(scene._vmd("foot", [("左足D", (0, 0, 0), (20, 0))]), use_animation_layers=False)

        self.assertFalse(_appends())
        self.assertEqual(_input(f"{joint}.rotate"), output)
        resolution = resolve_owned_bone_morph_base_routes([joint])
        self.assertFalse(resolution.blocked)
        self.assertEqual(resolution.routes[joint]["rotateX"], (accumulator, "baseRotateX"))
        keyed_input = _input(f"{accumulator}.baseRotateX")
        self.assertTrue(keyed_input)
        self.assertTrue(cmds.keyframe(keyed_input, query=True, keyframeCount=True))
        cmds.setAttr(f"{morph}.weight", 0)
        for time, value in ((0, 0), (15, -20)):
            cmds.currentTime(time)
            self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateX"), value, delta=1e-4)
        cmds.setAttr(f"{morph}.weight", 1)
        self.assertAlmostEqual(cmds.getAttr(f"{joint}.rotateX"), -30, delta=1e-4)

    def test_without_bone_frames_preserves_follow(self):
        self.scene._import(self.scene._vmd("visibility", []))
        self.assertEqual(len(_appends()), 24)
        cmds.setAttr(f"{self.scene._joint('左足')}.rotateX", 25)
        self.assertAlmostEqual(cmds.getAttr(f"{self.scene._joint('左足D')}.rotateX"), 25, delta=1e-4)

    def test_import_removes_only_authored_grants_alongside_pmx_rig(self):
        authored = set(_appends())
        pmx_root = import_mmd_file(
            str(self.scene.pmx),
            options={"setup_rig": True, "use_namespace": True, "import_physics": False},
        )
        self.assertTrue(pmx_root)
        imported = set(_appends()) - authored
        self.assertTrue(imported)
        self.assertEqual(remove_authored_follow_rig(pmx_root), 0)
        self.scene._import(self.scene._leg_motion())
        self.assertEqual(set(_appends()), imported)

    def test_bake_timeline_matches_runtime_with_live_follow(self):
        scene = self.scene
        # The runtime oracle samples the same frame numbers at VMD's fixed 30 fps.
        cmds.currentUnit(time="ntsc")
        for name, angle in zip((*LEG, "下半身"), (-30, 45, -15, 12)):
            plug = f"{scene._joint(name)}.rotateX"
            for frame, scale in ((0, 0), (15, 1), (30, -0.5)):
                cmds.setKeyframe(plug, time=frame, value=angle * scale)
        exported = str(scene.directory / "live.vmd")
        result = create_maya_bake_timeline_vmd_action().execute_one_shot(
            {
                "file_path": exported,
                "options": {
                    "target_model": scene.root,
                    "current_model_root": scene.root,
                    "frame_range": (0, 30),
                    "export_strategy": "bake_timeline",
                },
            },
            acknowledge_warnings=True,
            write_report=False,
        )
        self.assertTrue(result.succeeded, result.status_message)
        self.assertEqual(len(_appends()), 24)
        scene._assert_matches_runtime(exported)

    def _matrices(self):
        joints = cmds.listRelatives(self.scene.root, allDescendents=True, type="joint", fullPath=True)
        self.assertEqual(len(joints), 94)
        matrices = {}
        for frame in range(31):
            cmds.currentTime(frame)
            for joint in joints:
                matrices[frame, joint] = cmds.xform(joint, query=True, worldSpace=True, matrix=True)
        return matrices

    def _compare_import(self, ik_enabled):
        scene = self.scene
        vmd = scene._leg_motion(ik_enabled)
        path = str(scene.directory / "before.mb")
        cmds.setAttr(f"{scene._joint('左足')}.rotateX", 30)
        self.assertAlmostEqual(cmds.getAttr(f"{scene._joint('左足D')}.rotateX"), 30, delta=1e-4)
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaBinary", force=True)

        self.assertEqual(remove_authored_follow_rig(scene.root), 24)
        scene._import(vmd)
        expected = self._matrices()

        cmds.file(path, open=True, force=True)
        self.assertEqual(len(_appends()), 24)
        cmds.undoInfo(state=True)
        cmds.flushUndo()
        scene._import(vmd)
        self.assertFalse(_appends())
        self.assertTrue(cmds.undoInfo(query=True, state=True))
        actual = self._matrices()
        self.assertEqual(actual.keys(), expected.keys())
        for key, matrix in actual.items():
            self.assertEqual(len(matrix), 16)
            for value, reference in zip(matrix, expected[key]):
                self.assertAlmostEqual(value, reference, delta=1e-9, msg=str(key))
        while not cmds.undoInfo(query=True, undoQueueEmpty=True):
            cmds.undo()
            self.assertFalse(_appends())

    def test_import_ik_matches_manual_removal(self):
        self._compare_import(True)

    def test_import_fk_matches_manual_removal(self):
        self._compare_import(False)
