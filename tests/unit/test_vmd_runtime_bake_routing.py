"""VMD runtime bake routing and source resolution tests."""

import os
import tempfile
from pathlib import Path
from unittest.mock import patch

import maya.cmds as cmds

import mmd_tools.converters.vmd_converter as vmd_converter_module
from mmd_tools.converters.vmd_converter import VmdConverter
from tests.common.maya_test_base import MayaTestBase
from tests.common.vmd_mock import create_test_vmd_data


class TestVmdRuntimeBakeRouting(MayaTestBase):
    """Runtime bake entrypoint, routing, and source recovery tests."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._previous_skip_shader_override = os.environ.get("MMD_TOOLS_SKIP_SHADER_OVERRIDE")
        os.environ["MMD_TOOLS_SKIP_SHADER_OVERRIDE"] = "1"
        plugin_path = Path(__file__).resolve().parents[2] / "mmd_tools" / "plugin_main.py"
        if not cmds.pluginInfo(str(plugin_path), query=True, loaded=True):
            cls.plugins_loaded.extend(cmds.loadPlugin(str(plugin_path), quiet=True) or [])

    @classmethod
    def tearDownClass(cls):
        try:
            super().tearDownClass()
        finally:
            previous = cls._previous_skip_shader_override
            if previous is None:
                os.environ.pop("MMD_TOOLS_SKIP_SHADER_OVERRIDE", None)
            else:
                os.environ["MMD_TOOLS_SKIP_SHADER_OVERRIDE"] = previous

    def setUp(self):
        super().setUp()
        self.converter = VmdConverter()

    def test_runtime_bake_infrastructure(self):
        """Phase 1 runtime bake のインフラテスト (native なし環境でも安全)"""
        vmd_data = create_test_vmd_data()
        self.converter.set_bone_name_mapping({"センター": "center"})

        # This infrastructure probe intentionally uses opaque bytes and no
        # PMX source.  Keep it on the scene-path smoke route without claiming
        # registered sparse parity.
        with patch.object(
            self.converter,
            "_compiled_registered_sparse_frames",
            return_value=(tuple(vmd_data.bone_frames), {}),
        ):
            res = self.converter.convert(
                vmd_data,
                vmd_bytes=b"dummy",
                pmx_bytes=None,
                pmx_path=None,
                target_model="model_root",
            )
        self.assertIsInstance(res, bool)

        self.assertFalse(self.converter._should_use_mmd_runtime_bake(b"vmd", None, "/nonexistent.pmx"))

    def test_should_use_mmd_runtime_bake_accepts_bake_pmx_rejects_pmd(self):
        """Bake mode は PMX 入力で runtime bake を使い、PMD 入力では無効"""
        with tempfile.TemporaryDirectory() as temp_dir:
            pmx_path = os.path.join(temp_dir, "model.pmx")
            pmd_path = os.path.join(temp_dir, "model.pmd")
            open(pmx_path, "wb").close()
            open(pmd_path, "wb").close()

            with patch.object(vmd_converter_module, "HAS_MMD_RUNTIME", True), patch.object(
                vmd_converter_module,
                "is_mmd_runtime_available",
                return_value=True,
            ):
                self.assertTrue(
                    self.converter._should_use_mmd_runtime_bake(
                        vmd_bytes=b"vmd",
                        pmx_bytes=None,
                        pmx_path=pmx_path,
                        bake_motion=True,
                    )
                )
                self.assertFalse(
                    self.converter._should_use_mmd_runtime_bake(
                        vmd_bytes=b"vmd",
                        pmx_bytes=None,
                        pmx_path=pmd_path,
                        bake_motion=True,
                    )
                )
                self.assertTrue(
                    self.converter._should_use_mmd_runtime_bake(
                        vmd_bytes=b"vmd",
                        pmx_bytes=b"pmx",
                        pmx_path=pmd_path,
                        bake_motion=True,
                    )
                )

    def test_live_rig_target_uses_sparse_vmd_path(self):
        """Rig mode でも VMD import は runtime dense bake に逃げない"""
        joint = cmds.joint(name="runtime_live_rig_target_joint")
        ik_node = cmds.createNode("mmdCcdIk", name="runtime_live_rig_ik")
        cmds.connectAttr(f"{ik_node}.outputRotate[0]", f"{joint}.rotate", force=True)
        self.converter.bone_name_mapping = {"左足ＩＫ": joint}

        with tempfile.TemporaryDirectory() as temp_dir:
            pmx_path = os.path.join(temp_dir, "model.pmx")
            open(pmx_path, "wb").close()

            with patch.object(vmd_converter_module, "HAS_MMD_RUNTIME", True), patch.object(
                vmd_converter_module,
                "is_mmd_runtime_available",
                return_value=True,
            ):
                self.assertFalse(
                    self.converter._should_use_mmd_runtime_bake(
                        vmd_bytes=b"vmd",
                        pmx_bytes=None,
                        pmx_path=pmx_path,
                        live_rig_target=True,
                    )
                )

        cmds.delete(ik_node, joint)

    def test_resolve_runtime_bake_sources_uses_vmd_source_file_and_scene_pmx(self):
        """convert 直呼びでも VmdData.source_file と model root の mmd_source_file から runtime 入力を復元する"""
        with tempfile.TemporaryDirectory() as temp_dir:
            vmd_path = os.path.join(temp_dir, "motion.vmd")
            pmx_path = os.path.join(temp_dir, "model.pmx")
            with open(vmd_path, "wb") as file:
                file.write(b"vmd-bytes")
            with open(pmx_path, "wb") as file:
                file.write(b"pmx-bytes")

            root = cmds.group(empty=True, name="runtime_source_model_root")
            cmds.addAttr(root, longName="mmd_source_file", dataType="string")
            cmds.setAttr(f"{root}.mmd_source_file", pmx_path, type="string")
            vmd_data = create_test_vmd_data()
            vmd_data.source_file = vmd_path

            logger_mock = self.converter.logger
            with patch.object(logger_mock, "info") as info_mock, patch.object(
                logger_mock, "debug"
            ) as debug_mock:
                vmd_bytes, pmx_bytes, resolved_pmx_path = self.converter._resolve_runtime_bake_sources(
                    vmd_data,
                    vmd_bytes=None,
                    pmx_bytes=None,
                    pmx_path=None,
                )

            self.assertEqual(vmd_bytes, b"vmd-bytes")
            self.assertIsNone(pmx_bytes)
            self.assertEqual(resolved_pmx_path, pmx_path)

            # Restored-source details are internal routing: DEBUG only, not INFO.
            # Python 3.7 互換: call[0] で位置引数タプルを取る（_Call.args は使わない）
            debug_msgs = [call[0][0] for call in debug_mock.call_args_list if call[0]]
            info_msgs = [call[0][0] for call in info_mock.call_args_list if call[0]]
            vmd_restored = "Restored VMD bytes for runtime bake from VMD source_file: %s" % vmd_path
            pmx_restored = "Restored PMX source from scene mmd_source_file: %s" % pmx_path
            self.assertIn(vmd_restored, debug_msgs)
            self.assertIn(pmx_restored, debug_msgs)
            self.assertNotIn(vmd_restored, info_msgs)
            self.assertNotIn(pmx_restored, info_msgs)

            cmds.delete(root)
