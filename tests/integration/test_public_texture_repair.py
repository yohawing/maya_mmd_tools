"""Maya checks for repairing the textures of one model from Python."""
from pathlib import Path
import shutil

from maya import cmds

from mmd_tools.core.maya_material_utils import repair_texture_paths
from mmd_tools.io import import_model
from tests.common.maya_test_base import MayaTestBase

ROOT = Path(__file__).resolve().parents[2]


class TestPublicTextureRepair(MayaTestBase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.load_plugin(str(ROOT / "mmd_tools/plugin_main.py"))

    def setUp(self):
        super().setUp()
        self.folder = Path(self.temp_dir) / "モデル"
        shutil.copytree(ROOT / "tests/data/tex", self.folder / "tex")
        shutil.copy(ROOT / "tests/data/yw_test_model.pmx", self.folder)
        workspace = cmds.workspace(query=True, rootDirectory=True)
        self.addCleanup(cmds.workspace, workspace, openWorkspace=True)
        cmds.workspace(self.temp_dir, openWorkspace=True)

    def _import(self):
        return import_model(
            str(self.folder / "yw_test_model.pmx"), import_physics=False, auto_resolve_textures=False
        ).model_root

    @staticmethod
    def _paths(nodes):
        return [cmds.getAttr(f"{node}.fileTextureName") for node in nodes]

    def test_only_the_given_model_is_repaired(self):
        first, second = self._import(), self._import()
        before = {node: self._paths([node])[0] for node in cmds.ls(type="file")}
        result = repair_texture_paths(first)
        self.assertTrue(result.resolved)
        self.assertEqual(result.unresolved, [])
        for path in self._paths(result.resolved):
            self.assertTrue(path.isascii(), path)
            self.assertTrue(Path(path).is_file(), path)
        others = [node for node in before if node not in result.resolved]
        self.assertEqual(self._paths(others), [before[node] for node in others])
        self.assertEqual(repair_texture_paths(first), ([], []))
        self.assertTrue(set(repair_texture_paths(second).resolved).isdisjoint(result.resolved))

    def test_missing_files_are_reported(self):
        root = self._import()
        shutil.rmtree(self.folder / "tex")
        result = repair_texture_paths(root)
        self.assertEqual(result.resolved, [])
        self.assertTrue(result.unresolved)
        with self.assertRaises(ValueError):
            repair_texture_paths("missing")
