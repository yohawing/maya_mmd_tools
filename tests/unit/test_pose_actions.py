"""Unit tests for copying and pasting a pose."""

from __future__ import annotations

import unittest
from copy import deepcopy
from unittest.mock import patch

from mmd_tools.actions.pose_actions import CleanCurvesAction, CleanCurvesRequest
from mmd_tools.core.pose import NoPoseTargetError, PoseTransform, copy_pose, paste_pose


class _FakeAdapter:
    """Minimal adapter stub for pose action tests."""

    def __init__(self):
        self._cmds = self
        self._transforms: dict[str, tuple[list, list]] = {}
        self._undo_chunks: list[str] = []
        self._undo_closed: int = 0
        self.keys = {}
        self.uuids = {}
        self.locked = set()
        self.sources = {}
        self.types = {}
        self.histories = {}
        self.fail_key_at = None
        self.ignore_values = False
        self.key_calls = 0
        self.undo_calls = 0
        self._undo_name = "Previous user edit"
        self._chunk = None
        self._changed = False

    def set_joint(self, name: str, t=(0, 0, 0), r=(0, 0, 0)):
        self._transforms[name] = (list(t), list(r))
        self.uuids[name] = "uuid-" + name

    def xform(self, node, **kwargs):
        if kwargs.get("query"):
            if node not in self._transforms:
                raise RuntimeError(f"Unknown node: {node}")
            t, r = self._transforms[node]
            if kwargs.get("translation"):
                return list(t)
            if kwargs.get("rotation"):
                return list(r)
            return None
        t = kwargs.get("translation")
        if t is not None:
            self._transforms.setdefault(node, ([0, 0, 0], [0, 0, 0]))
            self._transforms[node] = (list(t), self._transforms[node][1])
        r = kwargs.get("rotation")
        if r is not None:
            self._transforms.setdefault(node, ([0, 0, 0], [0, 0, 0]))
            self._transforms[node] = (self._transforms[node][0], list(r))

    def undo_info(self, **kwargs):
        if kwargs.get("openChunk"):
            self._undo_chunks.append(kwargs.get("chunkName", ""))
        if kwargs.get("closeChunk"):
            self._undo_closed += 1

    def ls(self, node=None, **kwargs):
        node = next((name for name, uuid in self.uuids.items() if uuid == node), node)
        if kwargs.get("type") == "animLayer" or node not in self._transforms:
            return []
        return [self.uuids[node]] if kwargs.get("uuid") else [node]

    def nodeType(self, node):
        return self.types.get(node, "joint")

    def attributeQuery(self, attr, **kwargs):
        return []

    def getAttr(self, plug, **kwargs):
        if kwargs.get("lock"):
            return plug in self.locked
        node, attr = plug.split(".")
        family = 0 if attr.startswith("translate") else 1
        return self._transforms[node][family]["XYZ".index(attr[-1])]

    def lockNode(self, *_args, **_kwargs):
        return [False]

    def listConnections(self, plug, **_kwargs):
        return self.sources.get(plug, [])

    def listHistory(self, node, **_kwargs):
        return self.histories.get(node, [])

    def animLayer(self, **_kwargs):
        return None

    def currentTime(self, *_args, **_kwargs):
        return 1.0

    def dgdirty(self, *_args, **_kwargs):
        pass

    def setKeyframe(self, plug, **kwargs):
        self.key_calls += 1
        if self.fail_key_at == self.key_calls:
            raise RuntimeError("injected key failure")
        self._changed = True
        self.keys[(plug, kwargs["time"])] = kwargs["value"]
        if not self.ignore_values:
            node, attr = plug.split(".")
            family = 0 if attr.startswith("translate") else 1
            self._transforms[node][family]["XYZ".index(attr[-1])] = kwargs["value"]
        return 1

    def undoInfo(self, **kwargs):
        if kwargs.get("query"):
            return self._undo_name if kwargs.get("undoName") else True
        if kwargs.get("openChunk"):
            self._chunk = kwargs["chunkName"]
            self._saved = deepcopy((self._transforms, self.keys))
            self._changed = False
        self.undo_info(**kwargs)
        if kwargs.get("closeChunk") and self._changed:
            self._undo_name = self._chunk

    def undo(self):
        self.undo_calls += 1
        self._transforms, self.keys = self._saved
        self._undo_name = "Previous user edit"


