"""Generate the Python API reference pages from signatures and docstrings."""

import ast
import json
from pathlib import Path
import re
import sys


# One page per public module name: (module, {function: "" or class: public members})
PUBLIC = [
    ("io.mmd_importer", {
        "import_model": "", "import_vmd": "", "ImportResult": "model_root warnings diagnostics",
    }),
    ("io.vpd_importer", {"import_vpd": ""}),
    ("io.exporter", {
        "ExportRequest": "file_path model_root export_format require_model source_path "
        "validation_report_dir validation_report_evidence authoring_semantics export_target export_strategy "
        "frame_range motion_scale model_name cameras lights "
        "reduce_constant_keys model_file",
        "Exporter": "validate export",
        "ExportResult": "state succeeded report issues metadata error validation_report_artifacts",
    }),
    ("validation.export_validator", {
        "ExportValidationReport": "issues is_blocking summary",
        "ExportValidationIssue": "code severity blocking path reason action",
    }),
    ("validation.report_artifacts", {"ValidationReportArtifactPaths": "run_directory json_path markdown_path"}),
    ("core.mmd_parser", {"parse_mmd_file": ""}),
    ("core.pmx_data", {
        "PmxData": "header vertices faces materials bones morphs display_frames rigid_bodies joints textures",
    }),
    ("core.pmx_data.header", {
        "PmxHeader": "version additional_uv model_name model_name_english comment comment_english",
    }),
    ("core.pmx_data.vertex", {
        "PmxVertex": "position normal uv additional_uvs weight_transform_type bone_indices bone_weights "
        "sdef_c sdef_r0 sdef_r1 edge_magnification",
    }),
    ("core.pmx_data.face", {"PmxFace": "indices"}),
    ("core.pmx_data.material", {
        "PmxMaterial": "name name_english diffuse specular specular_coefficient ambient draw_flag edge_color "
        "edge_size texture_index sphere_texture_index sphere_mode shared_toon_flag toon_texture_index memo face_count",
    }),
    ("core.pmx_data.bone", {
        "PmxBone": "name name_english position parent_bone_index transform_layer bone_flag connect_bone_index "
        "connect_position_offset grant_parent_bone_index grant_rate axis_direction x_axis_direction "
        "z_axis_direction key_value ik_target_bone_index ik_loop_count ik_limit_angle ik_links",
    }),
    ("core.pmx_data.ik_link", {"PmxIKLink": "ik_bone_index angle_limit limit_min limit_max"}),
    ("core.pmx_data.morph", {"PmxMorph": "name name_english panel morph_type offsets"}),
    ("core.pmx_data.display_frame", {"PmxDisplayFrame": "name name_english special_flag elements"}),
    ("core.pmx_data.rigid_body", {
        "PmxRigidBody": "name name_english related_bone_index group collision_mask shape_type size position rotation "
        "mass velocity_attenuation rotation_attenuation elasticity friction physics_mode",
    }),
    ("core.pmx_data.joint", {
        "PmxJoint": "name name_english joint_type rigid_body_a_index rigid_body_b_index position rotation "
        "translation_limit_min translation_limit_max rotation_limit_min rotation_limit_max spring_translation "
        "spring_rotation",
    }),
    ("core.vmd_data", {
        "VmdData": "header bone_frames morph_frames camera_frames light_frames shadow_frames ik_show_hide_frames "
        "source_file",
    }),
    ("core.vmd_data.header", {"VmdHeader": "model_name"}),
    ("core.vmd_data.bone_frame", {"VmdBoneFrame": "bone_name frame_number position rotation interpolation"}),
    ("core.vmd_data.morph_frame", {"VmdMorphFrame": "morph_name frame_number value"}),
    ("core.vmd_data.camera_frame", {
        "VmdCameraFrame": "frame_number distance position rotation interpolation viewing_angle perspective",
    }),
    ("core.vmd_data.light_frame", {"VmdLightFrame": "frame_number color position"}),
    ("core.vmd_data.shadow_frame", {"VmdShadowFrame": "frame_number mode distance"}),
    ("core.vmd_data.ik_show_hide_frame", {"VmdIKShowHideFrame": "frame_number visible ik_states"}),
    ("core.vpd_data", {"VpdData": "header bone_poses"}),
    ("core.vpd_data.header", {"VpdHeader": "signature parent_file bone_count"}),
    ("core.vpd_data.bone_pose", {"BonePose": "bone_index bone_name position quaternion"}),
    ("scene", {
        "SceneModels": "list_model_roots get_selected_model_root get_model_skeleton",
    }),
    ("model_editor", {
        "ModelEditor": "create_model read_spec update_model_info update_material update_bone update_morph "
        "create_material duplicate_material delete_material reindex_materials register_joint unregister_bone "
        "replace_bone capture_rest reindex_bones plan_bone_reset reset_bones create_morph replace_morph_offsets delete_morph reindex_morphs "
        "read_vertex_indices inspect_morph_topology repair_morph_topology read_display_frames replace_display_frames",
    }),
    ("core.model_template", {"list_model_templates": "", "ModelTemplateOption": "template_id label"}),
    ("core.model_spec", {
        "MmdModelSpec": "model materials bones morphs",
        "MmdModelInfo": "name name_english comment comment_english",
        "MmdMaterialSpec": "index name name_english diffuse specular specular_coefficient ambient draw_flags "
        "edge_color edge_size texture_path sphere_texture_path sphere_mode shared_toon toon_texture_index "
        "toon_texture_path memo maya_node",
        "MmdBoneSpec": "index name name_english parent_index transform_layer flags grant_parent_index grant_ratio "
        "grant_local fixed_axis local_axis_x local_axis_z external_parent_key ik_target_index ik_loop_count "
        "ik_limit_radians ik_links pmx_rest_position maya_node",
        "MmdMorphSpec": "index name name_english panel morph_type offsets maya_node",
        "MmdRigidBodySpec": "index name name_english shape shape_size physics_mode related_bone_node pmx_position "
        "pmx_rotation_degrees collision_group collision_mask mass linear_damping angular_damping restitution "
        "friction maya_node",
        "MmdPhysicsJointSpec": "index name name_english joint_type rigid_body_a_node rigid_body_b_node pmx_position "
        "pmx_rotation_degrees translation_limit_min translation_limit_max rotation_limit_min_degrees "
        "rotation_limit_max_degrees spring_translation spring_rotation maya_node",
    }),
    ("core.bone_authoring", {
        "BoneResetPlan": "added_bindings removed_bindings rest_updated_indices blockers warnings is_valid",
    }),
    ("core.morph_topology", {
        "MorphTopologyInspection": "valid repairable diagnostics", "MorphTopologyDiagnostic": "code detail",
    }),
    ("core.name_translation", {
        "translate_names": "", "NameChange": "entry translated_name english_name maya_name",
        "NameEntry": "kind node source_name english_name index",
    }),
    ("core.maya_material_utils", {"repair_texture_paths": "", "TextureRepairResult": "resolved unresolved"}),
    ("core.morph_weights", {"get_morph_weight_plugs": "", "reset_morph_weights": ""}),
    ("core.pose", {
        "copy_pose": "", "paste_pose": "", "reset_pose": "", "mirror_pose": "",
        "PoseTransform": "translation rotation",
    }),
    ("core.leg_ik", {"inspect_leg_ik": "", "set_leg_ik_enabled": ""}),
    ("converters.light_converter", {"find_mmd_light": "", "get_or_create_mmd_light": "", "set_mmd_light_direction": ""}),
    ("converters.vmd_camera_animation", {"find_mmd_camera": "", "find_mmd_camera_target": "",
        "viewing_angle_to_focal_length": "", "get_or_create_mmd_camera": ""}),
    ("core.physics", {
        "read_rigid_bodies": "", "read_physics_joints": "", "update_rigid_body": "", "update_physics_joint": "",
        "create_rigid_body": "", "create_physics_joint": "", "duplicate_rigid_body": "", "duplicate_physics_joint": "",
        "delete_rigid_body": "", "delete_physics_joint": "", "set_physics_enabled": "",
        "is_physics_enabled": "",
    }),
    ("core.mmd_control_rig_motion", {
        "setup_mmd_control_rig": "", "bake_mmd_control_rig": "", "restore_mmd_control_rig": "",
        "restore_and_remove_mmd_control_rig": "",
    }),
    ("core.mmd_control_rig_builder", {
        "inspect_mmd_control_rig": "",
        "MmdControlRigBuildResult": "model_root control_group selection_set controls state owner",
        "read_control_joints": "",
    }),
    ("core.mmd_control_rig_range", {"bake_rig_range": "", "bake_limbs": ""}),
    ("core.mmd_control_rig_arm_ik", {"enable_arm_ik": "", "disable_arm_ik": "", "inspect_arm_ik": ""}),
    ("core.physics_controls", {
        "build_physics_controls": "", "bake_physics_controls": "", "remove_physics_controls": "",
        "inspect_physics_controls": "", "set_group_visibility": "", "rename_group": "",
    }),
    ("core.mmd_time_editor", {
        "is_time_editor_driven": "", "clip_import_blocker": "",
        "import_vmd_clip": "", "convert_scene_animation_to_clip": "",
        "TimeEditorClip": "clip_id name source track target_count",
    }),
    ("humanik.session", {
        "HumanIkSession": "inspect_model inspect_target_ownership setup_and_characterize list_source_candidates set_source set_external_source "
        "create_control_rig start_preview active_preview bake_to_mmd_rig bake_to_control_rig bake_from_control_rig "
        "disconnect_retarget restore_mmd_rig diagnostics",
        "HumanIkBinding": "model_root character profile control_rig_created",
    }),
    ("humanik.preview", {"HumanIkTargetPreview": "source_character target_character active"}),
    ("humanik.bake", {"HumanIkBakeResult": "start_frame end_frame key_count routes max_error warnings"}),
    ("humanik.control_rig", {"HumanIkControlRigBakeResult": "character start_frame end_frame command"}),
]
EXPERIMENTAL = {
    "io.exporter", "core.mmd_control_rig_builder", "core.mmd_control_rig_motion", "core.mmd_control_rig_range",
    "core.mmd_control_rig_arm_ik", "core.physics_controls", "humanik.session", "humanik.preview",
    "humanik.bake", "humanik.control_rig",
}
# Injection points for tests and the UI; scripts never pass these.
HIDDEN = {"self", "cmds_module", "registry_api", "spec", "vmd_data", "use_native_pmx_parse", "require_native_pmx_parse"}
# Shorter package path to import from, where the package re-exports the names.
PACKAGE = {"io.mmd_importer": "io", "io.vpd_importer": "io", "io.exporter": "io"}
PACKAGE.update(
    (module, module.rpartition(".")[0])
    for module, _ in PUBLIC
    if module.startswith(("core.pmx_data.", "core.vmd_data.", "core.vpd_data.", "humanik."))
)
# Sections of the table of contents: {title: public module names, in page order}
GROUPS = {
    "Reading and writing": [
        "io", "validation.export_validator", "validation.report_artifacts",
        "core.mmd_parser", "core.pmx_data", "core.vmd_data", "core.vpd_data",
    ],
    "Model editing": [
        "scene", "model_editor", "core.model_template", "core.model_spec", "core.bone_authoring",
        "core.morph_topology", "core.name_translation", "core.maya_material_utils",
    ],
    "Poses and morphs": ["core.pose", "core.leg_ik", "core.morph_weights"],
    "MMD Control Rig": [
        "core.mmd_control_rig_motion", "core.mmd_control_rig_builder", "core.mmd_control_rig_range",
        "core.mmd_control_rig_arm_ik",
    ],
    "HumanIK": ["humanik"],
    "Physics": ["core.physics", "core.physics_controls"],
    "Time Editor": ["core.mmd_time_editor"],
    "Camera and light": ["converters.vmd_camera_animation", "converters.light_converter"],
}
ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs/api/reference"


