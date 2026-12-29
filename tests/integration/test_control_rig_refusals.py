"""Control Rig refusals through Maya scene operations and localized status labels."""

from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock, patch

from maya import cmds

from mmd_tools.core import mmd_control_rig_arm_bake as arm_bake
from mmd_tools.core import mmd_control_rig_arm_ik as arm_ik
from mmd_tools.core import mmd_control_rig_leg_bake as leg_bake
from mmd_tools.core import mmd_control_rig_motion as motion
from mmd_tools.core import secondary_bone_controls as secondary
from mmd_tools.core.mmd_control_rig_arm_ik import bake_arm_fk_to_ik, disable_arm_ik, enable_arm_ik, inspect_arm_ik
from mmd_tools.core.mmd_control_rig_builder import (
    MmdControlRigBuildError, build_mmd_control_rig, read_mmd_control_rig_metadata,
)
from mmd_tools.core.mmd_control_rig_range import bake_limbs
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.ui.control_rig_manager import ControlRigManagerWindow
from mmd_tools.ui.presenters.animation_presenter import AnimationPresenter, _arm_ik_states_from_metadata
from mmd_tools.ui.rig_bake_dialog import BakeRequest
from mmd_tools.ui.translations import UITranslator
from tests.common.maya_test_base import MayaTestBase
from tests.integration.test_control_rig_arm_ik import ROOT, create_arm_case
from tests.integration.test_control_rig_leg_bake import _leg_case
from tests.integration.test_mmd_time_editor import VMD, VMD_OPTIONS, import_model
from tests.integration.test_pose_layers import curve_snapshot


def scene_state(root):
    metadata = read_mmd_control_rig_metadata(root)
    layers = {
        layer: (sorted(cmds.animLayer(layer, query=True, attribute=True) or []),
                [cmds.getAttr(layer + "." + attr) for attr in ("weight", "mute", "solo", "lock", "override")])
        for layer in cmds.ls(type="animLayer")
    }
    nodes = list(layers) + [root]
    if metadata:
        nodes.extend(cmds.ls([item["uuid"] for item in metadata["nodes"]], long=True))
    connections = {}
    for node in nodes:
        plugs = cmds.listConnections(node, connections=True, plugs=True) or []
        connections[node] = sorted(zip(plugs[::2], plugs[1::2]))
    return curve_snapshot(), layers, connections, metadata, cmds.currentTime(query=True)


def add_layer(node, attr):
    layer = cmds.animLayer("RigEditLayer", weight=0.7)
    cmds.animLayer(layer, edit=True, attribute=node + "." + attr)
    cmds.setKeyframe(node, attribute=attr, time=3, value=1.25, animLayer=layer)
    return layer


def manager_action(root, action):
    manager = SimpleNamespace(selected_model_root=lambda: root, message_label=Mock(),
                              _translator=UITranslator.instance(), refresh=Mock(), state_changed=Mock())
    manager._set_status = ControlRigManagerWindow._set_status.__get__(manager)
    ControlRigManagerWindow.perform_action(manager, action)
    return manager.message_label.setText.call_args.args[0]


def animator_action(root, side, action, targets=None):
    presenter = AnimationPresenter.__new__(AnimationPresenter)
    presenter.app_state = SimpleNamespace(current_model_root=root)
    presenter.maya_adapter = SimpleNamespace(_cmds=cmds)
    presenter.view = SimpleNamespace(tr=UITranslator.instance().translate, status_label=Mock(), bake_btn=Mock())
    presenter._arm_ik_by_side = _arm_ik_states_from_metadata(read_mmd_control_rig_metadata(root))
    presenter._sync_ik_picker_state = Mock()
    if action == "toggle":
        presenter.on_arm_ik_toggle_clicked(side)
    else:
        if targets is None:
            targets = () if action == "bake_mmd" else (side + "_arm",)
        request = BakeRequest(root, action, targets, (1, 5), False)
        with patch("mmd_tools.ui.rig_bake_dialog.ask_bake_options", return_value=request):
            presenter.on_bake_clicked()
        presenter.view.bake_btn.setEnabled.assert_called_with(True)
    label = presenter.view.status_label
    message = label.setText.call_args.args[0]
    label.setToolTip.assert_called_with(message)
    return message


