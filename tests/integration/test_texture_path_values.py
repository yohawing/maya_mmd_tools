"""Texture paths outside the ANSI codepage and below the exported PMX folder."""

import unittest

from maya import cmds

from mmd_tools.actions.export_model_action import _relativize_texture_paths
from mmd_tools.adapters.maya_cmds_adapter import MayaCmdsAdapter
from tests.common.maya_test_base import MayaTestBase


class TestTexturePathValues(MayaTestBase):
    def test_string_outside_the_codepage_survives_and_undoes(self):
        plug = cmds.shadingNode("file", asTexture=True) + ".fileTextureName"
        cmds.setAttr(plug, "before.png", type="string")
        cmds.undoInfo(state=True)
        cmds.flushUndo()

        MayaCmdsAdapter().set_attr(plug, "F:/画像/髪♡.png", type="string")
        self.assertEqual(cmds.getAttr(plug), "F:/画像/髪♡.png")
        cmds.undo()
        self.assertEqual(cmds.getAttr(plug), "before.png")

    def test_only_textures_below_the_output_folder_become_relative(self):
        output = self.get_temp_filename("model.pmx")
        inside = self.get_temp_filename("tex/髪.png")
        outside = "Z:/shared/toon.png"
        data = {
            "textures": ["tex/body.png", inside, outside],
            "materials": [{"texture_path": inside, "sphere_texture_path": None, "toon_texture_path": outside}],
        }
        _relativize_texture_paths(data, output)
        self.assertEqual(data["textures"], ["tex/body.png", "tex/髪.png", outside])
        self.assertEqual(
            data["materials"],
            [{"texture_path": "tex/髪.png", "sphere_texture_path": None, "toon_texture_path": outside}],
        )


if __name__ == "__main__":
    unittest.main()
