"""Maya contracts for adding VMD model motion as baked Time Editor clips."""
from pathlib import Path
from unittest.mock import Mock, patch

from maya import cmds

from mmd_tools.core import mmd_time_editor as te
from mmd_tools.core.exceptions import MMDImportException
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.core.vmd_data.camera_frame import VmdCameraFrame
from mmd_tools.core.vmd_data.morph_frame import VmdMorphFrame
from mmd_tools.io import vmd_importer
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "tests/data/mmt_test_model.pmx"
VMD = ROOT / "tests/data/mmt_test_model_test_motion.vmd"
OPTIONS = {"setup_rig": True, "setup_bone_orientation": True, "import_physics": False,
           "use_namespace": True}
VMD_OPTIONS = {"pmx_path": str(MODEL), "vmd_fps": 30}
FRAMES = (0, 1, 2, 3, 4, 5)
MORPH_MODEL = ROOT / "tests/data/test_morph_model.pmx"
MORPH_VMD = "bone_and_morph.vmd"  # in-memory VmdData; the path only names the clip
MORPH_VMD_OPTIONS = {"pmx_path": str(MORPH_MODEL), "vmd_fps": 30}
# Camera keys at 0, 1 (a cut), 15, 30, 45 and 60.
CAMERA_VMD = ROOT / "tests/data/camera_motion/camera-edge-generated.vmd"
OTHER_CAMERA_VMD = ROOT / "tests/data/camera_motion/camera-interpolation-isolated.vmd"
CAMERA_OPTIONS = {"vmd_fps": 30, "use_animation_layers": False}
CAMERA_FRAMES = (0, 1, 2, 8, 15, 22, 30, 37, 45, 52, 60)


def import_model():
    cmds.currentUnit(time="ntsc")
    root = import_mmd_file(str(MODEL), options=OPTIONS)
    return root, cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)


def import_scene_vmd(root):
    """Ordinary (non-clip) VMD import onto the model's scene curves."""
    options = dict(VMD_OPTIONS, target_model=root, use_animation_layers=False)
    assert import_mmd_file(str(VMD), options=options)


def add_clip(root, **kwargs):
    return te.import_vmd_clip(root, VmdData().parse_file(str(VMD)), str(VMD), dict(VMD_OPTIONS), **kwargs)


def bone_and_morph_vmd():
    """In-memory VMD keying the morph model's only bone and both morphs."""
    data = VmdData()
    for frame_number, position, rotation in ((0, (0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 1.0)),
                                             (5, (2.0, 1.0, 0.0), (0.0, 0.3826834, 0.0, 0.9238795))):
        frame = VmdBoneFrame()
        frame.bone_name, frame.frame_number = "全ての親", frame_number
        frame.position, frame.rotation = position, rotation
        data.bone_frames.append(frame)
    for morph_name, frame_number, value in (("笑い", 0, 0.0), ("笑い", 5, 1.0), ("怒り", 1, 0.8), ("怒り", 4, 0.2)):
        frame = VmdMorphFrame()
        frame.morph_name, frame.frame_number, frame.value = morph_name, frame_number, value
        data.morph_frames.append(frame)
    return data


def import_morph_model():
    cmds.currentUnit(time="ntsc")
    root = import_mmd_file(str(MORPH_MODEL), options=OPTIONS)
    return root, cmds.listRelatives(root, allDescendents=True, type="joint", fullPath=True)


def add_morph_clip(root, **kwargs):
    return te.import_vmd_clip(root, bone_and_morph_vmd(), MORPH_VMD, dict(MORPH_VMD_OPTIONS), **kwargs)


def morph_only_vmd():
    data = bone_and_morph_vmd()
    data.bone_frames = []
    return data


def import_camera(path, **options):
    """Ordinary camera VMD import."""
    cmds.currentUnit(time="ntsc")
    return import_mmd_file(str(path), options=dict(CAMERA_OPTIONS, **options))


def add_camera_clip(path):
    cmds.currentUnit(time="ntsc")
    return te.import_vmd_clip(None, VmdData().parse_file(str(path)), str(path), CAMERA_OPTIONS)


def camera_samples(frames=CAMERA_FRAMES):
    """MMD camera world matrix plus focal length and orthographic width per frame."""
    camera = cmds.ls("*.mmd_camera", objectsOnly=True, long=True)[0]
    shape = cmds.listRelatives(camera, shapes=True, type="camera", fullPath=True)[0]
    result = {}
    for frame in frames:
        cmds.currentTime(frame)
        result[frame] = [cmds.xform(camera, query=True, worldSpace=True, matrix=True),
                         [cmds.getAttr(shape + ".focalLength"), cmds.getAttr(shape + ".orthographicWidth")]]
    return result


def morph_samples(root, joints, frames=FRAMES):
    """Joint world matrices, morph controller inputs and final blendShape weights per frame."""
    controller = cmds.listConnections(root + ".mmd_morph_controller", source=True, destination=False)[0]
    blend_shape = cmds.ls(type="blendShape")[0]
    result = {}
    for frame in frames:
        cmds.currentTime(frame)
        result[frame] = [cmds.xform(j, query=True, worldSpace=True, matrix=True) for j in joints] + [
            [cmds.getAttr("%s.inputWeight[%d]" % (controller, i)) for i in (0, 1)],
            [cmds.getAttr(blend_shape + "." + alias) for alias in ("smile", "angry")],
        ]
    return result