class TestControlRigRefusals(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        translator = UITranslator.instance()
        self.addCleanup(translator.set_language, translator.get_language())
        translator.set_language("ja")

    @contextmanager
    def assert_no_bake(self, root):
        before = scene_state(root)
        with (patch.object(arm_bake, "_sample_fk", wraps=arm_bake._sample_fk) as sample,
              patch.object(cmds, "currentTime", wraps=cmds.currentTime) as time,
              patch.object(cmds, "setKeyframe", wraps=cmds.setKeyframe) as keys):
            yield
        self.assertEqual(before, scene_state(root))
        moves = [call for call in time.call_args_list if call.args]
        self.assertEqual((sample.call_count, len(moves), keys.call_count), (0, 0, 0))

    def assert_layer_refusal(self, root, side, action, targets=None):
        with self.assert_no_bake(root):
            if action in ("restore", "delete"):
                message = manager_action(root, action)
            else:
                message = animator_action(root, side, action, targets)
        self.assertIn("アニメーションレイヤー", message)
        self.assertIn("先にレイヤーを統合するか削除してください", message)
        self.assertNotIn("arm IK", message)

    def test_layer_on_fk_elbow_while_ik_is_active(self):
        root, controls, _ = create_arm_case()
        enable_arm_ik(root, "right")
        row = inspect_arm_ik(root, "right")
        self.assertTrue(row["active"])
        plug = controls[1] + ".rotateZ"
        item = next(i for i in row["inputs"] if arm_ik.resolve_arm_plug(cmds, i["controlRef"]) == plug)
        output = arm_ik.resolve_arm_plug(cmds, item["outputRef"])
        self.assertTrue(cmds.isConnected(output, plug))
        self.assertEqual(row["graph"], arm_ik._graph_snapshot(cmds, row))
        frame = cmds.currentTime(query=True)
        layer = add_layer(controls[1], "rotateZ")
        writer = cmds.connectionInfo(plug, sourceFromDestination=True)
        self.assertTrue(cmds.nodeType(writer.split(".")[0]).startswith("animBlendNode"))
        self.assertIn(plug, cmds.ls(cmds.animLayer(layer, query=True, attribute=True), long=True))
        self.assertEqual(frame, cmds.currentTime(query=True))
        self.assertFalse(cmds.isConnected(output, plug))
        self.assertNotEqual(row["graph"], arm_ik._graph_snapshot(cmds, row))
        with self.assertRaises(MmdControlRigBuildError) as caught:
            inspect_arm_ik(root, "right")
        self.assertIs(type(caught.exception), MmdControlRigBuildError)
        self.assertEqual(str(caught.exception), "arm IK graph ownership or connections changed: " + output.split(".")[0])
        for action in ("toggle", "to_fk", "bake_mmd", "restore", "delete"):
            with self.subTest(action=action):
                self.assert_layer_refusal(root, "right", action)
        self.assertEqual(caught.exception.reason_code, "arm_ik_layer")

    def test_layer_added_to_fk_arm_before_creation_and_reactivation(self):
        for existing in (False, True):
            for role, channel in (("arm", "rotateX"), ("elbow", "rotateZ"), ("wrist", "rotateY"),
                                  ("arm_twist", "rotateZ"), ("wrist_twist", "rotateZ")):
                with self.subTest(existing=existing, role=role):
                    cmds.file(new=True, force=True)
                    root, _, _ = create_arm_case()
                    metadata = read_mmd_control_rig_metadata(root)
                    control = cmds.ls(metadata["controls"]["right_" + role], long=True)[0]
                    plug = control + "." + channel
                    cmds.setKeyframe(plug, time=3, value=5)
                    if existing:
                        enable_arm_ik(root, "right")
                        disable_arm_ik(root, "right")
                        row = inspect_arm_ik(root, "right")
                        self.assertFalse(row["active"])
                        self.assertTrue(row["target"])
                    self.assertEqual(cmds.nodeType(cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]),
                                     "animCurveTA")
                    layer = add_layer(control, channel)
                    self.assertIn(plug, cmds.ls(cmds.animLayer(layer, query=True, attribute=True), long=True))
                    writer = cmds.connectionInfo(plug, sourceFromDestination=True)
                    self.assertTrue(cmds.nodeType(writer.split(".")[0]).startswith("animBlendNode"))
                    for action, targets in (("toggle", None), ("to_ik", ("right_arm",)),
                                            ("to_ik", ("left_arm", "right_arm"))):
                        with self.subTest(action=action, targets=targets):
                            self.assert_layer_refusal(root, "right", action, targets)
                    with self.assert_no_bake(root), self.assertRaises(MmdControlRigBuildError) as caught:
                        bake_arm_fk_to_ik(root, "right", frame_range=(1, 5))
                    self.assertIs(type(caught.exception), MmdControlRigBuildError)
                    self.assertEqual(str(caught.exception), "arm IK requires a direct time animation curve: " + plug)
                    self.assertEqual(caught.exception.reason_code, "arm_ik_layer")

    def test_layered_foot_and_toe_reject_before_any_limb_is_sampled(self):
        for role in ("foot_ik", "toe_ik"):
            with self.subTest(role=role):
                cmds.file(new=True, force=True)
                root, controls, _ = _leg_case("right", ik=False)
                node = cmds.ls(controls[role], long=True)[0]
                plug = node + ".translateX"
                layer = add_layer(node, "translateX")
                self.assertIn(plug, cmds.ls(cmds.animLayer(layer, query=True, attribute=True), long=True))
                writer = cmds.connectionInfo(plug, sourceFromDestination=True)
                self.assertTrue(cmds.nodeType(writer.split(".")[0]).startswith("animBlendNode"))
                for targets in (("right_leg",), ("left_arm", "right_leg")):
                    with self.subTest(targets=targets):
                        self.assert_layer_refusal(root, "right", "to_ik", targets)
                with self.assert_no_bake(root), self.assertRaises(MmdControlRigBuildError) as caught:
                    leg_bake.bake_leg_fk_to_ik(root, "right", frame_range=(1, 5), cmds_module=cmds)
                self.assertIs(type(caught.exception), MmdControlRigBuildError)
                self.assertEqual(str(caught.exception), "Leg bake requires direct animation channels: " + plug)
                self.assertEqual(caught.exception.reason_code, "leg_bake_layer")

    def test_non_layer_input_and_locked_leg_keep_direct_channel_advice(self):
        root, controls, _ = _leg_case("right", ik=False)
        foot = controls["foot_ik"] + ".translateX"
        cmds.setAttr(foot, lock=True)
        with self.assert_no_bake(root):
            message = animator_action(root, "right", "to_ik", ("right_leg",))
        self.assertIn("ロック", message)
        self.assertNotIn("レイヤー", message)
        cmds.setAttr(foot, lock=False)
        driver = cmds.createNode("transform")
        cmds.connectAttr(driver + ".translateX", foot)
        with self.assert_no_bake(root):
            message = animator_action(root, "right", "to_ik", ("right_leg",))
        self.assertIn("入力接続", message)
        self.assertNotIn("レイヤー", message)
        cmds.disconnectAttr(driver + ".translateX", foot)
        self.assertTrue(leg_bake.bake_leg_fk_to_ik(root, "right", frame_range=(1, 5), cmds_module=cmds)["active"])
        cmds.connectAttr(driver + ".rotateX", controls["arm"] + ".rotateX")
        with self.assert_no_bake(root):
            message = animator_action(root, "right", "toggle")
        self.assertIn("アニメーションカーブ", message)
        self.assertNotIn("レイヤー", message)

    def test_mixed_bake_only_checks_targets_for_the_selected_direction(self):
        root, controls, _ = _leg_case("right", ik=False)
        targets = ("left_arm", "right_leg")
        bake_limbs(root, targets, to_ik=True, frame_range=(1, 5), cmds_module=cmds)
        self.assertTrue(inspect_arm_ik(root, "left")["active"])
        self.assertTrue(cmds.getAttr(controls["foot_ik"] + ".ikEnabled"))
        layer = add_layer(controls["foot_ik"], "translateX")
        bake_limbs(root, targets, to_ik=False, frame_range=(1, 5), cmds_module=cmds)
        self.assertFalse(inspect_arm_ik(root, "left")["active"])
        self.assertFalse(cmds.getAttr(controls["foot_ik"] + ".ikEnabled"))
        self.assertTrue(cmds.animLayer(layer, query=True, animCurves=True))

    def test_layer_added_to_live_wrist(self):
        root, _, _ = create_arm_case()
        wrist = enable_arm_ik(root, "right")["target"]
        layer = add_layer(wrist, "translateX")
        self.assertTrue(cmds.animLayer(layer, query=True, animCurves=True))
        for action in ("toggle", "to_fk", "bake_mmd", "restore", "delete"):
            with self.subTest(action=action):
                self.assert_layer_refusal(root, "right", action)
        with self.assertRaises(MmdControlRigBuildError) as caught:
            inspect_arm_ik(root, "right")
        self.assertIs(type(caught.exception), MmdControlRigBuildError)
        self.assertEqual(str(caught.exception), "arm IK graph ownership or connections changed: " + wrist)
        self.assertEqual(getattr(caught.exception, "reason_code", None), "arm_ik_layer")

    def test_other_layer_does_not_explain_a_changed_arm_connection(self):
        root, _, _ = create_arm_case()
        wrist = enable_arm_ik(root, "right")["target"]
        other = cmds.createNode("transform")
        add_layer(other, "translateY")
        cmds.setKeyframe(wrist, attribute="translateX", time=3, value=1.25)
        self.assertTrue(inspect_arm_ik(root, "right")["active"])
        cmds.connectAttr(wrist + ".translateX", other + ".translateX")
        before = scene_state(root)
        message = animator_action(root, "right", "toggle")
        self.assertEqual(before, scene_state(root))
        self.assertIn("接続", message)
        self.assertIn("戻", message)
        self.assertNotIn("レイヤー", message)

    def test_layered_vmd_toggle_and_bake(self):
        root, _ = import_model()
        self.assertTrue(import_mmd_file(str(VMD), options=dict(VMD_OPTIONS, target_model=root, use_animation_layers=True)))
        build_mmd_control_rig(root)
        metadata = motion.enter_mmd_control_rig_edit(root)
        _, channels, _ = motion._resolve_edit_journal(cmds, metadata)
        layered = {row["control"].split(".")[0] for row in channels if row.get("layerRoute")}
        sides = [side for side in ("right", "left") if any(
            cmds.ls(metadata["controls"][side + suffix], long=True)[0] in layered
            for suffix in ("_arm", "_elbow", "_wrist"))]
        self.assertTrue(sides)
        side = sides[0]
        for action in ("toggle", "to_ik"):
            with self.subTest(action=action):
                self.assert_layer_refusal(root, side, action)
        with patch.object(arm_bake, "_sample_fk", wraps=arm_bake._sample_fk) as sample:
            with self.assertRaises(MmdControlRigBuildError) as caught:
                bake_arm_fk_to_ik(root, side, frame_range=(1, 5))
            self.assertEqual(str(caught.exception), "arm IK does not support layered or twist control routes")
            sample.assert_not_called()
            self.assertEqual(caught.exception.reason_code, "arm_ik_layer_route")

    def test_later_layered_arm_prevents_sampling_first_arm(self):
        root, _, _ = create_arm_case()
        wrist = enable_arm_ik(root, "right")["target"]
        disable_arm_ik(root, "right")
        add_layer(wrist, "translateX")
        before = scene_state(root)
        with patch.object(cmds, "currentTime", wraps=cmds.currentTime) as time:
            with self.assertRaises(MmdControlRigBuildError):
                bake_limbs(root, ["left_arm", "right_arm"], to_ik=True, frame_range=(1, 5), cmds_module=cmds)
        self.assertEqual(before, scene_state(root))
        self.assertFalse([call for call in time.call_args_list if call.args])

    def test_setup_is_one_undo_and_redo(self):
        from tests.integration.test_ik_animation_layers import samples, samples_delta

        root, joints = import_model()
        center = next(j for j in joints if cmds.getAttr(j + ".mmd_bone_name") == "センター")
        for frame in (1, 10):
            cmds.setKeyframe(center, attribute="translateX", time=frame, value=frame)
        frames = (1, 5, 10)
        cmds.undoInfo(state=True)
        before = samples(root, frames)
        original = set(cmds.ls(long=True))
        message = manager_action(root, "setup")
        self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "EDIT", message)
        after = samples(root, frames)
        built = set(cmds.ls(long=True))
        self.assertNotEqual(original, built)
        cmds.undo()
        self.assertEqual(set(cmds.ls(long=True)), original)
        self.assertLess(samples_delta(before, samples(root, frames)), 1e-5)
        cmds.redo()
        self.assertEqual(set(cmds.ls(long=True)), built)
        self.assertEqual(read_mmd_control_rig_metadata(root)["state"], "EDIT")
        self.assertLess(samples_delta(after, samples(root, frames)), 1e-5)

    def test_setup_rejects_shared_layer_without_leaving_new_rig(self):
        root, joints = import_model()
        center = next(j for j in joints if cmds.getAttr(j + ".mmd_bone_name") == "センター")
        layer = add_layer(center, "translateX")
        cmds.animLayer(layer, edit=True, attribute=cmds.createNode("transform") + ".translateX")
        before = scene_state(root)
        nodes = set(cmds.ls(long=True))
        message = manager_action(root, "setup")
        self.assertEqual(set(cmds.ls(long=True)), nodes)
        self.assertEqual(scene_state(root), before)
        self.assertIn("共有", message)
        self.assertIn("ください", message)

    def test_setup_rolls_back_only_a_new_rig_if_edit_fails(self):
        root, _ = import_model()
        for existing in (False, True):
            with self.subTest(existing=existing):
                if existing:
                    build_mmd_control_rig(root)
                before = scene_state(root)
                nodes = set(cmds.ls(long=True))
                with patch.object(motion, "enter_mmd_control_rig_edit",
                                  side_effect=MmdControlRigBuildError("EDIT failed")) as enter:
                    message = manager_action(root, "setup")
                enter.assert_called_once_with(root)
                self.assertIn("EDIT failed", message)
                self.assertEqual(set(cmds.ls(long=True)), nodes)
                self.assertEqual(scene_state(root), before)

    def test_delete_refusal_preserves_physics_controls(self):
        root = import_mmd_file(str(ROOT / "tests/data/yw_test_model.pmx"), options={
            "import_physics": True, "create_mmd_shaders": False, "setup_rig": True,
        })
        build_mmd_control_rig(root)
        motion.enter_mmd_control_rig_edit(root)
        state = secondary.build(root)
        wrist = enable_arm_ik(root, "right")["target"]
        add_layer(wrist, "translateX")
        message = manager_action(root, "delete")
        self.assertTrue(secondary.inspect(root)["exists"])
        self.assertTrue(all(cmds.objExists(node) for node in state["nodes"]))
        self.assertIn("先にレイヤーを統合するか削除してください", message)
