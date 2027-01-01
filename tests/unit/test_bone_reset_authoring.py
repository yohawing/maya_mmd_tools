"""Focused contracts for the atomic Bone Tab reset/reconcile path."""

from dataclasses import replace

import pytest

from mmd_tools.model_editor import (
    ModelEditor,
    ModelEditorError,
)
from mmd_tools.core.bone_authoring import BoneResetPlan, make_bone_reset_plan
from mmd_tools.core.model_spec import (
    MmdBoneSpec,
    MmdMaterialSpec,
    MmdModelSpec,
    MmdModelInfo,
    MmdMorphSpec,
)
from mmd_tools.adapters.maya_bone_authoring import plan_bone_reset
from mmd_tools.core.pmx_data.bone import PmxBoneFlag


def _spec() -> MmdModelSpec:
    return MmdModelSpec(
        model=MmdModelInfo("Model"),
        bones=(MmdBoneSpec("root", index=0, maya_node="|root|joint"),),
        materials=(MmdMaterialSpec("Material", index=0, maya_node="mat"),),
    )


class _Backend:
    def __init__(self, scene):
        self.scene = scene
        self.events = []
        self.snapshot = scene
        self.fail_bones = False

    def begin_write(self, _root, bones_only=False):
        self.events.append("begin:bones" if bones_only else "begin")
        self.snapshot = self.scene

    def rebase_write_bindings(self, _root, target):
        self.events.append("rebase")
        assert {b.maya_node for b in self.scene.bones} == {b.maya_node for b in target.bones}

    def apply_model_metadata(self, *_args):
        self.events.append("model")

    def apply_bone_metadata(self, *_args):
        self.events.append("bones")
        if self.fail_bones:
            raise RuntimeError("injected metadata failure")

    def apply_material_metadata(self, *_args):
        self.events.append("materials")

    def apply_morph_metadata(self, *_args):
        self.events.append("morphs")

    def commit_write(self, _root):
        self.events.append("commit")

    def rollback_write(self, _root):
        self.events.append("rollback")
        self.scene = self.snapshot


class _Metadata:
    def __init__(self, backend):
        self.backend = backend

    def read_spec(self, _root, bones_only=False):
        scene = self.backend.scene
        return replace(scene, materials=(), morphs=()) if bones_only else scene


class _Materials:
    def create_material(self, *_args):
        raise AssertionError

    def resolve_material(self, *_args):
        return None

    def assign_material(self, *_args):
        raise AssertionError

    def delete_material(self, *_args):
        raise AssertionError


class _Cmds:
    def object_exists(self, _node):
        return True

    def ls(self, node, **_kwargs):
        return [node]

    def list_relatives(self, _node, **_kwargs):
        return []

    def xform(self, *_args, **_kwargs):
        return [0.0] * 16


class _SceneAdapter:
    def __init__(self, *, animated=False, read_only=False, referenced=False, ordinary_connection=False, control_rig=False):
        self.animated = animated
        self.read_only = read_only
        self.referenced = referenced
        self.ordinary_connection = ordinary_connection
        self.attrs = {
            ("|root|joint", "mmd_bone_index"): 0,
            ("|root|joint", "mmd_bone_parent_index"): -1,
        }
        if control_rig:
            self.attrs[("|root", "mmd_control_rig_json")] = '{"schema":"mmd_tools.mmd_control_rig","state":"EDIT"}'

    def object_exists(self, _node):
        return True

    def ls(self, *nodes, **kwargs):
        if kwargs.get("type") in ("network", "animCurve"):
            return ["curve"] if kwargs.get("type") == "animCurve" and self.animated else []
        return list(nodes)

    def list_relatives(self, node, **kwargs):
        if node == "|root" and kwargs.get("type") == "joint":
            return ["|root|joint"]
        return []

    def attribute_exists(self, attr, node):
        return (node, attr) in self.attrs

    def get_attr(self, path):
        node, attr = path.rsplit(".", 1)
        return self.attrs[(node, attr)]

    def xform(self, *_args, **_kwargs):
        return [*[0.0] * 12, 1.0, 2.0, 3.0, 1.0]

    def current_time(self):
        return 24

    def list_connections(self, *_args, **_kwargs):
        if self.ordinary_connection:
            return ["ikHandle"]
        return ["curve"] if self.animated else []

    def node_type(self, node):
        return "animCurve" if node == "curve" else "ikHandle"

    def is_read_only(self, _node):
        return self.read_only

    def reference_query(self, _node, **_kwargs):
        return self.referenced