def summary(node, where):
    """Return the docstring text, with its sections as lists."""
    doc = ast.get_docstring(node) or ""
    if not doc or not doc.isascii():
        raise ValueError(f"{where}: an English docstring is required")
    lines = [re.split(r"^(?:Args|Returns|Raises|Options|Attributes):$", doc, flags=re.M)[0].strip()]
    for title in ("Args", "Options", "Returns", "Raises"):
        section = re.search(rf"^{title}:\n((?:    .*\n?)+)", doc, flags=re.M)
        if not section:
            continue
        # Bullets instead of a table: long keys push the last columns off phone screens.
        items = [" ".join(item.split()) for item in re.split(r"\n    (?=\S)", section[1])]
        if title == "Returns":
            lines += ["", f"Returns: {' '.join(items)}"]
            continue
        items = [item for item in items if item.split(":")[0] not in {"model_root", *HIDDEN}]
        if items:
            lines += ["", *(["Raises:", ""] if title == "Raises" else [])]
            lines += [re.sub(r"^(\w+)", r"- `\1`", item) for item in items]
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


def import_line(package, names):
    line = f"from mmd_tools.{package} import {', '.join(names)}"
    if len(line) <= 80:
        return line
    return f"from mmd_tools.{package} import (\n    " + ",\n    ".join(names) + ",\n)"


