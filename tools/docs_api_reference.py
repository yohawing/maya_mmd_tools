"""Generate the one-page Python API reference from signatures and docstrings."""

import ast
from pathlib import Path
import re
import sys


# (heading, module, {function: "" or class: public members})
PUBLIC = [
    ("Import", "io.mmd_importer", {
        "import_model": "", "import_vmd": "", "ImportResult": "root warnings profile",
    }),
    ("Models", "services.scene_model_service", {
        "SceneModelService": "list_mmd_models resolve_model_from_selection get_model_skeleton",
    }),
    ("Materials, bones and morphs", "adapters.maya_authoring_factory", {
        "build_maya_authoring_composition": "", "MayaAuthoringComposition": "coordinator",
    }),
    ("", "adapters.maya_model_authoring_coordinator", {
        "MayaModelAuthoringCoordinator": "read_spec update_material update_bone update_morph "
        "create_material duplicate_material delete_material create_morph replace_morph_offsets delete_morph",
    }),
    ("", "core.model_authoring_spec", {
        "MmdModelAuthoringSpec": "materials bones morphs",
        "MmdMaterialSpec": "index name name_english diffuse specular specular_coefficient ambient draw_flags "
        "edge_color edge_size texture_path sphere_texture_path sphere_mode shared_toon toon_texture_index "
        "toon_texture_path memo binding_identity",
        "MmdBoneSpec": "index name name_english parent_index transform_layer flags grant_parent_index grant_ratio "
        "grant_local fixed_axis local_axis_x local_axis_z external_parent_key ik_target_index ik_loop_count "
        "ik_limit_radian ik_links rest_position binding_identity",
        "MmdMorphSpec": "index name name_english panel morph_type offsets binding_identity",
    }),
    ("Physics", "core.physics_authoring", {
        "read_rigid_bodies": "", "read_joints": "", "update_rigid_body": "", "update_joint": "",
        "create_rigid_body": "", "create_joint": "", "duplicate_rigid_body": "", "duplicate_joint": "",
        "delete_rigid_body": "", "delete_joint": "", "set_physics_enabled": "",
    }),
    ("", "core.model_authoring_spec", {
        "MmdRigidBodySpec": "index name name_english shape shape_size physics_mode related_bone pmx_position "
        "pmx_rotation_degrees collision_group collision_mask mass linear_damping angular_damping restitution "
        "friction binding_identity",
        "MmdJointSpec": "index name name_english joint_type rigid_body_a rigid_body_b pmx_position "
        "pmx_rotation_degrees translation_limit_min translation_limit_max rotation_limit_min_degrees "
        "rotation_limit_max_degrees spring_translation spring_rotation binding_identity",
    }),
    ("MMD Control Rig", "core.mmd_control_rig_builder", {"build_mmd_control_rig": ""}),
    ("", "core.mmd_control_rig_motion", {
        "enter_mmd_control_rig_edit": "", "bake_mmd_control_rig": "",
        "restore_and_remove_mmd_control_rig": "",
    }),
    ("Export (experimental)", "services.export_workflow_service", {
        "ExportWorkflowRequest": "file_path current_model_root export_format require_target source_path "
        "validation_report_dir validation_report_evidence authoring_semantics export_target export_strategy "
        "frame_range start_frame end_frame motion_scale model_name cameras lights "
        "bake_timeline_exact_run_reduction model_file",
        "ExportWorkflowService": "validate execute",
        "ExportWorkflowResult": "state succeeded report warnings metadata error",
    }),
    ("HumanIK (experimental)", "core.humanik_frontend", {
        "HumanIkFrontendSession": "setup_and_characterize enter_source_mode enter_external_source_mode "
        "create_control_rig enter_target_mode bake_to_mmd_rig bake_to_control_rig bake_from_control_rig restore_mmd_rig",
        "HumanIkFrontendBinding": "model_root character profile control_rig_created",
    }),
    ("", "core.humanik_preview", {"HumanIkTargetPreview": "source_character target_character active"}),
    ("", "core.humanik_bake", {"HumanIkBakeResult": "start end key_count routes max_error warnings"}),
    ("", "core.humanik_control_rig", {"HumanIkControlRigBakeResult": "character start end command"}),
]
# Injection points for tests and the UI; scripts never pass these.
HIDDEN = {"self", "cmds_module", "registry_api", "spec"}
# Shorter package path to import from, where the package re-exports the names.
PACKAGE = {"io.mmd_importer": "io"}
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/api/reference.md"


