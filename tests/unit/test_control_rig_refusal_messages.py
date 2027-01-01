"""User-correctable Control Rig errors retain their original Python contracts."""

import json
from pathlib import Path
from string import Formatter
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from mmd_tools.core import mmd_control_rig_arm_ik as arm
from mmd_tools.core import mmd_control_rig_builder as builder
from mmd_tools.core import mmd_control_rig_leg_bake as leg
from mmd_tools.core import mmd_control_rig_motion as motion
from mmd_tools.core import mmd_control_rig_range as rig_range
from mmd_tools.core import mmd_time_editor
from mmd_tools.core import physics_controls as secondary
from mmd_tools.ui.translations import UITranslator

ROOT = "|model"


class TestControlRigRefusalMessages(TestCase):
    def setUp(self):
        self.cmds = Mock()
        self.cmds.ls.side_effect = lambda node, **kwargs: [node]
        self.translator = UITranslator.instance()
        self.addCleanup(self.translator.set_language, self.translator.get_language())
        self.translator.set_language("ja")

    def assert_refusal(self, caught, kind, english, reason, *words):
        error = caught.exception
        self.assertIs(type(error), kind)
        self.assertEqual(error.args, (english,))
        self.cmds.undoInfo.assert_not_called()
        self.cmds.createNode.assert_not_called()
        self.cmds.currentTime.assert_not_called()
        self.cmds.setAttr.assert_not_called()
        self.assertEqual(getattr(error, "reason_code", None), reason)
        from mmd_tools.ui.control_rig_manager import ControlRigManagerWindow
        manager = SimpleNamespace(message_label=Mock(), _translator=self.translator)
        ControlRigManagerWindow._set_status(manager, "status_error", error=error)
        text = manager.message_label.setText.call_args.args[0]
        self.assertNotIn(english, text)
        for word in (*words, "ください"):
            self.assertIn(word, text)
        return text

    def test_range_and_direction_specific_state(self):
        invalid = "Invalid rig state or frame range for bake"
        for state, to_control, span, english, code, word in (
            ("EDIT", False, None, invalid, "bake_range_invalid", "開始"),
            ("EDIT", False, ("x", 2), "automatic Control Rig bake frame_range must contain two numbers",
             "bake_range_invalid", "開始"),
            ("EDIT", False, (3, 2), "automatic Control Rig bake frame_range must be finite and ordered",
             "bake_range_invalid", "開始"),
            ("EDIT", True, (1, 1), invalid, "bake_control_state", "MMD"),
            ("ATTACHED", False, (1, 1), invalid, "bake_mmd_state", "編集"),
        ):
            with self.subTest(span=span, state=state), patch.object(mmd_time_editor, "is_time_editor_driven",
                                                                  return_value=False), patch.object(
                rig_range, "read_mmd_control_rig_metadata", return_value={"state": state}
            ):
                with self.assertRaises(builder.MmdControlRigBuildError) as caught:
                    rig_range.bake_rig_range(ROOT, to_control=to_control, frame_range=span, cmds_module=self.cmds)
                self.assert_refusal(caught, builder.MmdControlRigBuildError, english, code, word)

    def test_secondary_build(self):
        base = SimpleNamespace(control_group="|model|Controls")
        self.cmds.listRelatives.return_value = []
        for existing, rig, english, code, word in (
            ({"world": "world"}, base, "Secondary controls already exist", "secondary_exists", "削除"),
            (None, None, "Set up the Control Rig before creating physics controllers", "secondary_rig_required", "セットアップ"),
            (None, base, "No physics-driven bones with a live physics driver were found", "secondary_no_driver", "物理"),
        ):
            with self.subTest(code=code), patch.object(secondary, "_read", return_value=existing), patch.object(
                builder, "inspect_mmd_control_rig", return_value=rig
            ):
                with self.assertRaises(ValueError) as caught:
                    secondary.build_physics_controls(ROOT, cmds_module=self.cmds)
                self.assert_refusal(caught, ValueError, english, code, word)

    def test_secondary_bake(self):
        for enabled, end, english, code, word in (
            (False, 5, "Enable physics before baking secondary controls", "secondary_physics_required", "有効"),
            (True, 1, "Bake end must not precede start", "secondary_range_invalid", "終了"),
        ):
            self.cmds.getAttr.return_value = enabled
            with self.subTest(code=code), patch.object(secondary, "_read", return_value={"world": "world"}):
                with self.assertRaises(ValueError) as caught:
                    secondary.bake_physics_controls(ROOT, frame_range=(2, end), cmds_module=self.cmds)
                self.assert_refusal(caught, ValueError, english, code, word)

    def test_twist_route_does_not_suggest_removing_layers(self):
        roles = ("right_arm", "right_elbow", "right_wrist")
        metadata = dict(state="EDIT", owner="CONTROL_OWNED", controls={role: role for role in roles},
                        bindings={role: {"jointUuid": role + "Joint"} for role in roles})
        for flag in ("twistController", "fixedAxisTwist"):
            channels = [{"control": "right_arm.rotateZ", flag: True}]
            with self.subTest(flag=flag), patch.object(arm, "read_mmd_control_rig_metadata", return_value=metadata), \
                    patch.object(motion, "_resolve_edit_journal", return_value=([], channels, [])):
                with self.assertRaises(builder.MmdControlRigBuildError) as caught:
                    arm.enable_arm_ik(ROOT, "right", cmds_module=self.cmds)
                text = self.assert_refusal(caught, builder.MmdControlRigBuildError,
                                           "arm IK does not support layered or twist control routes",
                                           "arm_ik_twist_route", "捩り", "FK")
                self.assertNotIn("レイヤー", text)

    def test_leg_and_toe_in_different_modes(self):
        metadata = dict(state="EDIT", owner="CONTROL_OWNED",
                        controls={"right_" + role: role for role in ("leg", "knee", "foot_ik", "toe_ik")})
        self.cmds.getAttr.side_effect = lambda plug: plug == "toe_ik.ikEnabled"
        with patch("mmd_tools.core.mmd_control_rig_arm_bake.read_mmd_control_rig_metadata", return_value=metadata):
            with self.assertRaises(builder.MmdControlRigBuildError) as caught:
                leg.bake_leg_fk_to_ik(ROOT, "right", frame_range=(1, 5), cmds_module=self.cmds)
        self.assert_refusal(caught, builder.MmdControlRigBuildError,
                            "Leg and toe must both be in the source mode before baking", "leg_bake_source_mode", "脚", "つま先")

    def test_time_editor_blocks_restore(self):
        with patch.object(mmd_time_editor, "is_time_editor_driven", return_value=True):
            with self.assertRaises(ValueError) as caught:
                mmd_time_editor.require_direct_rig_edit(ROOT)
        self.assert_refusal(caught, ValueError, "This model is driven by Time Editor clips. "
                            "Remove its clips in the Time Editor first, then try again", "rig_time_editor", "クリップ", "削除")

    def test_unclassified_exception_keeps_english_even_for_known_text(self):
        from mmd_tools.ui.control_rig_manager import ControlRigManagerWindow
        manager = SimpleNamespace(message_label=Mock(), _translator=self.translator)
        error = ValueError("Secondary controls already exist")
        ControlRigManagerWindow._set_status(manager, "status_error", error=error)
        manager.message_label.setText.assert_called_once_with(
            self.translator.translate("status_error", "control_rig_manager").format(error=error))

    def test_secondary_action_uses_the_current_language(self):
        from mmd_tools.ui.control_rig_manager import ControlRigManagerWindow

        manager = SimpleNamespace(selected_model_root=lambda: ROOT, message_label=Mock(),
                                  _maya_cmds=lambda: self.cmds, _translator=self.translator)
        manager._set_status = ControlRigManagerWindow._set_status.__get__(manager)
        with patch.object(secondary, "_read", return_value={"world": "world"}):
            for language, action in (("ja", "削除"), ("en", "Remove"), ("zh-CN", "删除"), ("zh-TW", "刪除")):
                with self.subTest(language=language):
                    self.translator.set_language(language)
                    ControlRigManagerWindow.perform_secondary_action(manager, "build")
                    message = manager.message_label.setText.call_args.args[0]
                    self.assertIn(action, message)
                    self.assertNotIn("secondary_exists", message)

    def test_four_languages_have_matching_refusals_and_placeholders(self):
        directory = Path(__file__).resolve().parents[2] / "mmd_tools/ui/translations"
        catalogs = {}
        for locale in ("ja", "en", "zh_cn", "zh_tw"):
            data = json.loads((directory / (locale + ".json")).read_text(encoding="utf-8"))
            sections = [group for group in data.values() if isinstance(group, dict) and "rig_layer" in group]
            self.assertEqual(len(sections), 1, locale)
            messages = dict(sections[0], arm_bake_conflict=data["animation_toolset"]["arm_bake_conflict"])
            messages["bake_skipped_ik"] = data["animation_toolset"]["bake_skipped_ik"]
            self.assertIn("IK", messages["secondary_all_ik_links"])
            notice = messages["bake_skipped_ik"].format(count=7, names="髪A")
            self.assertIn("髪A", notice)
            self.assertIn("7", notice)
            catalogs[locale] = {}
            for key, value in messages.items():
                self.assertTrue(value.strip(), (locale, key))
                self.assertNotEqual(value, key)
                catalogs[locale][key] = {field for _, field, _, _ in Formatter().parse(value) if field is not None}
            self.assertEqual(catalogs[locale], catalogs["ja"])
            self.assertEqual(catalogs[locale]["arm_bake_conflict"], {"side"})
            if locale == "ja":
                self.assertIn("ください", messages["arm_bake_conflict"])