def class_lines(cls, members, where):
    fields = {n.target.id: n for n in cls.body if isinstance(n, ast.AnnAssign)}
    funcs = {n.name: n for n in cls.body if isinstance(n, ast.FunctionDef)}
    constructed = {}
    if "__init__" in funcs:
        constructed = {n.target.attr: n for n in funcs["__init__"].body
                       if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Attribute)}
    missing = [name for name in members if name not in fields and name not in funcs and name not in constructed]
    if missing:
        raise ValueError(f"{where}: {missing} not found")
    attributes = []
    for name in members:
        if name in fields:
            default = fields[name].value
            suffix = f" = {ast.unparse(default)}" if isinstance(default, ast.Constant) else ""
            attributes.append(f"{name}: {ast.unparse(fields[name].annotation)}{suffix}")
        elif name in constructed:
            attributes.append(f"{name}: {ast.unparse(constructed[name].annotation)}")
        elif funcs[name].decorator_list:
            attributes.append(f"{name}: {ast.unparse(funcs[name].returns)}")
    lines = summary(cls, where)
    if attributes:
        lines += code(*attributes)
    for name in members:
        if name in funcs and not funcs[name].decorator_list:
            lines += ["", f"### {name}", *code(signature(funcs[name])), *summary(funcs[name], f"{where}.{name}")]
    return lines


