"""Focused tests for the read-only Maya Morph metadata repository."""

from __future__ import annotations

from unittest.mock import Mock

from mmd_tools.adapters.maya_metadata_read_support import MayaMetadataReadSupport
from mmd_tools.adapters.maya_morph_metadata_repository import (
    MayaMorphMetadataRepository,
)
from tests.unit.test_maya_scene_metadata_backend import (
    FakeCmds,
    _backend,
    _morph,
    _registry,
    _snapshot_vertex_scene,
)


class _RepositoryError(ValueError):
    pass


def _repository(cmds: FakeCmds) -> MayaMorphMetadataRepository:
    support = MayaMetadataReadSupport(cmds, error_factory=_RepositoryError)
    return MayaMorphMetadataRepository(
        support,
        cmds_adapter=cmds,
        error_factory=_RepositoryError,
    )


def test_reads_selected_registry_owned_morph_without_collection_scan() -> None:
    cmds, _backend_facade = _backend()
    _morph(cmds, "morph", "group", [{"morph_index": 0, "morph_rate": 0.5}])
    _registry(cmds, morph_members=["morph"])

    morph = _repository(cmds).read_morph_value("|root", "morph", 0)

    assert morph.index == 0
    assert morph.binding_identity == "morph"
    assert morph.offsets == ({"morph_index": 0, "morph_rate": 0.5},)


def test_iterates_legacy_morphs_only_with_explicit_root_ownership() -> None:
    cmds, _backend_facade = _backend()
    _morph(cmds, "owned", "group", [], legacy_root=True)
    _morph(cmds, "other", "group", [], index=1, legacy_root=True)
    cmds.nodes.add("|otherRoot")
    cmds.connections[("other.mmd_model_root", None)] = ["|otherRoot"]

    morphs = list(_repository(cmds).iter_morph_metadata("|root"))

    assert [morph["binding_identity"] for morph in morphs] == ["owned"]


def test_snapshot_reads_only_model_header_and_morph_repository() -> None:
    cmds, backend = _snapshot_vertex_scene()
    repository = _repository(cmds)
    backend._morph_repository = repository
    model_reader = Mock(wraps=backend.read_model_metadata)
    morph_reader = Mock(wraps=lambda root: tuple(repository.iter_morph_metadata(root)))

    snapshot = repository.read_morph_authoring_snapshot(
        "|root",
        model_reader=model_reader,
        morph_reader=morph_reader,
    )

    assert model_reader.call_count == 1
    assert morph_reader.call_count == 1
    assert snapshot.spec.bones == ()
    assert snapshot.spec.materials == ()
    assert snapshot.spec.morphs[0].binding_identity == "morph"
    assert snapshot.projection.binding_for_index(0).bindings[0].blend_shape_identity == "bs"
    assert snapshot.topology_inspection.valid is True


def test_vertex_source_indices_are_shared_only_within_one_iteration() -> None:
    cmds, _ = _snapshot_vertex_scene()
    _morph(cmds, "second", "vertex", [], index=1)
    _registry(cmds, morph_members=["morph", "second"])
    cmds.connections[("controller.outputWeight[1]", None)] = ["bs.weight[4]"]
    cmds.aliases["bs"].extend(["モーフ1", "weight[4]"])
    cmds.attrs[("bs", "mmd_blendshape_morph_names_json")] = (
        '{"3":{"name":"モーフ0","index":0},"4":{"name":"モーフ1","index":1}}'
    )
    for (node, attr), value in list(cmds.attrs.items()):
        if "inputTargetGroup[3]" in node:
            cmds.attrs[(node.replace("Group[3]", "Group[4]"), attr)] = value
    repository = _repository(cmds)
    reader = Mock(wraps=repository._read_vertex_source_indices)
    repository._read_vertex_source_indices = reader
    for count in (1, 2):
        assert len(list(repository.iter_morph_metadata("|root"))) == 2
        assert reader.call_count == count
    repository.read_morph_value("|root", "morph", 0)
    assert reader.call_count == 3
