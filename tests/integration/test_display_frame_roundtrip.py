"""実PMXとMaya sceneを介した表示枠metadataの往復を検証する。"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from maya import cmds

from mmd_tools.adapters.maya_authoring_factory import build_maya_authoring_composition
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from mmd_tools.adapters.maya_model_authoring_coordinator import (
    MayaModelAuthoringCoordinatorError,
)
from mmd_tools.adapters.maya_model_template_initializer import MayaModelTemplateInitializer
from mmd_tools.converters.export_scene_collector import ExportSceneCollector
from mmd_tools.core.constants import ATTR_MMD_DISPLAY_FRAMES_JSON
from mmd_tools.core.display_frame_metadata import is_facial_frame
from mmd_tools.core.mmd_parser import parse_pmx_file
from mmd_tools.core.model_authoring_spec import MmdMorphSpec
from mmd_tools.io.mmd_importer import import_mmd_file
from mmd_tools.io.pmx_exporter import PmxExporter
from tests.common.maya_plugin_setup import load_mmd_tools_plugin
from tests.common.maya_test_base import MayaTestBase

FIXTURE_PATH = Path(__file__).resolve().parents[1] / "data" / "physics" / "test_hair_physics.pmx"


@unittest.skipUnless(FIXTURE_PATH.exists(), "display-frame fixture not found")
class TestDisplayFrameRoundTrip(MayaTestBase):
    """表示枠の順序、名称、flag、bone/morph要素を実ファイルで保持する。"""

    @staticmethod
    def _import_fixture(path: Path) -> str:
        return import_mmd_file(
            str(path),
            options={
                "import_physics": False,
                "create_mmd_shaders": False,
                "setup_rig": False,
                "use_cpp_fast_load": False,
                "use_native_pmx_parse": False,
                "require_native_pmx_parse": False,
            },
        )

    def test_edits_survive_scene_save_export_and_fresh_reimport(self):
        root = self._import_fixture(FIXTURE_PATH)
        plug = f"{root}.{ATTR_MMD_DISPLAY_FRAMES_JSON}"
        frames = json.loads(cmds.getAttr(plug))
        edited_frame = {
            "name": "編集枠",
            "name_english": "Edited Frame",
            "special_flag": 0,
            "elements": [{"type": 0, "index": 0}, {"type": 1, "index": 1}],
        }
        frames.insert(2, edited_frame)
        expected_json = json.dumps(frames, ensure_ascii=False, separators=(",", ":"))
        cmds.setAttr(plug, expected_json, type="string")

        with tempfile.TemporaryDirectory() as temp_dir:
            scene_path = Path(temp_dir) / "display_frame_roundtrip.ma"
            export_path = Path(temp_dir) / "display_frame_roundtrip.pmx"
            cmds.file(rename=str(scene_path))
            cmds.file(save=True, type="mayaAscii", force=True)
            cmds.file(new=True, force=True)
            cmds.file(str(scene_path), open=True, force=True)

            self.assertEqual(json.loads(cmds.getAttr(plug)), frames)
            collected = ExportSceneCollector().collect_from_model_root(root)
            PmxExporter().export_pmx_model(str(export_path), collected)
            exported = parse_pmx_file(str(export_path), use_native_pmx_parse=False)
            self.assertEqual(exported.display_frames[2].name, "編集枠")
            self.assertEqual(exported.display_frames[2].name_english, "Edited Frame")
            self.assertEqual(exported.display_frames[2].special_flag, 0)
            self.assertEqual(exported.display_frames[2].elements, edited_frame["elements"])

            cmds.file(new=True, force=True)
            reimported_root = self._import_fixture(export_path)
            reimported_frames = json.loads(
                cmds.getAttr(f"{reimported_root}.{ATTR_MMD_DISPLAY_FRAMES_JSON}")
            )

        self.assertEqual(reimported_frames, frames)


class TestMorphAuthoringDisplayFrames(MayaTestBase):
    """モーフの追加・削除・並べ替えに表情枠の番号が追従する。"""

    def setUp(self):
        super().setUp()
        load_mmd_tools_plugin(Path(__file__).resolve().parents[2], cmds_module=cmds)
        cmds.undoInfo(state=True, infinity=True)
        created = MayaModelTemplateInitializer(MayaCmdsAdapter(cmds_module=cmds)).create(
            "pmx20-basic-v1", "枠テスト", "FrameTest"
        )
        self.root = created.root
        self.coordinator = build_maya_authoring_composition(cmds).coordinator
        for name in ("a", "b", "c"):
            self.coordinator.create_morph(self.root, MmdMorphSpec(name, morph_type="bone", panel=3))

    def _facial_frame(self):
        frames = json.loads(cmds.getAttr(f"{self.root}.{ATTR_MMD_DISPLAY_FRAMES_JSON}"))
        return next(frame for frame in frames if is_facial_frame(frame))

    def _facial_names(self):
        names = {morph.index: morph.name for morph in self.coordinator.read_spec(self.root).morphs}
        elements = self._facial_frame()["elements"]
        self.assertTrue(all(element["type"] == 1 for element in elements))
        return [names.get(element["index"]) for element in elements]

    def test_unassigned_elements_do_not_block_morph_edits(self):
        """PMX files may list -1 (no bone) in a display frame."""
        plug = f"{self.root}.{ATTR_MMD_DISPLAY_FRAMES_JSON}"
        frames = json.loads(cmds.getAttr(plug))
        frames.append(
            {"name": "空", "name_english": "", "special_flag": 0, "elements": [{"type": 0, "index": -1}]}
        )
        cmds.setAttr(plug, json.dumps(frames, ensure_ascii=False), type="string")

        self.coordinator.create_morph(self.root, MmdMorphSpec("d", morph_type="bone", panel=3))

        self.assertEqual(self._facial_names(), ["a", "b", "c", "d"])
        self.assertEqual(json.loads(cmds.getAttr(plug))[-1]["elements"], [{"type": 0, "index": -1}])

    def test_created_morphs_are_listed_and_undoable(self):
        self.assertEqual(self._facial_frame()["name"], "表情")
        self.assertEqual(self._facial_names(), ["a", "b", "c"])
        cmds.undo()
        self.assertEqual(self._facial_names(), ["a", "b"])
        cmds.redo()
        self.assertEqual(self._facial_names(), ["a", "b", "c"])

    def test_rejected_create_keeps_the_previous_user_operation(self):
        cmds.createNode("transform", name="userNode")
        with self.assertRaises(MayaModelAuthoringCoordinatorError):
            self.coordinator.create_morph(self.root, MmdMorphSpec("impulse", morph_type="impulse"))
        self.assertTrue(cmds.objExists("userNode"))
        self.assertEqual(self._facial_names(), ["a", "b", "c"])

    def test_delete_and_reindex_keep_the_same_morphs(self):
        self.coordinator.delete_morph(self.root, 1)
        self.assertEqual(self._facial_names(), ["a", "c"])
        cmds.undo()
        self.assertEqual(self._facial_names(), ["a", "b", "c"])
        self.coordinator.reindex_morphs(self.root, [2, 0, 1])
        self.assertEqual(self._facial_names(), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
