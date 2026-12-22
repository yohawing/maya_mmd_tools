"""Native PMX parser JSON-to-PmxData builder contract tests."""

from ctypes import c_float, c_uint32
import io
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mmd_tools.core.native.native_pmx_parser import (
    _build_bones,
    _build_joints,
    _build_materials,
    _build_morphs,
    _build_rigid_bodies,
    _build_vertices,
    _read_material_memos,
    strip_repeated_vertex_faces,
    _load_soft_bodies_from_legacy,
    parse_pmx_morph_names_native,
    parse_pmx_native,
)
from mmd_tools.core.pmx_data import PmxData
from mmd_tools.core.pmx_data.header import PmxEncoding, PmxHeader
from mmd_tools.core.pmx_data.morph import PmxMorphType
from mmd_tools.core.pmx_data.material import PmxMaterial, PmxSphereMode
from mmd_tools.core.pmx_data.soft_body import PmxSoftBody, _UNSUPPORTED_DETAIL_SIZE
from mmd_tools.core.pmx_data.vertex import PmxVertex


def _rounded_uvs(uvs):
    return [tuple(round(component, 6) for component in uv) for uv in uvs]


def _make_minimal_pmx21_data():
    pmx_data = PmxData()
    pmx_data.header.version = 2.1
    pmx_data.header.encoding = PmxEncoding.UTF16LE
    pmx_data.header.vertex_index_size = 1
    pmx_data.header.texture_index_size = 1
    pmx_data.header.material_index_size = 1
    pmx_data.header.bone_index_size = 1
    pmx_data.header.morph_index_size = 1
    pmx_data.header.rigid_body_index_size = 1
    return pmx_data


def _make_test_soft_body():
    soft_body = PmxSoftBody(
        material_index_size=1,
        rigid_body_index_size=1,
        vertex_index_size=1,
        encoding_flag=PmxEncoding.UTF16LE,
    )
    soft_body.name = "布"
    soft_body.name_english = "cloth"
    soft_body.kind = 0
    soft_body.material_index = -1
    soft_body.collision_group = 3
    soft_body.collision_mask = 0x00F0
    soft_body.flags = 0x07
    soft_body.bending_constraints_distance = 4
    soft_body.cluster_count = 2
    soft_body.total_mass = 12.5
    soft_body.collision_margin = 0.25
    soft_body._unsupported_detail = bytes(range(_UNSUPPORTED_DETAIL_SIZE))
    soft_body.anchors = [(0, 5, 1)]
    soft_body.pins = [6, 7]
    return soft_body


