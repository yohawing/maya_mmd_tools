"""Direct lifecycle tests for the full metadata transaction authority."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest

from mmd_tools.adapters.maya_full_metadata_transaction import (
    MayaFullMetadataTransaction,
    MayaFullMetadataTransactionContext,
)
from mmd_tools.core.model_spec import (
    MmdBoneSpec,
    MmdMaterialSpec,
    MmdModelSpec,
    MmdModelInfo,
    MmdMorphSpec,
)


def _spec(*, suffix: str = "") -> MmdModelSpec:
    return MmdModelSpec(
        model=MmdModelInfo(name=f"model{suffix}"),
        bones=(
            MmdBoneSpec(
                name=f"bone{suffix}",
                index=0,
                maya_node=f"|root|bone{suffix}",
            ),
        ),
        materials=(
            MmdMaterialSpec(
                name=f"material{suffix}",
                index=0,
                maya_node=f"|root|material{suffix}",
            ),
        ),
        morphs=(
            MmdMorphSpec(
                name=f"morph{suffix}",
                index=0,
                maya_node=f"|root|morph{suffix}",
            ),
        ),
    )


class _FakeContext:
    def __init__(self) -> None:
        self.scene = _spec()
        self.active: dict[str, Any] | None = None
        self.undo_enabled = True
        self.chunk_open = False
        self.snapshot: MmdModelSpec | None = None
        self.external_state = "original"
        self.external_snapshot: str | None = None
        self.undo_count = 0
        self.calls: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
        self.read_spec_error: Exception | None = None

    def require_root(self, root: Any) -> None:
        if root != "|root":
            raise ValueError("root must be |root")

    def canonical_identity(self, root: str) -> str:
        return root

    def read_spec(self, _root: str, bones_only: bool = False) -> MmdModelSpec:
        if self.read_spec_error is not None:
            error = self.read_spec_error
            self.read_spec_error = None
            raise error
        return replace(self.scene, materials=(), morphs=()) if bones_only else self.scene

    def call_adapter(self, method: str, *args: Any, **kwargs: Any) -> Any:
        self.calls.append((method, args, kwargs))
        if method == "undo_info" and kwargs.get("query") and kwargs.get("state"):
            return self.undo_enabled
        if method == "undo_info" and kwargs.get("openChunk"):
            assert not self.chunk_open
            self.snapshot = self.scene
            self.external_snapshot = self.external_state
            self.chunk_open = True
            return None
        if method == "undo_info" and kwargs.get("closeChunk"):
            assert self.chunk_open
            self.chunk_open = False
            return None
        if method == "undo":
            assert not self.chunk_open
            assert self.snapshot is not None
            self.scene = self.snapshot
            assert self.external_snapshot is not None
            self.external_state = self.external_snapshot
            self.snapshot = None
            self.external_snapshot = None
            self.undo_count += 1
            return None
        raise AssertionError(f"unexpected adapter call: {method!r}, {kwargs!r}")

    def active_transaction(self, root: str) -> dict[str, Any]:
        if self.active is None:
            raise ValueError("no metadata write transaction is active")
        if root != self.active["root"]:
            raise ValueError("metadata write transaction belongs to another model root")
        return self.active

    def authority(self) -> MayaFullMetadataTransaction:
        context = MayaFullMetadataTransactionContext(
            error_factory=ValueError,
            require_root=self.require_root,
            canonical_identity=self.canonical_identity,
            read_spec=self.read_spec,
            call_adapter=self.call_adapter,
            get_active_transaction=lambda: self.active,
            set_active_transaction=self._set_active,
            active_transaction=self.active_transaction,
        )
        return MayaFullMetadataTransaction(context)

    def _set_active(self, transaction: dict[str, Any] | None) -> None:
        self.active = transaction


def test_begin_captures_preimage_bindings_and_opens_one_chunk() -> None:
    context = _FakeContext()
    context.authority().begin_write("|root")

    assert context.active is not None
    assert context.active["kind"] == "full_metadata"
    assert context.active["original_fingerprint"] == _spec().fingerprint()
    assert context.active["bone_bindings"] == {0: "|root|bone"}
    assert context.active["material_bindings"] == {0: "|root|material"}
    assert context.active["morph_bindings"] == {0: "|root|morph"}
    assert context.chunk_open is True
    assert [call[0] for call in context.calls] == ["undo_info", "undo_info"]
    assert context.calls[1][2] == {
        "openChunk": True,
        "chunkName": "MMD Authoring Metadata",
    }


@pytest.mark.parametrize("matches", [True, False])
def test_bones_only_transaction_checks_bones_and_ignores_other_sections(matches) -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root", bones_only=True)
    bones = replace(_spec(suffix="-new"), materials=(), morphs=())
    context.scene = replace(_spec(), model=bones.model, bones=bones.bones)
    authority.rebase_write_bindings("|root", bones)
    if matches:
        authority.commit_write("|root")
        assert context.active is None
    else:
        context.scene = replace(context.scene, bones=_spec().bones)
        with pytest.raises(ValueError, match="fingerprint mismatch"):
            authority.commit_write("|root")


def test_rebase_is_single_use_read_only_and_updates_all_bindings() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")
    rebased = _spec(suffix="-new")
    context.scene = rebased

    authority.rebase_write_bindings("|root", rebased)

    assert context.active is not None
    assert context.active["bindings_rebased"] is True
    assert context.active["target"] == rebased.to_mapping()
    assert context.active["bone_bindings"] == {0: "|root|bone-new"}
    assert context.active["material_bindings"] == {0: "|root|material-new"}
    assert context.active["morph_bindings"] == {0: "|root|morph-new"}
    assert context.active["mutated"] is True
    assert [call[0] for call in context.calls] == ["undo_info", "undo_info"]

    with pytest.raises(ValueError, match="already been rebased"):
        authority.rebase_write_bindings("|root", rebased)


def test_failed_rebase_rolls_back_completed_structural_mutation() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")
    context.scene = _spec(suffix="-actual")
    wrong_target = _spec(suffix="-target")

    with pytest.raises(ValueError, match="binding/index set does not match"):
        authority.rebase_write_bindings("|root", wrong_target)

    authority.rollback_write("|root")

    assert context.undo_count == 1
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert context.active is None


def test_commit_mismatch_keeps_chunk_for_runner_rollback() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")
    context.scene = replace(context.scene, model=MmdModelInfo(name="tampered"))
    authority.mark_mutation()

    with pytest.raises(ValueError, match="fingerprint mismatch"):
        authority.commit_write("|root")

    assert context.active is not None
    assert context.chunk_open is True
    assert context.undo_count == 0

    authority.rollback_write("|root")
    assert context.active is None
    assert context.chunk_open is False
    assert context.undo_count == 1
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert [call[0] for call in context.calls] == [
        "undo_info",
        "undo_info",
        "undo_info",
        "undo",
    ]


def test_empty_rollback_closes_owned_chunk_without_global_undo() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    authority.rollback_write("|root")

    assert context.active is None
    assert context.chunk_open is False
    assert context.undo_count == 0
    assert [call[0] for call in context.calls] == [
        "undo_info",
        "undo_info",
        "undo_info",
    ]


def test_partial_structural_mutation_is_reconciled_before_rollback() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    # Simulate an adjacent structural writer that changed owned scene state
    # and then raised before the coordinator could call rebase.
    context.scene = _spec(suffix="-partial")
    authority.rollback_write("|root")

    assert context.undo_count == 1
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert context.active is None
    assert context.chunk_open is False


def test_explicit_mutation_boundary_rolls_back_spec_external_scene_state() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    # A shading assignment or connection can change Maya state without
    # changing the semantic authoring Spec fingerprint.
    context.external_state = "assigned-to-replacement"
    authority.mark_mutation()

    authority.rollback_write("|root")

    assert context.undo_count == 1
    assert context.external_state == "original"
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert context.active is None


def test_readback_exception_after_partial_mutation_fails_closed_to_undo() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    # Simulate a writer that changed scene state before its rollback readback
    # became unavailable.  The unreadable state must still consume this
    # transaction's Undo item.
    context.scene = _spec(suffix="-partial")
    context.read_spec_error = RuntimeError("injected readback failure")

    authority.rollback_write("|root")

    assert context.undo_count == 1
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert context.active is None
    assert context.chunk_open is False


def test_commit_readback_exception_marks_partial_mutation_for_rollback() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    context.scene = _spec(suffix="-partial")
    context.read_spec_error = RuntimeError("injected commit readback failure")

    with pytest.raises(ValueError, match="failed to verify metadata transaction"):
        authority.commit_write("|root")

    assert context.active is not None
    assert context.active["mutated"] is True
    authority.rollback_write("|root")

    assert context.undo_count == 1
    assert context.scene.fingerprint() == _spec().fingerprint()
    assert context.active is None
    assert context.chunk_open is False


def test_commit_success_closes_chunk_and_clears_shared_state() -> None:
    context = _FakeContext()
    authority = context.authority()
    authority.begin_write("|root")

    authority.commit_write("|root")

    assert context.active is None
    assert context.chunk_open is False
    assert context.undo_count == 0


def test_begin_rejects_disabled_undo_without_active_state_or_chunk() -> None:
    context = _FakeContext()
    context.undo_enabled = False

    with pytest.raises(ValueError, match="undo must be enabled"):
        context.authority().begin_write("|root")

    assert context.active is None
    assert context.chunk_open is False