def index_entry(node, link, indent=""):
    """Return a list item with the link and the first sentence of the docstring."""
    text = " ".join(ast.get_docstring(node).split("\n\n")[0].split())
    return f"{indent}- [`{node.name}`]({link}#{node.name.lower()}): {re.match(r'.+?[.](?= |$)|.+', text)[0]}"


def generate(output=OUTPUT):
    """Write one page per public module name in PUBLIC, and an index that links every function."""
    for old in [*output.rglob("*.md"), *output.glob("*/meta.ts")]:
        old.unlink()
    exports = {}
    for module, names in PUBLIC:
        exports.setdefault(PACKAGE.get(module, module), []).extend(names)
    if sorted(exports) != sorted(name for names in GROUPS.values() for name in names):
        raise ValueError("GROUPS must list every public module name once")
    pages = {}
    entries = {}
    experimental = set()
    for module, names in PUBLIC:
        path = f"mmd_tools/{module.replace('.', '/')}"
        path += "/__init__.py" if (ROOT / path).is_dir() else ".py"
        tree = ast.parse((ROOT / path).read_bytes(), filename=path)
        nodes = {n.name: n for n in tree.body if isinstance(n, (ast.ClassDef, ast.FunctionDef))}
        public_name = PACKAGE.get(module, module)
        title = public_name.split(".")[-1]
        link = f"/api/reference/{title}"
        note = ["", "Experimental."] if module in EXPERIMENTAL and public_name not in experimental else []
        if note:
            experimental.add(public_name)
        if public_name not in pages:
            pages[public_name] = ["---", f"title: {title}", "---", *code(import_line(public_name, exports[public_name]))]
            entries[public_name] = ["", f"### [mmd_tools.{public_name}]({link})", *note, ""]
        elif note:
            entries[public_name] += [*note, ""]
        index = entries[public_name]
        lines = pages[public_name]
        lines += note
        for name, members in names.items():
            where = f"{path}: {name}"
            if name not in nodes:
                raise ValueError(f"{where} not found")
            node = nodes[name]
            lines += ["", f"## {name}", ""]
            if isinstance(node, ast.ClassDef):
                lines += class_lines(node, members.split(), where)
            else:
                lines += [*code(signature(node)), *summary(node, where)]
            index.append(index_entry(node, link))
            methods = {n.name: n for n in node.body if isinstance(n, ast.FunctionDef) and not n.decorator_list}
            index += [index_entry(methods[m], link, "  ") for m in members.split() if m in methods]
    index = ["---", "title: Python API reference", "sidebar:", "  label: Overview", "---"]
    files = {}
    for order, (group, names) in enumerate(GROUPS.items(), 1):
        # A folder name in parentheses groups pages in the sidebar without changing their URLs.
        folder = f"({group.lower().replace(' ', '-')})"
        titles = [name.split(".")[-1] for name in names]
        files[f"{folder}/meta.ts"] = [
            f"export default {json.dumps({'title': group, 'order': order, 'collapsed': False, 'pages': titles})};"
        ]
        index += ["", f"## {group}"]
        for name, title in zip(names, titles):
            index += entries[name]
            files[f"{folder}/{title}.md"] = pages[name]
    files["index.md"] = index
    for name, lines in files.items():
        text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)) + "\n"
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    try:
        generate()
    except (ValueError, OSError, SyntaxError) as error:
        sys.exit(str(error))