def poses(joints, frames=FRAMES):
    """Sample world matrices by moving the current time (Time Editor ignores getAttr(time=))."""
    result = {}
    for frame in frames:
        cmds.currentTime(frame)
        result[frame] = [cmds.xform(j, query=True, worldSpace=True, matrix=True) for j in joints]
    return result


def pose_error(a, b):
    return max(abs(x - y) for ma, mb in zip(a, b) for x, y in zip(ma, mb))


def curve_payload():
    """Keys and connections of every animCurve outside Time Editor sources, keyed by UUID."""
    result = {}
    for node in cmds.ls(type="animCurve") or []:
        if cmds.listConnections(node, type="timeEditorAnimSource"):
            continue
        result[cmds.ls(node, uuid=True)[0]] = (
            cmds.keyframe(node, query=True, timeChange=True),
            cmds.keyframe(node, query=True, valueChange=True),
            sorted(cmds.listConnections(node, plugs=True, connections=True, source=True, destination=True) or []),
        )
    return result


def writers():
    return sorted((node, plug) for node in cmds.ls(type="timeEditorInterpolator")
                  for plug in cmds.listConnections(node, source=False, destination=True, plugs=True) or [])


class TestMmdTimeEditor(MayaTestBase):
    _baseline = None
    _morph_baseline = None
    _camera_baselines = {}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        version = str(cmds.about(version=True)).split(".", 1)[0]
        native = ROOT / "plug-ins" / version / "Debug" / "mmd_tools_cpp.mll"
        if not native.exists():
            raise RuntimeError("Build the Maya Debug C++ plugin before this integration test")
        cls.load_plugin(str(native))
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))
        cls.plugins_loaded.reverse()

    def baseline(self):
        """World poses of an ordinary VMD import, computed once per class."""
        if TestMmdTimeEditor._baseline is None:
            root, joints = import_model()
            import_scene_vmd(root)
            TestMmdTimeEditor._baseline = poses(joints)
            cmds.file(new=True, force=True)
        return TestMmdTimeEditor._baseline

    def assert_matches(self, joints, offset=0):
        base = self.baseline()
        actual = poses(joints, [frame + offset for frame in FRAMES])
        for frame in FRAMES:
            self.assertLess(pose_error(actual[frame + offset], base[frame]), 1e-4, str(frame + offset))

    def morph_baseline(self):
        """Bone poses and morph weights of an ordinary import of the in-memory VMD."""
        if TestMmdTimeEditor._morph_baseline is None:
            root, joints = import_morph_model()
            options = dict(MORPH_VMD_OPTIONS, target_model=root, use_animation_layers=False)
            vmd_importer.import_vmd_file(bone_and_morph_vmd(), MORPH_VMD, options)
            TestMmdTimeEditor._morph_baseline = morph_samples(root, joints)
            cmds.file(new=True, force=True)
        return TestMmdTimeEditor._morph_baseline

    def assert_morph_matches(self, root, joints, offset=0):
        base = self.morph_baseline()
        actual = morph_samples(root, joints, [frame + offset for frame in FRAMES])
        for frame in FRAMES:
            self.assertLess(pose_error(actual[frame + offset], base[frame]), 1e-4, str(frame + offset))

    def camera_baseline(self, path):
        """Camera samples of an ordinary camera VMD import, computed once per file."""
        if path not in TestMmdTimeEditor._camera_baselines:
            cmds.file(new=True, force=True)
            self.assertTrue(import_camera(path))
            TestMmdTimeEditor._camera_baselines[path] = camera_samples()
            cmds.file(new=True, force=True)
        return TestMmdTimeEditor._camera_baselines[path]

    def assert_camera_matches(self, path, offset=0):
        base = self.camera_baseline(path)
        actual = camera_samples([frame + offset for frame in CAMERA_FRAMES])
        for frame in CAMERA_FRAMES:
            self.assertLess(pose_error(actual[frame + offset], base[frame]), 1e-3, str(frame + offset))

    def test_bake_keeps_half_turn_and_unwraps_against_previous_result(self):
        plug = cmds.createNode("transform") + ".rotateX"
        for frame, angle in enumerate((0, 180, 550, -550)):
            cmds.setKeyframe(plug, time=frame, value=angle)
        te._bake_curves([plug], 0, 3)
        self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), [0., 1., 2., 3.])
        for frame, expected in enumerate((0, 180, 190, 170)):
            self.assertAlmostEqual(cmds.getAttr(plug, time=frame), expected)

    def test_warp_range_spans_fractional_keys_in_scene_units(self):
        left, right, empty = [cmds.createNode("animCurveTT") for _ in range(3)]
        for frame in (-2.25, 1, 3):
            cmds.setKeyframe(left, time=frame, value=frame)
        cmds.setKeyframe(right, time=12, value=0)
        self.assertEqual(te._warp_range([right, empty, left]), (-3, 12))
        self.assertEqual(te._warp_range([left]), (-3, 3))
        self.assertEqual(te._warp_range([right]), (12, 13))
        with self.assertRaisesRegex(ValueError, "no keys"):
            te._warp_range([empty])

    def test_bake_uses_scene_frames_across_zero(self):
        original = cmds.currentUnit(query=True, time=True)
        self.addCleanup(cmds.currentUnit, time=original)
        for unit in ("film", "ntsc", "ntscf"):
            with self.subTest(unit=unit):
                cmds.currentUnit(time=unit)
                plug = cmds.createNode("transform") + ".translateX"
                for t in (-3, 4):
                    cmds.setKeyframe(plug, time=t, value=t, inTangentType="linear", outTangentType="linear")
                te._bake_curves([plug], -3, 4)
                frames = list(range(-3, 5))
                self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), frames)
                for t, value in zip(frames, cmds.keyframe(plug, query=True, valueChange=True)):
                    self.assertAlmostEqual(value, t)

    def test_bake_preserves_constant_and_cycling_time_warp_edges(self):
        plug = cmds.createNode("transform") + ".rotateY"
        for t in (0, 20):
            cmds.setKeyframe(plug, time=t, value=t, inTangentType="linear", outTangentType="linear")
        curve = cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]
        warp = cmds.createNode("animCurveTT")
        for t in (3.5, 7.25):
            cmds.setKeyframe(warp, time=t, value=t, inTangentType="linear", outTangentType="linear")
        cmds.setAttr(warp + ".postInfinity", 3)  # cycle
        cmds.connectAttr(warp + ".output", curve + ".input", force=True)
        expected = [cmds.getAttr(plug, time=t) for t in range(21)]
        self.assertEqual(expected[0], expected[3])
        self.assertNotEqual(expected[-1], expected[-2])
        te._bake_curves([plug], 0, 20)
        self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), list(range(21)))
        for frame, value in enumerate(expected):
            self.assertAlmostEqual(cmds.getAttr(plug, time=frame), value)

    def test_bake_pads_the_unwrapped_rotation_at_constant_warp_edges(self):
        plug = cmds.createNode("transform") + ".rotateX"
        warp = cmds.createNode("animCurveTT")
        for t, angle in enumerate((0, 180, 550, -550)):
            cmds.setKeyframe(plug, time=t, value=angle)
            cmds.setKeyframe(warp, time=t, value=t)
        curve = cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]
        cmds.connectAttr(warp + ".output", curve + ".input", force=True)
        te._bake_curves([plug], -4, 9)
        values = cmds.keyframe(plug, query=True, valueChange=True)
        self.assertEqual(len(values), 14)
        for value, expected in zip(values, [0] * 5 + [180, 190] + [170] * 7):
            self.assertAlmostEqual(value, expected)

    def test_bake_fills_single_key_rotation_across_warp_and_padding(self):
        plug = cmds.createNode("transform") + ".rotateZ"
        cmds.setKeyframe(plug, time=3, value=-725.125)
        curve = cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]
        warp = cmds.createNode("animCurveTT")
        for t in (3, 6):
            cmds.setKeyframe(warp, time=t, value=t)
        cmds.connectAttr(warp + ".output", curve + ".input", force=True)
        expected = cmds.getAttr(plug, time=3)
        te._bake_curves([plug], -2, 10)
        self.assertFalse(cmds.objExists(warp))
        self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), list(range(-2, 11)))
        self.assertEqual(cmds.keyTangent(plug, query=True, outTangentType=True), ["linear"] * 13)
        for value in cmds.keyframe(plug, query=True, valueChange=True):
            self.assertAlmostEqual(value, expected)

    def test_curve_drivers_resolve_aliased_inputs_in_distinct_namespaces(self):
        curves = []
        expected = {}
        for ns in ("first", "second"):
            cmds.namespace(add=ns)
            warp = cmds.createNode("animCurveTT", name=ns + ":warp")
            for axis in "XYZ":
                curve = cmds.createNode("animCurveTA", name=ns + ":curve" + axis)
                curves.append(curve)
                cmds.aliasAttr("clockInput", curve + ".input")
                if axis != "Z":
                    cmds.connectAttr(warp + ".output", curve + ".input")
                    expected[curve] = warp
        self.assertEqual(te._curve_drivers(curves), expected)
        self.assertEqual(te._curve_drivers([]), {})

    def test_bake_validates_shared_rotation_warp_once(self):
        targets = [cmds.createNode("transform") for _ in range(2)]
        warps = [cmds.createNode("animCurveTT") for _ in targets]
        for divisor, warp in enumerate(warps, 2):
            for frame in (0, 10):
                cmds.setKeyframe(warp, time=frame, value=frame / divisor)
        # Interleave the two time maps so neither can be released after just one axis.
        plugs = []
        for axis in "XYZ":
            for target, warp in zip(targets, warps):
                plug = target + ".rotate" + axis
                plugs.append(plug)
                for frame in (0, 10):
                    cmds.setKeyframe(plug, time=frame, value=frame * len(plugs))
                curve = cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]
                cmds.connectAttr(warp + ".output", curve + ".input", force=True)
        expected = [cmds.getAttr(plug, time=10) for plug in plugs]
        with patch.object(cmds, "nodeType", wraps=cmds.nodeType) as node_type, \
                patch.object(te, "_anim_curve", wraps=te._anim_curve) as anim_curve:
            te._bake_curves(plugs, 0, 10)
        for warp in warps:
            self.assertEqual(sum(args == (warp,) for args, _ in node_type.call_args_list), 1)
            self.assertEqual(sum(args == (warp,) for args, _ in anim_curve.call_args_list), 1)
            self.assertFalse(cmds.objExists(warp))
        for plug, value in zip(plugs, expected):
            self.assertAlmostEqual(cmds.getAttr(plug, time=10), value)

    def test_native_rotation_bake_matches_python_and_failed_command(self):
        native = getattr(cmds, "mmdVmdBakeWarp", None)
        if not native:
            self.skipTest("Requires mmdVmdBakeWarp")

        def bake(command):
            node = cmds.createNode("transform")
            warp = cmds.createNode("animCurveTT")
            for t in (3.5, 45.25):
                cmds.setKeyframe(warp, time=t, value=t)
            plugs = [node + ".rotate" + axis for axis in "XYZ"]
            for i, plug in enumerate(plugs):
                cmds.setKeyframe(plug, time=3, value=170 + i)
                if i:
                    cmds.setKeyframe(plug, time=4, value=-170 + i)
                    cmds.setKeyframe(plug, time=46, value=20 * i)
                curve = cmds.connectionInfo(plug, sourceFromDestination=True).split(".")[0]
                cmds.connectAttr(warp + ".output", curve + ".input", force=True)
            with patch.object(cmds, "mmdVmdBakeWarp", command):
                te._bake_curves(plugs, -4, 53)
            self.assertFalse(cmds.objExists(warp))
            for plug in plugs:
                self.assertEqual(cmds.keyframe(plug, query=True, timeChange=True), list(range(-4, 54)))
            return [cmds.keyframe(plug, query=True, valueChange=True) for plug in plugs]

        expected = bake(None)
        created = []

        def observed(*args):
            created.extend(native(*args))
            return created

        self.assertEqual(bake(observed), expected)
        self.assertEqual(len(created), 3)
        self.assertEqual(bake(Mock(side_effect=RuntimeError("Sampling failed"))), expected)

    def test_bake_falls_back_for_mixed_drivers(self):
        target = cmds.createNode("transform")
        x, y = target + ".translateX", target + ".translateY"
        for frame, value in ((1, 2), (3, 6)):
            cmds.setKeyframe(x, time=frame, value=value)
        cmds.connectAttr(x, y)
        plugs = [x, y]
        frames = range(1, 4)
        expected = [cmds.getAttr(p, time=t) for p in plugs for t in frames]
        original = cmds.connectionInfo(x, sourceFromDestination=True)
        bake = cmds.bakeResults

        def fallback(*args, **kwargs):
            self.assertEqual(cmds.connectionInfo(x, sourceFromDestination=True), original)
            return bake(*args, **kwargs)

        with patch.object(cmds, "bakeResults", side_effect=fallback) as called:
            te._bake_curves(plugs, 1, 3)
        called.assert_called_once()
        self.assertEqual([cmds.getAttr(p, time=t) for p in plugs for t in frames], expected)

    def test_physics_model_targets_driver_inputs(self):
        """Physics drivers own their joints, so the clip keys the drivers' pre-physics inputs."""
        cmds.currentUnit(time="ntsc")
        root = import_mmd_file(str(ROOT / "tests/data/yw_test_model.pmx"),
                               options={"import_physics": True, "create_mmd_shaders": False, "setup_rig": True})
        # Normal import may move this input onto an upstream authoring transform.
        driver = cmds.ls(type="mmdPhysicsBoneDriver")[0]
        cmds.setKeyframe(driver + ".inPreRotateX", time=0, value=5)
        result = add_clip(root)
        plugs = cmds.timeEditorAnimSource(result["source"], query=True, targets=True)
        pre = driver + ".inPreRotateX"
        upstream = cmds.connectionInfo(pre, sourceFromDestination=True)
        self.assertTrue(upstream)
        self.assertTrue(pre in plugs or upstream in plugs, upstream)
        self.assertGreater(result["targets"], 0)
        self.assertTrue(te.is_time_editor_driven(root))

    def test_first_clip_moves_all_targets_into_source(self):
        self.baseline()
        root, joints = import_model()
        result = add_clip(root)
        self.assertEqual(result["targets"], 684)
        self.assertEqual(result["clip"], "mmt_test_model_test_motion")
        self.assertEqual(curve_payload(), {})
        self.assertEqual(cmds.ls(type="animCurveTT"), [])
        self.assertTrue(te.is_time_editor_driven(root))
        self.assert_matches(joints)
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=result["clipId"])
        self.assert_matches(joints, 20)

    def test_convert_model_animation(self):
        self.baseline()
        root, joints = import_model()
        import_scene_vmd(root)
        first = te.convert_scene_animation_to_clip(root)
        self.assertEqual(curve_payload(), {})
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=first["clipId"])
        self.assert_matches(joints, 20)
        # Muting releases the target channels for an ordinary scene import.
        cmds.timeEditor(mute=True)
        import_scene_vmd(root)
        second = te.convert_scene_animation_to_clip(root)
        cmds.timeEditor(mute=False)
        self.assertEqual(first["track"], second["track"])
        self.assertEqual(cmds.timeEditorClip(second["clipId"], query=True, startTime=True), 25)
        self.assert_matches(joints, 25)

    def test_convert_camera_animation(self):
        self.camera_baseline(CAMERA_VMD)
        import_camera(CAMERA_VMD)
        clip = te.convert_scene_animation_to_clip()
        self.assertEqual(clip["clip"], "MMD_Camera")
        self.assertEqual(curve_payload(), {})
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=clip["clipId"])
        self.assert_camera_matches(CAMERA_VMD, 20)

    def test_clip_preserves_baked_rotation_at_integer_frame(self):
        root, joints = import_morph_model()
        options = dict(MORPH_VMD_OPTIONS, target_model=root, use_animation_layers=False)
        vmd_importer.import_vmd_file(bone_and_morph_vmd(), MORPH_VMD, options)
        cmds.currentTime(5)
        expected = cmds.getAttr(joints[0] + ".rotate")[0]
        self.assertGreater(max(map(abs, expected)), 1.0)

        cmds.file(new=True, force=True)
        root, joints = import_morph_model()
        add_morph_clip(root)
        cmds.currentTime(5)
        for actual, reference in zip(cmds.getAttr(joints[0] + ".rotate")[0], expected):
            self.assertAlmostEqual(actual, reference, delta=1e-10)

    def test_camera_rotation_crossing_180_matches_scene(self):
        cmds.currentUnit(time="ntsc")
        data = VmdData()
        for number, angle in enumerate((2.9, 3.0, -3.0)):
            frame = VmdCameraFrame()
            frame.frame_number = number
            frame.rotation = (0.0, 0.0, angle)
            frame.viewing_angle = 45
            data.camera_frames.append(frame)
        vmd_importer.import_vmd_file(data, "camera_wrap.vmd", dict(CAMERA_OPTIONS, scene_animation_only=True))
        expected = camera_samples(range(3))
        cmds.file(new=True, force=True)
        cmds.currentUnit(time="ntsc")
        te.import_vmd_clip(None, data, "camera_wrap.vmd", dict(CAMERA_OPTIONS))
        actual = camera_samples(range(3))
        for frame in expected:
            self.assertLess(pose_error(actual[frame], expected[frame]), 1e-6)

    def test_second_clip_added_at_non_rest_time(self):
        self.baseline()
        root, joints = import_model()
        first = add_clip(root)
        cmds.currentTime(3)
        second = add_clip(root, name="second take!", start=20)
        self.assertEqual(second["clip"], "second_take")
        self.assertEqual(first["track"], second["track"])
        self.assert_matches(joints)
        self.assert_matches(joints, 20)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=first["clipId"])
        self.assert_matches(joints, 20)

    def test_clip_sharing_channels_follows_previous_clip(self):
        """Overlapping clips on separate tracks are averaged, so the next take goes after the last one."""
        self.baseline()
        root, joints = import_model()
        first = add_clip(root)
        second = add_clip(root)
        self.assertEqual(first["track"], second["track"])
        self.assertEqual(cmds.timeEditorClip(second["clipId"], query=True, startTime=True), 5.0)
        self.assert_matches(joints, 5)
        morph_root, _ = import_morph_model()
        self.assertNotEqual(add_morph_clip(morph_root)["track"], first["track"])

    def test_clip_includes_hand_keyed_channel(self):
        root, joints = import_model()
        plug = joints[0] + ".scaleX"
        cmds.setKeyframe(plug, time=0, value=1)
        cmds.setKeyframe(plug, time=5, value=2)
        clip = add_clip(root, start=10)
        cmds.currentTime(15)
        self.assertAlmostEqual(cmds.getAttr(plug), 2)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=clip["clipId"])
        self.assertFalse(cmds.listConnections(plug, source=True, destination=False, type="animCurve"))

    def assert_route_matches(self, **route):
        root, joints = import_model()
        options = dict(VMD_OPTIONS, target_model=root, use_animation_layers=False, **route)
        self.assertTrue(import_mmd_file(str(VMD), options=options))
        expected = poses(joints)
        cmds.file(new=True, force=True)
        root, joints = import_model()
        result = te.import_vmd_clip(root, VmdData().parse_file(str(VMD)), VMD, dict(VMD_OPTIONS, **route))
        # Moving the clip proves every curve left the scene: a stray scene curve would stay at frame 0.
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=result["clipId"])
        actual = poses(joints, [frame + 20 for frame in FRAMES])
        for frame in FRAMES:
            self.assertLess(pose_error(expected[frame], actual[frame + 20]), 1e-6)

    def test_bake_mode_matches_ordinary_import(self):
        if not vmd_importer.is_mmd_runtime_available():
            self.skipTest("native bake runtime unavailable")
        self.assert_route_matches(bake_mode=True)

    def test_control_rig_matches_ordinary_import(self):
        self.assert_route_matches(create_mmd_control_rig=True)

    def test_control_rig_time_curves_allow_another_clip(self):
        """Baking away Control Rig time curves must not break the next VMD clip import."""
        root, _joints = import_model()
        options = dict(VMD_OPTIONS, create_mmd_control_rig=True, use_vmd_rotation_time_curve=True,
                       use_quaternion_interpolation=True)
        vmd = VmdData().parse_file(str(VMD))
        te.import_vmd_clip(root, vmd, VMD, dict(options))
        te.import_vmd_clip(root, vmd, VMD, dict(options), name="second", start=40)
        self.assertEqual(len(cmds.ls(type="timeEditorClip")), 2)
        from mmd_tools.core.mmd_control_rig_range import bake_limbs, bake_rig_range

        with self.assertRaisesRegex(ValueError, "Time Editor clips"):
            bake_rig_range(root, to_control=False, frame_range=(1, 3), cmds_module=cmds)
        with self.assertRaisesRegex(ValueError, "Time Editor clips"):
            bake_limbs(root, ("left_arm",), to_ik=True, frame_range=(1, 3), cmds_module=cmds)
        self.assertTrue(te.is_time_editor_driven(root))
        self.assertEqual(len(cmds.ls(type="timeEditorClip")), 2)

    def test_two_control_rigs_with_foreign_bone_morphs(self):
        from mmd_tools.converters.vmd_converter import VmdConverter

        paths = [MODEL.with_name(name) for name in
                 ("yw_test_model_control_rig_bone_morph.pmx", "yw_test_model.pmx")]
        motion = VMD.with_name("yw_test_model_control_rig_vmd.vmd")
        roots = [import_mmd_file(str(path), options=dict(OPTIONS, create_mmd_control_rig=True))
                 for path in paths]
        self.assertTrue(cmds.ls(type="mmdBoneMorphAccum"))

        def load(index):
            options = dict(VMD_OPTIONS, pmx_path=str(paths[index]), create_mmd_control_rig=True)
            te.import_vmd_clip(roots[index], VmdData().parse_file(str(motion)), str(motion), options)

        load(0)
        first = writers()
        self.assertTrue(first)
        with patch.object(VmdConverter, "_convert_bone_animation", side_effect=RuntimeError("forced failure")):
            with self.assertRaisesRegex(MMDImportException, "forced failure") as error:
                load(1)
        self.assertNotIn("restore controller", str(error.exception))
        self.assertEqual(writers(), first)
        self.assertEqual(len(cmds.ls(type="timeEditorClip")), 1)
        load(1)
        self.assertEqual(len(cmds.ls(type="timeEditorClip")), 2)
        self.assertTrue(all(te.is_time_editor_driven(root) for root in roots))
        self.assertTrue(set(first).issubset(writers()))

    def test_failure_after_import_leaves_scene_unchanged(self):
        self.baseline()
        root, joints = import_model()
        other, other_joints = import_model()
        add_clip(root)
        add_clip(other)
        curves = set(cmds.ls(type="animCurve"))
        wired = writers()
        clips = cmds.ls(type="timeEditorClip")
        real = vmd_importer.import_vmd_file

        def failing(*args, **kwargs):
            real(*args, **kwargs)
            raise RuntimeError("injected")

        with patch.object(vmd_importer, "import_vmd_file", failing):
            with self.assertRaisesRegex(RuntimeError, "injected"):
                add_clip(root, name="fail")
        self.assertEqual(set(cmds.ls(type="animCurve")), curves)
        self.assertEqual(writers(), wired)
        self.assertEqual(cmds.ls(type="timeEditorClip"), clips)
        self.assert_matches(joints)
        self.assert_matches(other_joints)

    def test_locked_channels_convert_and_clip_can_be_removed(self):
        """Control Rig twist axes are locked yet keyed; they must convert and leave a removable clip."""
        self.baseline()
        root, joints = import_model()
        import_scene_vmd(root)
        warped = sorted({plug for warp in cmds.ls(type="animCurveTT")
                         for curve in cmds.listConnections(warp + ".output", source=False, destination=True) or []
                         for plug in cmds.listConnections(curve + ".output", plugs=True, source=False,
                                                          destination=True) or []})[:3]
        self.assertTrue(warped)
        for plug in warped:
            cmds.setAttr(plug, lock=True)
        first = te.convert_scene_animation_to_clip(root)
        # Maya crashes when removing a clip that drives a locked attribute, so they stay unlocked.
        self.assertFalse(any(cmds.getAttr(plug, lock=True) for plug in warped))
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=first["clipId"])
        self.assert_matches(joints, 20)
        # A second clip disconnects the existing interpolators, including the locked plugs.
        second = add_clip(root, name="second", start=40)
        self.assertEqual(second["track"], first["track"])
        self.assert_matches(joints, 40)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=second["clipId"])
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=first["clipId"])
        self.assertFalse(cmds.ls(type="timeEditorClip"))

    def test_failed_second_clip_restores_locked_interpolator_connection(self):
        root, _ = import_model()
        import_scene_vmd(root)
        te.convert_scene_animation_to_clip(root)
        plugs = cmds.listConnections(cmds.ls(type="timeEditorInterpolator"),
                                     source=False, destination=True, plugs=True)
        plug = next(p for p in plugs if p.endswith(".rotateX"))
        source = cmds.connectionInfo(plug, sourceFromDestination=True)
        cmds.setAttr(plug, lock=True)

        def fail_load():
            self.assertFalse(cmds.connectionInfo(plug, isDestination=True))
            raise ValueError("motion load failed")

        with self.assertRaisesRegex(ValueError, "motion load failed"):
            te._convert_clip(root, "second", None, fail_load)
        self.assertTrue(cmds.isConnected(source, plug))
        self.assertFalse(cmds.getAttr(plug, lock=True))

    def test_layered_model_is_refused_up_front(self):
        root, _joints = import_model()
        with patch.object(cmds, "listHistory", wraps=cmds.listHistory) as history:
            self.assertFalse(te.is_time_editor_driven(root))
            self.assertIsNone(te.clip_import_blocker(root))
        history.assert_not_called()
        assert import_mmd_file(str(VMD), options=dict(VMD_OPTIONS, target_model=root, use_animation_layers=True))
        curves = set(cmds.ls(type="animCurve"))
        self.assertIn("animation layer", te.clip_import_blocker(root))
        with self.assertRaisesRegex(ValueError, "animation layer"):
            add_clip(root)
        self.assertEqual(set(cmds.ls(type="animCurve")), curves)

    def test_saved_scene_reloads_clip(self):
        self.baseline()
        root, joints = import_model()
        add_clip(root)
        path = self.get_temp_filename("time_editor_clip.ma")
        cmds.file(rename=path)
        cmds.file(save=True, type="mayaAscii", force=True)
        cmds.file(new=True, force=True)
        cmds.file(path, open=True, force=True)
        self.assert_matches(cmds.ls(joints, long=True))

    def test_ordinary_vmd_import_rejected_on_clip_driven_model(self):
        root, _joints = import_model()
        add_clip(root)
        curves = set(cmds.ls(type="animCurve"))
        wired = writers()
        with self.assertRaises(MMDImportException) as raised:
            import_scene_vmd(root)
        self.assertEqual(raised.exception.reason_code, "time_editor_clip_owns_model")
        self.assertEqual(set(cmds.ls(type="animCurve")), curves)
        self.assertEqual(writers(), wired)

    def test_bone_and_morph_share_one_clip(self):
        self.morph_baseline()
        root, joints = import_morph_model()
        clip = add_morph_clip(root)
        controller = cmds.listConnections(root + ".mmd_morph_controller", source=True, destination=False)[0]
        targets = cmds.timeEditorAnimSource(clip["source"], query=True, targets=True)
        self.assertTrue(any(plug.startswith(controller + ".") for plug in targets), targets)
        self.assertTrue(any(plug.endswith(".translateX") for plug in targets), targets)
        self.assertTrue(te.is_time_editor_driven(root))
        self.assert_morph_matches(root, joints)
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=clip["clipId"])
        self.assert_morph_matches(root, joints, 20)

    def test_second_clip_added_while_clip_drives_morphs(self):
        self.morph_baseline()
        root, joints = import_morph_model()
        add_morph_clip(root)
        add_morph_clip(root, name="second", start=20)
        self.assert_morph_matches(root, joints)
        self.assert_morph_matches(root, joints, 20)

    def test_clip_consumes_scene_morph_keys(self):
        self.morph_baseline()
        root, joints = import_morph_model()
        controller = cmds.listConnections(root + ".mmd_morph_controller", source=True, destination=False)[0]
        cmds.setKeyframe(controller, attribute="inputWeight[0]", time=0, value=0.25)
        cmds.setKeyframe(controller, attribute="inputWeight[0]", time=30, value=0.75)
        clip = add_morph_clip(root, start=10)
        self.assert_morph_matches(root, joints, 10)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=clip["clipId"])
        self.assertFalse(cmds.listConnections(controller, source=True, destination=False, type="animCurve"))

    def test_morph_only_vmd_makes_clip(self):
        root, joints = import_morph_model()
        options = dict(MORPH_VMD_OPTIONS, target_model=root, use_animation_layers=False)
        vmd_importer.import_vmd_file(morph_only_vmd(), MORPH_VMD, options)
        base = morph_samples(root, joints)
        cmds.file(new=True, force=True)
        root, joints = import_morph_model()
        clip = te.import_vmd_clip(root, morph_only_vmd(), MORPH_VMD, dict(MORPH_VMD_OPTIONS))
        targets = cmds.timeEditorAnimSource(clip["source"], query=True, targets=True)
        self.assertFalse(any(plug.endswith(".translateX") for plug in targets), targets)
        self.assertTrue(te.is_time_editor_driven(root))
        actual = morph_samples(root, joints)
        for frame in FRAMES:
            self.assertLess(pose_error(actual[frame], base[frame]), 1e-4, str(frame))

    def test_morph_only_vmd_plays_alongside_body_clip(self):
        """A facial VMD gets its own track at its first key instead of queuing after the dance."""
        root, _joints = import_morph_model()
        body = add_morph_clip(root)
        face = te.import_vmd_clip(root, morph_only_vmd(), MORPH_VMD, dict(MORPH_VMD_OPTIONS), name="face")
        self.assertNotEqual(face["track"], body["track"])
        self.assertEqual(cmds.timeEditorClip(face["clipId"], query=True, startTime=True), 0)
        # A later dance still follows the body clip, not the morph track.
        dance = add_morph_clip(root, name="dance")
        self.assertEqual(dance["track"], body["track"])

    def test_follow_track_checks_shared_source_once_but_uses_latest_clip_end(self):
        root, _joints = import_morph_model()
        body = add_morph_clip(root)
        source = body["source"]
        track = body["track"]
        duration = cmds.timeEditorClip(body["clipId"], query=True, duration=True)
        repeat = cmds.timeEditorClip("repeat", animSource=source, track=track, startTime=duration + 10)
        plugs = cmds.timeEditorAnimSource(source, query=True, targets=True)
        with patch.object(cmds, "timeEditorAnimSource", wraps=cmds.timeEditorAnimSource) as query:
            with patch.object(cmds, "ls", wraps=cmds.ls) as resolve:
                follow, end = te._follow_track(track.rsplit(":", 1)[0], plugs)
                resolve.assert_not_called()
        self.assertEqual(query.call_count, 1)
        self.assertEqual(follow, track)
        self.assertEqual(end, duration + 10 + cmds.timeEditorClip(repeat, query=True, duration=True))

    def test_follow_track_matches_short_and_long_names_by_uuid(self):
        root, _joints = import_model()
        clip = add_clip(root)
        tracks = clip["track"].rsplit(":", 1)[0]
        targets = cmds.timeEditorAnimSource(clip["source"], query=True, targets=True)
        plug = next(plug for plug in cmds.ls(targets, long=True) if plug not in targets)
        follow, _end = te._follow_track(tracks, [plug])
        self.assertEqual(follow, clip["track"])

    def test_clip_skips_muted_track(self):
        root, _joints = import_morph_model()
        body = add_morph_clip(root)
        tracks, index = body["track"].rsplit(":", 1)
        cmds.timeEditorTracks(tracks, edit=True, trackIndex=int(index), trackMuted=True)
        second = add_morph_clip(root, name="second")
        self.assertNotEqual(second["track"], body["track"])
        # Still after the muted clip, so unmuting does not average the two.
        self.assertEqual(cmds.timeEditorClip(second["clipId"], query=True, startTime=True),
                         cmds.timeEditorClip(body["clipId"], query=True, startTime=True)
                         + cmds.timeEditorClip(body["clipId"], query=True, duration=True))

    def test_camera_vmd_becomes_camera_clip(self):
        self.camera_baseline(CAMERA_VMD)
        result = add_camera_clip(CAMERA_VMD)
        self.assertEqual(result["clip"], "camera_edge_generated")
        self.assertEqual(curve_payload(), {})
        self.assertTrue(te.is_time_editor_driven(None))
        self.assert_camera_matches(CAMERA_VMD)
        cmds.timeEditorClip(edit=True, moveClip=20, clipId=result["clipId"])
        self.assert_camera_matches(CAMERA_VMD, 20)
        # Ordinary camera keys would be hidden under the clip.
        with self.assertRaises(MMDImportException) as raised:
            import_camera(OTHER_CAMERA_VMD)
        self.assertEqual(raised.exception.reason_code, "time_editor_clip_owns_camera")

    def test_camera_clip_consumes_scene_keys(self):
        self.camera_baseline(CAMERA_VMD)
        self.camera_baseline(OTHER_CAMERA_VMD)
        self.assertTrue(import_camera(OTHER_CAMERA_VMD))
        clip = add_camera_clip(CAMERA_VMD)
        self.assert_camera_matches(CAMERA_VMD)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=clip["clipId"])
        self.assertEqual(curve_payload(), {})
        self.assertFalse(te.is_time_editor_driven(None))

    def test_second_camera_clip_and_removal(self):
        self.camera_baseline(CAMERA_VMD)
        first = add_camera_clip(CAMERA_VMD)
        second = te.import_vmd_clip(None, VmdData().parse_file(str(CAMERA_VMD)), str(CAMERA_VMD),
                                    dict(CAMERA_OPTIONS), name="second", start=100)
        self.assertEqual(first["track"], second["track"])
        self.assert_camera_matches(CAMERA_VMD)
        self.assert_camera_matches(CAMERA_VMD, 100)
        cmds.timeEditorClip(edit=True, removeClip=True, clipId=first["clipId"])
        self.assert_camera_matches(CAMERA_VMD, 100)