class TestNativePmxParserBuilders(unittest.TestCase):
    @patch("mmd_tools.core.native.native_pmx_parser._ensure_signatures")
    @patch("mmd_tools.core.native.mmd_anim_runtime.get_mmd_runtime_library")
    def test_morph_names_preserve_indices_and_release_metadata(self, runtime, _signatures):
        lib = runtime.return_value
        buf = lib.mmd_runtime_parse_pmx_non_geometry_json.return_value
        metadata = {"morphs": [{"name": "blink"}, {}, {"name": "blink", "type": "group"}]}
        with patch("mmd_tools.core.native.native_pmx_parser._read_json", return_value=metadata):
            self.assertEqual(parse_pmx_morph_names_native(__file__), ["blink", "", "blink"])
        lib.mmd_runtime_parse_pmx_positions_buffer.assert_not_called()
        lib.mmd_runtime_byte_buffer_free.assert_called_once_with(buf)
        lib.mmd_runtime_byte_buffer_free.reset_mock()
        with patch("mmd_tools.core.native.native_pmx_parser._read_json", side_effect=ValueError):
            with self.assertRaises(ValueError):
                parse_pmx_morph_names_native(__file__)
        lib.mmd_runtime_byte_buffer_free.assert_called_once_with(buf)

    def test_repeated_indices_are_removed_within_each_material_only(self):
        from mmd_tools.core.pmx_data.face import PmxFace

        for width in (1, 2, 4):
            with self.subTest(width=width), TemporaryDirectory() as directory:
                model = _make_minimal_pmx21_data()
                model.header.version = 2.0
                model.header.vertex_index_size = width
                for _ in range(4):
                    vertex = PmxVertex(1)
                    vertex.bone_indices = [0]
                    model.vertices.append(vertex)
                for indices in [(0, 1, 1), (0, 1, 2), (1, 2, 3), (2, 2, 2), (2, 1, 3)]:
                    face = PmxFace(width)
                    face.indices = indices
                    model.faces.append(face)
                for i, count in enumerate((6, 9)):
                    material = PmxMaterial(1, PmxEncoding.UTF16LE, material_index=i)
                    material.face_count = count
                    material.memo = f"material-{i}"
                    model.materials.append(material)
                original = Path(directory) / "source.pmx"
                model.write_file(str(original))
                before = original.read_bytes()
                clean = Path(directory) / "clean.pmx"
                clean.write_bytes(strip_repeated_vertex_faces(model, original))
                parsed = PmxData().parse_file(str(clean))
                self.assertEqual(original.read_bytes(), before)
                self.assertEqual(len(parsed.vertices), 4)
                self.assertEqual([face.indices for face in parsed.faces],
                                 [(0, 1, 2), (1, 2, 3), (2, 1, 3)])
                for result in (parsed, model):
                    self.assertEqual([m.face_count for m in result.materials], [3, 6])
                    self.assertEqual(result.materials[1].memo, "material-1")
                self.assertIsNone(strip_repeated_vertex_faces(parsed, clean))

    def test_read_material_memos_skips_mixed_geometry_and_rejects_corruption(self):
        """Material memos survive every PMX vertex weight layout and index width."""
        for bone_index_size in (1, 2, 4):
            with self.subTest(bone_index_size=bone_index_size):
                pmx_data = PmxData()
                pmx_data.header.version = 2.1
                pmx_data.header.encoding = PmxEncoding.UTF8
                pmx_data.header.vertex_index_size = 1
                pmx_data.header.texture_index_size = 1
                pmx_data.header.material_index_size = 1
                pmx_data.header.bone_index_size = bone_index_size
                pmx_data.header.morph_index_size = 1
                pmx_data.header.rigid_body_index_size = 1
                pmx_data.header.additional_uv = 4
                for mode in range(5):
                    vertex = PmxVertex(bone_index_size, additional_uv_count=4)
                    vertex.weight_transform_type = mode
                    vertex.additional_uvs = [
                        (float(mode + channel), 0.1, 0.2, 0.3)
                        for channel in range(4)
                    ]
                    vertex.edge_magnification = 1.0
                    if mode == 0:
                        vertex.bone_indices = [0]
                    elif mode in (1, 3):
                        vertex.bone_indices = [0, 1]
                        vertex.bone_weights = [0.25]
                        if mode == 3:
                            vertex.sdef_c = (0.1, 0.2, 0.3)
                            vertex.sdef_r0 = (0.4, 0.5, 0.6)
                            vertex.sdef_r1 = (0.7, 0.8, 0.9)
                    else:
                        vertex.bone_indices = [0, 1, 2, 3]
                        vertex.bone_weights = [0.1, 0.2, 0.3, 0.4]
                    pmx_data.vertices.append(vertex)
                material = PmxMaterial(1, PmxEncoding.UTF8, material_index=0)
                material.memo = "geometry-after-memo"
                pmx_data.materials = [material]

                with TemporaryDirectory() as temp_dir:
                    path = Path(temp_dir) / "mixed_geometry_memos.pmx"
                    pmx_data.write_file(str(path))
                    raw = path.read_bytes()
                    self.assertEqual(_read_material_memos(raw), [material.memo])

                    stream = io.BytesIO(raw)
                    header = PmxHeader()
                    header.parse(stream)
                    vertex_count = struct.unpack("<I", stream.read(4))[0]
                    self.assertEqual(vertex_count, 5)
                    first_weight_offset = stream.tell() + 32 + header.additional_uv * 16

                    with self.assertRaisesRegex(ValueError, "truncated PMX vertex"):
                        _read_material_memos(raw[:first_weight_offset])

                    invalid_weight = bytearray(raw)
                    invalid_weight[first_weight_offset] = 9
                    with self.assertRaisesRegex(ValueError, "unsupported PMX vertex weight type"):
                        _read_material_memos(bytes(invalid_weight))

    def test_read_material_memos_handles_multiple_non_ascii_materials(self):
        pmx_data = PmxData()
        pmx_data.header.version = 2.0
        pmx_data.header.encoding = PmxEncoding.UTF8
        pmx_data.header.vertex_index_size = 1
        pmx_data.header.texture_index_size = 1
        pmx_data.header.material_index_size = 1
        pmx_data.header.bone_index_size = 1
        pmx_data.header.morph_index_size = 1
        pmx_data.header.rigid_body_index_size = 1
        first = PmxMaterial(1, PmxEncoding.UTF8, material_index=0)
        first.name = "材質一"
        first.memo = "コメント一 日本語"
        second = PmxMaterial(1, PmxEncoding.UTF8, material_index=1)
        second.name = "材質二"
        second.memo = "memo-2 / 追加"
        pmx_data.materials = [first, second]

        with TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "material_memos.pmx"
            pmx_data.write_file(str(path))
            self.assertEqual(
                _read_material_memos(path.read_bytes()),
                [first.memo, second.memo],
            )

    def test_build_materials_maps_native_sphere_mode_values_and_fails_closed(self):
        """Native descriptor sphere-mode names preserve PMX semantics."""
        expected_modes = {
            "none": PmxSphereMode.DISABLED,
            "disabled": PmxSphereMode.DISABLED,
            "multiply": PmxSphereMode.MULTIPLY,
            "add": PmxSphereMode.ADDITIVE,
            "subTexture": PmxSphereMode.SUB_TEXTURE,
        }

        materials = _build_materials(
            [
                {
                    "name": mode,
                    "sphereMode": mode,
                    "sphereTexturePath": "sphere.png",
                }
                for mode in (*expected_modes, "unrecognized")
            ],
            None,
            0,
            {},
            [],
        )

        self.assertEqual(
            [material.sphere_mode for material in materials],
            [*expected_modes.values(), PmxSphereMode.DISABLED],
        )

    def test_build_bones_accepts_native_ik_and_append_schema(self):
        """Rust non-geometry JSON fields compile into PMX bone metadata."""
        bones = _build_bones(
            [
                {
                    "name": "ik",
                    "position": [0.0, 0.0, 0.0],
                    "parentIndex": -1,
                    "flags": {
                        "ik": True,
                        "appendRotate": True,
                    },
                    "ik": {
                        "targetIndex": 2,
                        "loopCount": 8,
                        "limitAngle": 0.5,
                        "links": [
                            {
                                "boneIndex": 1,
                                "limits": {
                                    "lower": [-0.1, -0.2, -0.3],
                                    "upper": [0.1, 0.2, 0.3],
                                },
                            }
                        ],
                    },
                    "appendTransform": {
                        "parentIndex": 3,
                        "weight": 0.75,
                    },
                }
            ]
        )

        self.assertEqual(len(bones), 1)
        bone = bones[0]
        self.assertEqual(bone.ik_target_bone_index, 2)
        self.assertEqual(bone.ik_loop_count, 8)
        self.assertAlmostEqual(bone.ik_limit_angle, 0.5)
        self.assertEqual(bone.ik_links[0].angle_limit, 1)
        self.assertEqual(bone.ik_links[0].limit_min, (-0.1, -0.2, -0.3))
        self.assertEqual(bone.ik_links[0].limit_max, (0.1, 0.2, 0.3))
        self.assertEqual(bone.grant_parent_bone_index, 3)
        self.assertAlmostEqual(bone.grant_rate, 0.75)

    def test_parse_pmx_native_defers_pmx21_soft_bodies_from_captured_bytes(self):
        native_pmx = _make_minimal_pmx21_data()
        lib = SimpleNamespace(mmd_runtime_parse_pmx_non_geometry_json=object())

        with patch("mmd_tools.core.native.mmd_anim_runtime.get_mmd_runtime_library", return_value=lib), patch(
            "mmd_tools.core.native.native_pmx_parser.Path.read_bytes", return_value=b"pmx"
        ), patch(
            "mmd_tools.core.native.native_pmx_parser._parse_pmx_bytes", return_value=native_pmx
        ) as parse_bytes, patch(
            "mmd_tools.core.native.native_pmx_parser._load_soft_bodies_from_legacy"
        ) as load_soft_bodies:
            result = parse_pmx_native("cloth.pmx")

        self.assertIs(result, native_pmx)
        parse_bytes.assert_called_once_with(lib, b"pmx")
        load_soft_bodies.assert_not_called()
        self.assertIsNotNone(result.soft_body_loader)

    def test_parse_pmx_native_does_not_set_loader_for_pmx20(self):
        native_pmx = PmxData()
        native_pmx.header.version = 2.0
        lib = SimpleNamespace(mmd_runtime_parse_pmx_non_geometry_json=object())

        with patch("mmd_tools.core.native.mmd_anim_runtime.get_mmd_runtime_library", return_value=lib), patch(
            "mmd_tools.core.native.native_pmx_parser.Path.read_bytes", return_value=b"pmx"
        ), patch(
            "mmd_tools.core.native.native_pmx_parser._parse_pmx_bytes", return_value=native_pmx
        ):
            self.assertIs(parse_pmx_native("cloth.pmx"), native_pmx)

        self.assertIsNone(native_pmx.soft_body_loader)

    def test_parse_pmx_native_failure_returns_none_and_logs_fallback_at_debug(self):
        """Optional native failure detail is DEBUG-only; caller falls back."""
        from mmd_tools.core.native import native_pmx_parser as native_mod

        lib = SimpleNamespace(mmd_runtime_parse_pmx_non_geometry_json=object())

        with patch("mmd_tools.core.native.mmd_anim_runtime.get_mmd_runtime_library", return_value=lib), patch(
            "mmd_tools.core.native.native_pmx_parser.Path.read_bytes", return_value=b"pmx"
        ), patch(
            "mmd_tools.core.native.native_pmx_parser._parse_pmx_bytes",
            side_effect=RuntimeError("native boom"),
        ), patch.object(native_mod, "logger") as mock_logger:
            result = parse_pmx_native("broken.pmx")

        self.assertIsNone(result)
        # call[0] is args tuple (Py3.7-safe; _Call.args is 3.8+)
        debug_messages = [call[0][0] for call in mock_logger.debug.call_args_list if call[0]]
        info_messages = [call[0][0] for call in mock_logger.info.call_args_list if call[0]]
        expected = "Native PMX parse failed, will fallback: %s"
        self.assertIn(expected, debug_messages)
        self.assertNotIn(expected, info_messages)

    def test_parse_pmx_native_soft_body_copy_survives_write_reparse(self):
        native_pmx = _make_minimal_pmx21_data()
        legacy_pmx = _make_minimal_pmx21_data()
        legacy_pmx.soft_bodies = [_make_test_soft_body()]
        lib = SimpleNamespace(mmd_runtime_parse_pmx_non_geometry_json=object())
        observed = {}

        def parse_captured_temp(path):
            observed["path"] = Path(path)
            observed["bytes"] = Path(path).read_bytes()
            return legacy_pmx

        with TemporaryDirectory() as temp_dir:
            out_path = Path(temp_dir) / "roundtrip.pmx"
            with patch(
                "mmd_tools.core.native.mmd_anim_runtime.get_mmd_runtime_library",
                return_value=lib,
            ), patch(
                "mmd_tools.core.native.native_pmx_parser.Path.read_bytes",
                return_value=b"pmx",
            ), patch(
                "mmd_tools.core.native.native_pmx_parser._parse_pmx_bytes",
                return_value=native_pmx,
            ), patch(
                "mmd_tools.core.pmx_data.legacy_parser.parse_pmx_file_legacy",
                side_effect=parse_captured_temp,
            ) as parse_legacy:
                parsed_native = parse_pmx_native("cloth.pmx")
                self.assertIs(parsed_native, native_pmx)
                parse_legacy.assert_not_called()

                parsed_native.write_file(str(out_path))

                parse_legacy.assert_called_once()

            self.assertEqual(observed["bytes"], b"pmx")
            self.assertFalse(observed["path"].exists())
            reparsed = PmxData().parse_file(str(out_path))

        self.assertEqual(len(reparsed.soft_bodies), 1)
        reparsed_soft_body = reparsed.soft_bodies[0]
        self.assertEqual(reparsed_soft_body.name, "布")
        self.assertAlmostEqual(reparsed_soft_body.total_mass, 12.5)
        self.assertAlmostEqual(reparsed_soft_body.collision_margin, 0.25)
        self.assertEqual(reparsed_soft_body._unsupported_detail, bytes(range(_UNSUPPORTED_DETAIL_SIZE)))
        self.assertEqual(reparsed_soft_body.anchors, [(0, 5, 1)])
        self.assertEqual(reparsed_soft_body.pins, [6, 7])
        self.assertIsNone(parsed_native.soft_body_loader)

    def test_lazy_loader_parses_captured_bytes_and_cleans_temporary_file(self):
        legacy_pmx = _make_minimal_pmx21_data()
        soft_body = _make_test_soft_body()
        legacy_pmx.soft_bodies = [soft_body]
        captured_bytes = b"captured immutable pmx bytes"
        observed = {}

        def parse_temp(path):
            observed["path"] = Path(path)
            observed["bytes"] = Path(path).read_bytes()
            return legacy_pmx

        with patch(
            "mmd_tools.core.pmx_data.legacy_parser.parse_pmx_file_legacy",
            side_effect=parse_temp,
        ) as parse_legacy:
            result = _load_soft_bodies_from_legacy(captured_bytes)

        parse_legacy.assert_called_once()
        self.assertEqual(result, [soft_body])
        self.assertEqual(observed["bytes"], captured_bytes)
        self.assertFalse(observed["path"].exists())

    def test_lazy_loader_cleans_temporary_file_when_legacy_parse_fails(self):
        observed = {}

        def fail_parse(path):
            observed["path"] = Path(path)
            raise RuntimeError("legacy parse failed")

        with patch(
            "mmd_tools.core.pmx_data.legacy_parser.parse_pmx_file_legacy",
            side_effect=fail_parse,
        ):
            with self.assertRaisesRegex(RuntimeError, "legacy parse failed"):
                _load_soft_bodies_from_legacy(b"captured bytes")

        self.assertFalse(observed["path"].exists())

    def test_writer_caches_empty_lazy_result_across_saves(self):
        pmx = _make_minimal_pmx21_data()
        calls = []
        pmx.soft_body_loader = lambda: calls.append("load") or []

        with TemporaryDirectory() as temp_dir:
            pmx.write_file(str(Path(temp_dir) / "first.pmx"))
            pmx.write_file(str(Path(temp_dir) / "second.pmx"))

        self.assertEqual(calls, ["load"])
        self.assertEqual(pmx.soft_bodies, [])
        self.assertIsNone(pmx.soft_body_loader)

    def test_soft_bodies_read_resolves_loader_once(self):
        pmx = _make_minimal_pmx21_data()
        original = _make_test_soft_body()
        calls = []
        pmx.soft_body_loader = lambda: calls.append("load") or [original]

        self.assertEqual(pmx.soft_bodies, [original])
        self.assertEqual(pmx.soft_bodies, [original])
        self.assertEqual(calls, ["load"])

    def test_soft_bodies_append_preserves_lazy_originals(self):
        pmx = _make_minimal_pmx21_data()
        original = _make_test_soft_body()
        appended = object()
        pmx.soft_body_loader = lambda: [original]

        pmx.soft_bodies.append(appended)

        self.assertEqual(pmx.soft_bodies, [original, appended])
        self.assertIsNone(pmx.soft_body_loader)

    def test_soft_bodies_explicit_replacement_discards_lazy_source(self):
        pmx = _make_minimal_pmx21_data()
        calls = []
        pmx.soft_body_loader = lambda: calls.append("load") or [_make_test_soft_body()]

        pmx.soft_bodies = []

        self.assertEqual(pmx.soft_bodies, [])
        self.assertEqual(calls, [])
        self.assertIsNone(pmx.soft_body_loader)

    def test_soft_bodies_failed_read_keeps_loader_retryable(self):
        pmx = _make_minimal_pmx21_data()
        original = _make_test_soft_body()
        attempts = []

        def retry_loader():
            attempts.append("load")
            if len(attempts) == 1:
                raise RuntimeError("temporary failure")
            return [original]

        pmx.soft_body_loader = retry_loader
        with self.assertRaisesRegex(RuntimeError, "temporary failure"):
            _ = pmx.soft_bodies

        self.assertIs(pmx.soft_body_loader, retry_loader)
        self.assertEqual(pmx.soft_bodies, [original])
        self.assertEqual(attempts, ["load", "load"])

    def test_writer_propagates_lazy_loader_failure_and_keeps_it_retryable(self):
        pmx = _make_minimal_pmx21_data()

        def fail_loader():
            raise RuntimeError("legacy parse failed")

        pmx.soft_body_loader = fail_loader
        with TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "failed.pmx"
            destination.write_bytes(b"existing destination")
            with self.assertRaises(IOError) as raised:
                pmx.write_file(str(destination))
            self.assertEqual(destination.read_bytes(), b"existing destination")

        self.assertIsInstance(raised.exception.__cause__, RuntimeError)
        self.assertIs(pmx.soft_body_loader, fail_loader)

    def test_build_vertices_preserves_additional_uv_channels(self):
        positions = (c_float * 6)(0.0, 1.0, 2.0, 3.0, 4.0, 5.0)
        normals = (c_float * 6)(0.0, 0.0, 1.0, 0.0, 1.0, 0.0)
        uvs = (c_float * 4)(0.1, 0.2, 0.3, 0.4)
        edges = (c_float * 2)(1.0, 2.0)
        skin_indices = (c_uint32 * 8)(0, 1, 2, 3, 4, 5, 6, 7)
        skin_weights = (c_float * 8)(1.0, 0.0, 0.0, 0.0, 0.25, 0.25, 0.25, 0.25)
        additional_uv0 = (c_float * 8)(1.0, 1.1, 1.2, 1.3, 2.0, 2.1, 2.2, 2.3)
        additional_uv1 = (c_float * 8)(3.0, 3.1, 3.2, 3.3, 4.0, 4.1, 4.2, 4.3)

        vertices = _build_vertices(
            2,
            positions,
            normals,
            uvs,
            edges,
            skin_indices,
            skin_weights,
            ["bdef1", "bdef4"],
            None,
            None,
            None,
            [additional_uv0, additional_uv1],
        )

        self.assertEqual(vertices[0].additional_uv_count, 2)
        self.assertEqual(_rounded_uvs(vertices[0].additional_uvs), [(1.0, 1.1, 1.2, 1.3), (3.0, 3.1, 3.2, 3.3)])
        self.assertEqual(vertices[1].additional_uv_count, 2)
        self.assertEqual(_rounded_uvs(vertices[1].additional_uvs), [(2.0, 2.1, 2.2, 2.3), (4.0, 4.1, 4.2, 4.3)])

    def test_build_rigid_body_accepts_mmd_anim_json_names(self):
        bodies = _build_rigid_bodies(
            [
                {
                    "name": "rb",
                    "englishName": "rb-en",
                    "boneIndex": 3,
                    "group": 2,
                    "mask": 0xFFFE,
                    "shape": "capsule",
                    "size": [1.0, 2.0, 3.0],
                    "position": [4.0, 5.0, 6.0],
                    "rotation": [0.1, 0.2, 0.3],
                    "mass": 7.0,
                    "linearDamping": 0.4,
                    "angularDamping": 0.5,
                    "restitution": 0.6,
                    "friction": 0.7,
                    "mode": "dynamicBone",
                }
            ]
        )

        body = bodies[0]
        self.assertEqual(body.related_bone_index, 3)
        self.assertEqual(body.collision_mask, 0xFFFE)
        self.assertEqual(body.shape_type, 2)
        self.assertEqual(body.physics_mode, 2)
        self.assertEqual(body.velocity_attenuation, 0.4)
        self.assertEqual(body.rotation_attenuation, 0.5)

    def test_build_joint_accepts_mmd_anim_json_names(self):
        joints = _build_joints(
            [
                {
                    "name": "joint",
                    "englishName": "joint-en",
                    "type": "point2point",
                    "rigidBodyIndexA": 4,
                    "rigidBodyIndexB": 5,
                    "position": [1.0, 2.0, 3.0],
                    "rotation": [0.1, 0.2, 0.3],
                    "translationLowerLimit": [-1.0, -2.0, -3.0],
                    "translationUpperLimit": [1.0, 2.0, 3.0],
                    "rotationLowerLimit": [-0.1, -0.2, -0.3],
                    "rotationUpperLimit": [0.1, 0.2, 0.3],
                    "springTranslationFactor": [0.4, 0.5, 0.6],
                    "springRotationFactor": [0.7, 0.8, 0.9],
                }
            ]
        )

        joint = joints[0]
        self.assertEqual(joint.joint_type, 2)
        self.assertEqual(joint.rigid_body_a_index, 4)
        self.assertEqual(joint.rigid_body_b_index, 5)
        self.assertEqual(joint.translation_limit_min, (-1.0, -2.0, -3.0))
        self.assertEqual(joint.translation_limit_max, (1.0, 2.0, 3.0))
        self.assertEqual(joint.rotation_limit_min, (-0.1, -0.2, -0.3))
        self.assertEqual(joint.rotation_limit_max, (0.1, 0.2, 0.3))
        self.assertEqual(joint.spring_translation, (0.4, 0.5, 0.6))
        self.assertEqual(joint.spring_rotation, (0.7, 0.8, 0.9))

    def test_build_morphs_accepts_mmd_anim_json_names(self):
        morphs = _build_morphs(
            [
                {
                    "name": "group",
                    "englishName": "group-en",
                    "type": "group",
                    "groupOffsets": [{"morphIndex": 1, "weight": 0.25}],
                },
                {
                    "name": "addUv",
                    "englishName": "addUv-en",
                    "type": "additionalUv",
                    "additionalUvOffsets": [{"vertexIndex": 2, "uvIndex": 2, "uv": [0.1, 0.2, 0.3, 0.4]}],
                },
                {
                    "name": "material",
                    "englishName": "material-en",
                    "type": "material",
                    "materialOffsets": [
                        {
                            "materialIndex": 3,
                            "operation": "add",
                            "diffuse": [0.1, 0.2, 0.3, 0.4],
                            "specular": [0.5, 0.6, 0.7],
                            "specularPower": 0.8,
                            "ambient": [0.9, 1.0, 1.1],
                            "edgeColor": [1.2, 1.3, 1.4, 1.5],
                            "edgeSize": 1.6,
                            "textureFactor": [1.7, 1.8, 1.9, 2.0],
                            "sphereTextureFactor": [2.1, 2.2, 2.3, 2.4],
                            "toonTextureFactor": [2.5, 2.6, 2.7, 2.8],
                        }
                    ],
                },
                {
                    "name": "flip",
                    "englishName": "flip-en",
                    "type": "flip",
                    "flipOffsets": [{"morphIndex": 4, "weight": 0.5}],
                },
                {
                    "name": "impulse",
                    "englishName": "impulse-en",
                    "type": "impulse",
                    "impulseOffsets": [
                        {
                            "rigidBodyIndex": 5,
                            "local": True,
                            "velocity": [0.1, 0.2, 0.3],
                            "torque": [0.4, 0.5, 0.6],
                        }
                    ],
                },
            ]
        )

        self.assertEqual(morphs[0].offsets[0]["morph_rate"], 0.25)
        self.assertEqual(morphs[1].morph_type, PmxMorphType.AdditionalUVMorph3)
        self.assertEqual(morphs[1].offsets[0]["uv_offset"], (0.1, 0.2, 0.3, 0.4))
        self.assertEqual(morphs[2].offsets[0]["operation_type"], 1)
        self.assertEqual(morphs[2].offsets[0]["texture_factor"], (1.7, 1.8, 1.9, 2.0))
        self.assertEqual(morphs[2].offsets[0]["sphere_texture_factor"], (2.1, 2.2, 2.3, 2.4))
        self.assertEqual(morphs[2].offsets[0]["toon_texture_factor"], (2.5, 2.6, 2.7, 2.8))
        self.assertEqual(morphs[3].offsets[0]["flip_rate"], 0.5)
        self.assertEqual(morphs[4].offsets[0]["is_local"], 1)
        self.assertEqual(morphs[4].offsets[0]["impulse"], (0.1, 0.2, 0.3))
        self.assertEqual(morphs[4].offsets[0]["torque"], (0.4, 0.5, 0.6))

    def test_build_morphs_maps_abi3_panel_labels_and_preserves_numeric_values(self):
        morphs = _build_morphs(
            [
                {"name": "system", "panel": "system"},
                {"name": "brow", "panel": "brow"},
                {"name": "eye", "panel": "eye"},
                {"name": "mouth", "panel": "mouth"},
                {"name": "other", "panel": "other"},
                {"name": "numeric", "panel": 2},
                {"name": "missing"},
                {"name": "unknown", "panel": "not-a-panel"},
                {"name": "out-of-range", "panel": 99},
            ]
        )

        self.assertEqual([morph.panel for morph in morphs], [0, 1, 2, 3, 4, 2, 4, 4, 4])


if __name__ == "__main__":
    unittest.main()