class TestCopyPose(unittest.TestCase):
    def test_copy_empty(self):
        with self.assertRaises(NoPoseTargetError):
            copy_pose(None, [], cmds_module=_FakeAdapter())

    def test_copy_snapshots_transforms(self):
        adapter = _FakeAdapter()
        adapter.set_joint("joint1", t=(1, 2, 3), r=(10, 20, 30))
        adapter.set_joint("joint2", t=(4, 5, 6), r=(40, 50, 60))
        pose = copy_pose(None, ["joint1", "joint2"], cmds_module=adapter)
        self.assertEqual(len(pose), 2)
        self.assertEqual(pose["joint1"].translation, (1, 2, 3))
        self.assertEqual(pose["joint1"].rotation, (10, 20, 30))
        self.assertEqual(pose["joint2"].translation, (4, 5, 6))

    def test_copy_error_on_missing_joint(self):
        with self.assertRaises(RuntimeError):
            copy_pose(None, ["nonexistent"], cmds_module=_FakeAdapter())


class TestPastePose(unittest.TestCase):
    def test_paste_empty(self):
        self.assertEqual(paste_pose(None, {}, cmds_module=_FakeAdapter()), 0)

    def test_paste_applies_transforms_in_one_chunk(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.set_joint("j2")
        pose = {
            "j1": PoseTransform(translation=(1, 2, 3), rotation=(10, 20, 30)),
            "j2": PoseTransform(translation=(2, 0, 0), rotation=(0, 0, 0)),
        }
        self.assertEqual(paste_pose(None, pose, cmds_module=adapter), 2)
        self.assertEqual(adapter._transforms["j1"], ([1, 2, 3], [10, 20, 30]))
        self.assertEqual(adapter._transforms["j2"][0], [2, 0, 0])
        self.assertEqual(len(adapter._undo_chunks), 1)
        self.assertTrue(adapter._undo_chunks[0].startswith("Paste Pose "))
        self.assertEqual(adapter._undo_closed, 1)

    def test_paste_keys_without_creating_an_animation_layer(self):
        adapter = _FakeAdapter()
        adapter.set_joint("joint1", t=(1, 2, 3), r=(10, 20, 30))
        pose = copy_pose(None, ["joint1"], cmds_module=adapter)
        adapter.set_joint("joint1")
        paste_pose(None, pose, cmds_module=adapter)
        self.assertEqual(adapter.keys[("joint1.rotateZ", 1.0)], 30)
        self.assertEqual(len(adapter.keys), 6)

    def test_replaced_node_is_rejected_before_any_write(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        pose = copy_pose(None, ["j1"], cmds_module=adapter)
        adapter.uuids["j1"] = "replacement"
        with self.assertRaisesRegex(RuntimeError, "changed since Copy"):
            paste_pose(None, pose, cmds_module=adapter)
        self.assertEqual(adapter._undo_chunks, [])

    def test_all_targets_are_preflighted_before_writing(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.set_joint("j2")
        pose = copy_pose(None, ["j1", "j2"], cmds_module=adapter)
        adapter.locked.add("j2.rotateX")
        with self.assertRaisesRegex(RuntimeError, "locked"):
            paste_pose(None, pose, cmds_module=adapter)
        self.assertEqual(adapter.key_calls, 0)

    def test_partial_write_rolls_back_its_own_chunk(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.fail_key_at = 2
        pose = {"j1": PoseTransform((1, 2, 3), (10, 20, 30))}
        with self.assertRaisesRegex(RuntimeError, "injected key failure"):
            paste_pose(None, pose, cmds_module=adapter)
        self.assertEqual(adapter._transforms["j1"], ([0, 0, 0], [0, 0, 0]))
        self.assertEqual(adapter.keys, {})
        self.assertEqual(adapter.undo_calls, 1)

    def test_first_write_failure_does_not_undo_previous_user_edit(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.fail_key_at = 1
        with self.assertRaises(RuntimeError):
            paste_pose(None, {"j1": PoseTransform((1, 2, 3), (10, 20, 30))}, cmds_module=adapter)
        self.assertEqual(adapter.undo_calls, 0)
        self.assertEqual(adapter._undo_name, "Previous user edit")

    def test_zero_keys_is_failure_even_when_pose_values_already_match(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.setKeyframe = lambda *_args, **_kwargs: 0
        with self.assertRaisesRegex(RuntimeError, "did not create a key"):
            paste_pose(None, {"j1": PoseTransform((0, 0, 0), (0, 0, 0))}, cmds_module=adapter)
        self.assertEqual(adapter.undo_calls, 0)

    def test_ineffective_keying_is_failure_and_rolls_back(self):
        adapter = _FakeAdapter()
        adapter.set_joint("j1")
        adapter.ignore_values = True
        with self.assertRaises(RuntimeError):
            paste_pose(None, {"j1": PoseTransform((1, 2, 3), (10, 20, 30))}, cmds_module=adapter)
        self.assertEqual(adapter.keys, {})
        self.assertEqual(adapter.undo_calls, 1)

    def test_conversion_or_blend_cannot_hide_a_solver_writer(self):
        for wrapper in ("unitConversion", "animBlendNodeAdditiveRotation"):
            with self.subTest(wrapper=wrapper):
                adapter = _FakeAdapter()
                adapter.set_joint("j1")
                adapter.sources["j1.rotateX"] = ["wrapper.output"]
                adapter.types.update(wrapper=wrapper, solver="mmdCcdIk")
                adapter.histories["wrapper"] = ["solver"]
                with self.assertRaisesRegex(RuntimeError, "unsupported driver"):
                    paste_pose(None, {"j1": PoseTransform((0, 0, 0), (10, 0, 0))}, cmds_module=adapter)
                self.assertEqual(adapter._undo_chunks, [])

    def test_control_owned_rotation_policy_keeps_locked_translation_out_of_pose(self):
        adapter = _FakeAdapter()
        adapter.set_joint("model")
        adapter.set_joint("control", r=(10, 20, 30))
        adapter.locked.update("control.translate" + axis for axis in "XYZ")
        metadata = {
            "owner": "CONTROL_OWNED", "controls": {"upper_body": "uuid-control"},
            "bindings": {"upper_body": {"jointUuid": "uuid-joint", "inputKind": "direct_channel", "authoredPlugs": ["joint.rotate"]}},
        }
        with patch("mmd_tools.core.mmd_control_rig_builder.read_mmd_control_rig_metadata", return_value=metadata):
            with patch("mmd_tools.core.pose_authoring.resolve_model_pose_plugs", return_value=None), patch(
                "mmd_tools.core.mmd_control_rig_builder.resolve_mmd_control_rig_binding_joint", return_value="joint"
            ):
                pose = copy_pose("model", ["control"], cmds_module=adapter)
                self.assertEqual(pose["control"].authoring.route.plugs, tuple("control.rotate" + axis for axis in "XYZ"))
                adapter.set_joint("control")
                self.assertEqual(paste_pose("model", pose, cmds_module=adapter), 1)
        self.assertEqual(len(adapter.keys), 3)
        self.assertEqual(adapter._transforms["control"][1], [10, 20, 30])


class TestStubActions(unittest.TestCase):
    def test_clean_returns_not_implemented(self):
        adapter = _FakeAdapter()
        result = CleanCurvesAction(adapter).execute(
            CleanCurvesRequest(joints=["j1"])
        )
        self.assertFalse(result.succeeded)
        self.assertIsInstance(result.error, NotImplementedError)


class TestPoseTransformFrozen(unittest.TestCase):
    def test_immutable(self):
        pt = PoseTransform(translation=(1, 2, 3), rotation=(4, 5, 6))
        with self.assertRaises(AttributeError):
            pt.translation = (0, 0, 0)


if __name__ == "__main__":
    unittest.main()