class _Bones:
    def __init__(self, backend):
        self.backend = backend
        self.events = []

    def plan_bone_reset(self, _root, current, _cmds, **_kwargs):
        target = replace(
            current,
            bones=(replace(current.bones[0], pmx_rest_position=(1.0, 2.0, -3.0)),),
        )
        return BoneResetPlan(
            current_spec=current,
            target_spec=target,
            expected_fingerprint=current.fingerprint(),
            rest_updated_indices=(0,),
        )

    def apply_bone_reset_structure(self, _root, plan, _cmds):
        self.events.append("reset")
        return plan.target_spec

    capture_rest_position = staticmethod(lambda *_args, **_kwargs: (0.0, 0.0, 0.0))
    register_existing_joint = staticmethod(lambda *_args, **_kwargs: None)
    apply_bone_reindex = staticmethod(lambda *_args, **_kwargs: None)
    unregister_existing_joint = staticmethod(lambda *_args, **_kwargs: None)


class _DerivedSceneAdapter(_SceneAdapter):
    """Small hierarchy adapter for new-bone tail derivation contracts."""

    def __init__(self, hierarchy):
        super().__init__()
        self.hierarchy = hierarchy
        self.parents = {
            child: parent
            for parent, children in hierarchy.items()
            for child in children
        }
        self.descendants = ["|root|joint", *[child for children in hierarchy.values() for child in children]]

    def ls(self, *nodes, **kwargs):
        return list(nodes)

    def list_relatives(self, node, **kwargs):
        if kwargs.get("allDescendents"):
            return list(self.descendants)
        if kwargs.get("children"):
            return list(self.hierarchy.get(node, ()))
        if kwargs.get("parent"):
            parent = self.parents.get(node)
            return [parent] if parent else []
        return []

    def xform(self, *_args, **_kwargs):
        return [0.0] * 16


class _BrokenHierarchyAdapter(_DerivedSceneAdapter):
    def list_relatives(self, node, **kwargs):
        if kwargs.get("children"):
            raise RuntimeError("hierarchy query unavailable")
        return super().list_relatives(node, **kwargs)


class _BrokenIdentityAdapter(_DerivedSceneAdapter):
    def ls(self, *nodes, **kwargs):
        if nodes and str(nodes[0]).endswith("new_child"):
            return []
        return super().ls(*nodes, **kwargs)


def _coordinator(backend, bones):
    return ModelEditor(
        _Metadata(backend), backend, _Materials(), _Cmds(),
        bone_api=bones,
    )


def test_reset_uses_one_structural_transaction_and_one_rebase():
    backend = _Backend(_spec())
    bones = _Bones(backend)
    result = _coordinator(backend, bones).reset_bones("|root", bones.plan_bone_reset("|root", backend.scene, _Cmds()))
    assert result.bones[0].pmx_rest_position == (1.0, 2.0, -3.0)
    assert bones.events == ["reset"]
    assert result.materials == backend.scene.materials
    assert backend.events == ["begin:bones", "rebase", "model", "bones", "commit"]


@pytest.mark.parametrize("references_bone", [True, False])
def test_renumbering_writes_the_whole_model_only_when_a_morph_changes(references_bone):
    bones = tuple(MmdBoneSpec(name, index=index, maya_node=name) for index, name in enumerate(("a", "b", "c")))
    offsets = ({"bone_index": 0 if references_bone else 2, "translation": [0.0] * 3, "rotation": [0.0, 0.0, 0.0, 1.0]},)
    spec = replace(
        _spec(),
        bones=bones,
        morphs=(MmdMorphSpec("Morph", index=0, morph_type="bone", maya_node="morph", offsets=offsets),),
    )
    backend = _Backend(spec)
    plan = make_bone_reset_plan(spec, bones, requested_order=("b", "a", "c"))
    assert [bone.maya_node for bone in plan.target_spec.bones] == ["b", "a", "c"]
    assert plan.target_spec.morphs[0].offsets[0]["bone_index"] == (1 if references_bone else 2)

    _coordinator(backend, _Bones(backend)).reset_bones("|root", plan)

    assert ("morphs" in backend.events) is references_bone
    assert ("materials" in backend.events) is references_bone
    assert backend.events[0] == ("begin" if references_bone else "begin:bones")


def test_reset_rejects_stale_plan_without_opening_transaction():
    backend = _Backend(_spec())
    bones = _Bones(backend)
    coordinator = _coordinator(backend, bones)
    plan = coordinator.plan_bone_reset("|root")
    backend.scene = replace(backend.scene, model=MmdModelInfo("Changed"))
    with pytest.raises(ModelEditorError, match="stale"):
        coordinator.reset_bones("|root", plan)
    assert backend.events == []


def test_core_plan_blocks_referenced_removal_before_target():
    spec = MmdModelSpec(
        model=MmdModelInfo("Model"),
        bones=(
            MmdBoneSpec("a", index=0, connect_bone_index=1, flags=8, maya_node="a"),
            MmdBoneSpec("b", index=1, maya_node="b"),
        ),
    )
    plan = make_bone_reset_plan(spec, (replace(spec.bones[0], pmx_rest_position=(1.0, 0.0, 0.0)),))
    assert not plan.is_valid
    assert plan.target_spec is None