def summary(node, where):
    """Return the docstring text before its sections, and the Options list if there is one."""
    doc = ast.get_docstring(node) or ""
    if not doc or not doc.isascii():
        raise ValueError(f"{where}: an English docstring is required")
    lines = [re.split(r"^(?:Args|Returns|Raises|Options|Attributes):$", doc, flags=re.M)[0].strip()]
    options = re.search(r"^Options:\n((?:    .*\n?)+)", doc, flags=re.M)
    if options:
        # Bullets instead of a table: long keys push the last columns off phone screens.
        lines += ["", *(re.sub(r"^    (\w+)", r"- `\1`", line) for line in options[1].splitlines())]
    return lines


def signature(func, owner=""):
    args = func.args
    if args.vararg or args.kwarg or args.posonlyargs:
        raise ValueError(f"{owner}{func.name}: name every public argument")
    plain = args.args
    defaults = [None] * (len(plain) - len(args.defaults)) + args.defaults
    split = len(plain)
    parts = []
    for index, (arg, default) in enumerate(zip(plain + args.kwonlyargs, defaults + args.kw_defaults)):
        if index == split:
            parts.append("*")
        if arg.arg not in HIDDEN:
            text = ast.unparse(arg)
            if default is not None:
                text += (" = " if arg.annotation else "=") + ast.unparse(default)
            parts.append(text)
    if parts and parts[-1] == "*":
        parts.pop()
    returns = f" -> {ast.unparse(func.returns)}" if func.returns else ""
    line = f"{owner}{func.name}({', '.join(parts)}){returns}"
    if len(line) <= 80:
        return line
    return f"{owner}{func.name}(\n    " + ",\n    ".join(parts) + f",\n){returns}"


def code(*lines):
    return ["", "```python", *lines, "```", ""]


def class_lines(cls, members, where):
    fields = {n.target.id: n for n in cls.body if isinstance(n, ast.AnnAssign)}
    funcs = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    missing = [name for name in members if name not in fields and name not in funcs]
    if missing:
        raise ValueError(f"{where}: {missing} not found")
    attributes = []
    for name in members:
        if name in fields:
            default = fields[name].value
            suffix = f" = {ast.unparse(default)}" if isinstance(default, ast.Constant) else ""
            attributes.append(f"{name}: {ast.unparse(fields[name].annotation)}{suffix}")
        elif funcs[name].decorator_list:
            attributes.append(f"{name}: {ast.unparse(funcs[name].returns)}")
    lines = summary(cls, where)
    if attributes:
        lines += code(*attributes)
    for name in members:
        if name in funcs and not funcs[name].decorator_list:
            lines += ["", f"#### {name}", *code(signature(funcs[name])), *summary(funcs[name], f"{where}.{name}")]
    return lines


def generate(output=OUTPUT):
    lines = ["---", "title: Python API reference", "---", ""]
    for heading, module, names in PUBLIC:
        path = f"mmd_tools/{module.replace('.', '/')}.py"
        tree = ast.parse((ROOT / path).read_bytes(), filename=path)
        nodes = {n.name: n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
        if heading:
            lines += ["", f"## {heading}"]
        lines += code(f"from mmd_tools.{PACKAGE.get(module, module)} import {', '.join(names)}")
        for name, members in names.items():
            where = f"{path}: {name}"
            if name not in nodes:
                raise ValueError(f"{where} not found")
            lines += ["", f"### {name}", ""]
            if isinstance(nodes[name], ast.ClassDef):
                lines += class_lines(nodes[name], members.split(), where)
            else:
                lines += [*code(signature(nodes[name])), *summary(nodes[name], where)]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)) + "\n"
    output.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    try:
        generate()
    except (ValueError, OSError, SyntaxError) as error:
        sys.exit(str(error))
