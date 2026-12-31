"""ライブリグの無い作成シーンへ VMD を読み込んだときの IK・付与ボーンの姿勢。"""

import math
from pathlib import Path
import tempfile

import maya.cmds as cmds

from mmd_tools.actions.export_model_action import ExportModelAction, ExportModelRequest
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.adapters.maya_vmd_prepare_backend import create_maya_bake_timeline_vmd_action
from mmd_tools.core.vmd_data import VmdData
from mmd_tools.core.vmd_data.bone_frame import VmdBoneFrame
from mmd_tools.core.vmd_data.ik_show_hide_frame import VmdIKShowHideFrame
from mmd_tools.io.mmd_importer import import_mmd_file
from tests.common.maya_plugin_setup import load_mmd_tools_plugin
from tests.common.maya_test_base import MayaTestBase
from tests.integration.test_bake_rig_parity import (
    _capture_bone_world_transforms_by_index,
    _capture_runtime_oracle_world_transforms,
    _collect_transform_outliers,
)

FRAMES = [0, 7, 15, 30]
LINEAR = bytes([20] * 8 + [107] * 8) * 4


def _quaternion(x=0.0, z=0.0):
    half_x, half_z = math.radians(x) / 2, math.radians(z) / 2
    return (
        math.sin(half_x) * math.cos(half_z),
        -math.sin(half_x) * math.sin(half_z),
        math.cos(half_x) * math.sin(half_z),
        math.cos(half_x) * math.cos(half_z),
    )


class TestVmdAuthoredSceneDerivedBones(MayaTestBase):
    def setUp(self):
        super().setUp()
        load_mmd_tools_plugin(Path(__file__).resolve().parents[2], cmds_module=cmds)
        created = MayaModelTemplateInitializer(MayaCmdsAdapter(cmds_module=cmds)).create(
            "pmx20-semistandard-v1", "作成モデル", "Authored"
        )
        self.root = created.root
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.pmx = self.directory / "authored.pmx"
        result = ExportModelAction().execute(
            ExportModelRequest(
                str(self.pmx),
                {
                    "current_model_root": self.root,
                    "export_format": "pmx",
                    "ack_warnings": True,
                    "validation_report_dir": str(self.directory),
                },
            )
        )
        self.assertTrue(result.succeeded, result.status_message)

    def _vmd(self, name, bones, ik_enabled=False):
        data = VmdData()
        for bone_name, position, rotation in bones:
            for frame_number, scale in ((0, 0.0), (15, 1.0), (30, 0.5)):
                frame = VmdBoneFrame()
                frame.bone_name = bone_name
                frame.frame_number = frame_number
                frame.position = tuple(value * scale for value in position)
                frame.rotation = _quaternion(*(value * scale for value in rotation))
                frame.interpolation = LINEAR
                data.bone_frames.append(frame)
        states = VmdIKShowHideFrame()
        states.visible = 1
        states.ik_states = [
            (ik_name, int(ik_enabled)) for ik_name in ("左足ＩＫ", "右足ＩＫ", "左つま先ＩＫ", "右つま先ＩＫ")
        ]
        states.ik_count = len(states.ik_states)
        data.ik_show_hide_frames.append(states)
        path = self.directory / f"{name}.vmd"
        data.write_file(str(path))
        return str(path)

    def _leg_motion(self, ik_enabled=False):
        return self._vmd(
            f"leg_{ik_enabled}",
            [
                ("センター", (0.5, -1.0, 0.3), (0, 0)),
                ("左足", (0, 0, 0), (-40, 10)),
                ("左ひざ", (0, 0, 0), (60, 0)),
                ("左足首", (0, 0, 0), (-20, 5)),
                ("左足ＩＫ", (0.4, 1.5, -1.0), (15, 0)),
            ],
            ik_enabled,
        )

    def _import(self, vmd, **options):
        options = {"target_model": self.root, "import_physics": False, "pmx_path": str(self.pmx), **options}
        self.assertTrue(import_mmd_file(vmd, options=options))

    def _assert_matches_runtime(self, vmd):
        actual = _capture_bone_world_transforms_by_index(FRAMES)
        oracle = _capture_runtime_oracle_world_transforms(str(self.pmx), vmd, FRAMES)
        common, positions, rotations = _collect_transform_outliers(actual, oracle, FRAMES)
        self.assertEqual(len(common), len(actual))
        self.assertEqual((positions[:5], rotations[:5]), ([], []))

    def _joint(self, bone_name):
        return next(
            joint
            for joint in cmds.listRelatives(self.root, allDescendents=True, type="joint", fullPath=True)
            if cmds.getAttr(f"{joint}.mmd_bone_name") == bone_name
        )

    def _key_count(self, bone_name):
        cmds.currentTime(15)
        curves = [
            node
            for node in cmds.listHistory(self._joint(bone_name), pruneDagObjects=True) or []
            if cmds.nodeType(node).startswith("animCurve")
        ]
        return max((cmds.keyframe(curve, query=True, keyframeCount=True) for curve in curves), default=0)

    def test_append_bones_follow_fk_motion(self):
        vmd = self._leg_motion()
        self._import(vmd)
        self._assert_matches_runtime(vmd)
        # IK が一度も有効にならない脚は、編集しやすい元のキーのまま残す。
        self.assertEqual(self._key_count("左ひざ"), 3)

    def test_ik_links_and_append_bones_follow_ik_motion(self):
        vmd = self._leg_motion(ik_enabled=True)
        self._import(vmd)
        self._assert_matches_runtime(vmd)

    def test_bake_mode_without_pmx_source(self):
        vmd = self._leg_motion(ik_enabled=True)
        self._import(vmd, bake_motion=True, pmx_path=None)
        self._assert_matches_runtime(vmd)

    def test_reimport_replaces_derived_keys(self):
        self._import(self._leg_motion(ik_enabled=True))
        self.assertGreater(self._key_count("左足D"), 0)
        for layered in (True, False):
            with self.subTest(use_animation_layers=layered):
                options = {"clear_existing_motion": True, "use_animation_layers": layered}
                vmd = self._leg_motion()
                self._import(vmd, **options)
                self._assert_matches_runtime(vmd)
                head_only = self._vmd("head", [("頭", (0, 0, 0), (20, 0))])
                self._import(head_only, **options)
                self.assertEqual(self._key_count("左足D"), 0)

    def test_exported_vmd_reproduces_the_scene(self):
        for ik_enabled in (False, True):
            with self.subTest(ik_enabled=ik_enabled):
                self._import(self._leg_motion(ik_enabled), clear_existing_motion=True)
                # 付与とは別に D 骨自身を動かした分も、書き出しに残す。
                rotate = f"{self._joint('左ひざD')}.rotateY"
                for frame in FRAMES:
                    cmds.currentTime(frame)
                    cmds.setKeyframe(rotate, time=frame, value=cmds.getAttr(rotate) + frame)
                exported = str(self.directory / f"exported_{ik_enabled}.vmd")
                result = create_maya_bake_timeline_vmd_action().execute_one_shot(
                    {
                        "file_path": exported,
                        "options": {
                            "target_model": self.root,
                            "current_model_root": self.root,
                            "frame_range": (FRAMES[0], FRAMES[-1]),
                            "export_strategy": "bake_timeline",
                        },
                    },
                    acknowledge_warnings=True,
                    write_report=False,
                )
                self.assertTrue(result.succeeded, result.status_message)
                self._assert_matches_runtime(exported)