def test_structural_failure_rolls_back_and_preserves_original_fingerprint():
    backend = _Backend(_spec())
    backend.fail_bones = True
    bones = _Bones(backend)
    coordinator = _coordinator(backend, bones)
    original = backend.scene.fingerprint()
    with pytest.raises(ModelEditorError):
        coordinator.reset_bones("|root", coordinator.plan_bone_reset("|root"))
    assert backend.events.count("rollback") == 1
    assert backend.scene.fingerprint() == original


def test_plan_adds_descendant_updates_rest_and_compacts_indices():
    current = MmdModelSpec(
        model=MmdModelInfo("Model"),
        bones=(MmdBoneSpec("existing", index=2, maya_node="existing"),),
    )
    plan = make_bone_reset_plan(
        current,
        (
            MmdBoneSpec("new", pmx_rest_position=(3.0, 4.0, 5.0), maya_node="new"),
            replace(current.bones[0], pmx_rest_position=(1.0, 2.0, 3.0)),
        ),
        requested_order=("existing",),
    )
    assert plan.is_valid
    assert plan.added_bindings == ("new",)
    assert [bone.index for bone in plan.target_spec.bones] == [0, 1]
    assert plan.target_spec.bones[0].pmx_rest_position == (1.0, 2.0, 3.0)


@pytest.mark.parametrize("marked", [True, False])
def test_sync_excludes_only_marked_secondary_controller_joints(marked):
    control = "|root|joint|secondary_CTRL"
    adapter = _DerivedSceneAdapter({"|root|joint": [control]})
    adapter.attrs[(control, "mmdSecondaryControl")] = marked
    plan = plan_bone_reset("|root", _spec(), adapter)
    assert plan.is_valid, plan.blockers
    assert (control in plan.added_bindings) is not marked
    assert len(plan.target_spec.bones) == (1 if marked else 2)


def test_animation_warning_is_non_blocking_and_read_only_is_blocking():
    current = _spec()
    animated = plan_bone_reset("|root", current, _SceneAdapter(animated=True))
    assert animated.is_valid
    assert animated.warnings and "current frame 24" in animated.warnings[0]
    ordinary = plan_bone_reset("|root", current, _SceneAdapter(ordinary_connection=True))
    assert ordinary.is_valid and not ordinary.warnings
    blocked = plan_bone_reset("|root", current, _SceneAdapter(referenced=True))
    assert not blocked.is_valid
    assert any("read-only" in item for item in blocked.blockers)


def test_owned_control_rig_metadata_is_a_non_blocking_animation_warning():
    plan = plan_bone_reset("|root", _spec(), _SceneAdapter(control_rig=True))
    assert plan.is_valid
    assert any("Control Rig" in warning and "current frame 24" in warning for warning in plan.warnings)


def test_reset_derives_connect_to_the_unique_direct_child_for_new_bones():
    hierarchy = {
        "|root|joint": ["|root|joint|new_parent"],
        "|root|joint|new_parent": ["|root|joint|new_parent|new_child"],
    }
    current = _spec()
    plan = plan_bone_reset("|root", current, _DerivedSceneAdapter(hierarchy))

    assert plan.is_valid
    parent = next(item for item in plan.target_spec.bones if item.name == "new_parent")
    child = next(item for item in plan.target_spec.bones if item.name == "new_child")
    assert parent.flags & PmxBoneFlag.CONNECT_BONE
    assert parent.connect_bone_index == child.index
    assert parent.tail_offset is None


def test_reset_uses_deterministic_offset_and_warning_for_ambiguous_or_leaf_new_bones():
    hierarchy = {
        "|root|joint": ["|root|joint|new_parent"],
        "|root|joint|new_parent": [
            "|root|joint|new_parent|child_a",
            "|root|joint|new_parent|child_b",
        ],
    }
    current = _spec()
    plan = plan_bone_reset("|root", current, _DerivedSceneAdapter(hierarchy))

    assert plan.is_valid
    parent = next(item for item in plan.target_spec.bones if item.name == "new_parent")
    assert not parent.flags & PmxBoneFlag.CONNECT_BONE
    assert parent.connect_bone_index is None
    assert parent.tail_offset == (0.0, -1.0, 0.0)
    assert any("multiple direct children" in warning for warning in plan.warnings)
    assert sum("zero direct children" in warning for warning in plan.warnings) == 2


def test_reset_blocks_when_hierarchy_query_fails_instead_of_deriving_zero_children():
    hierarchy = {"|root|joint": ["|root|joint|new_child"]}
    plan = plan_bone_reset("|root", _spec(), _BrokenHierarchyAdapter(hierarchy))

    assert not plan.is_valid
    assert plan.target_spec is None
    assert any("list_relatives" in blocker for blocker in plan.blockers)


def test_reset_blocks_when_joint_identity_cannot_be_canonicalized():
    hierarchy = {"|root|joint": ["|root|joint|new_child"]}
    plan = plan_bone_reset("|root", _spec(), _BrokenIdentityAdapter(hierarchy))

    assert not plan.is_valid
    assert plan.target_spec is None
    assert any("not uniquely resolvable" in blocker for blocker in plan.blockers)
