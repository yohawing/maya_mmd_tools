"""Model-scoped Mirror Pose and Mirror Select primitives.

    The helpers are deliberately Maya-command agnostic at the pairing layer.
    ``resolve_mirror_mappings`` supplies UUID-resolved nodes and MMD bone names;
    scene mutation is limited to current transform values and is rolled back
    atomically on failure.  The MMD reflection contract is local X-plane reflection: ``tx``, ``ry`` and
    ``rz`` negate while ``ty``, ``tz`` and ``rx`` are unchanged.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
import math
import re
import unicodedata
from typing import Iterable, Mapping
from uuid import uuid4

from .constants import ATTR_MMD_BONE_INDEX, ATTR_MMD_BONE_NAME, ATTR_MMD_BONE_NAME_EN
from .pose_authoring import selected_pose_layer, validate_pose_input
from .mmd_control_rig_basis import (
    IDENTITY_QUATERNION,
    bone_to_control,
    control_to_bone,
    validate_basis_record,
)


_CHANNELS = (
    "translateX",
    "translateY",
    "translateZ",
    "rotateX",
    "rotateY",
    "rotateZ",
)


class MirrorActionError(RuntimeError):
    """Raised when a mirror pair or scene mutation is not provable safe."""


@dataclass(frozen=True)
class MirrorEntry:
    """One UUID-owned MMD joint or Control Rig node."""

    identity: str
    node: str
    joint: str
    names: tuple[str, ...]
    authoring_basis: tuple[float, float, float, float] = IDENTITY_QUATERNION
    # MMD-owned joints expose the PMX motion basis through jointOrient.
    joint_orient: tuple[float, float, float, float] = IDENTITY_QUATERNION
    bind_world_matrix: tuple[float, ...] | None = None
    bind_parent_matrix: tuple[float, ...] | None = None


@dataclass(frozen=True)
class MirrorMapping:
    """A source node and its validated opposite-side destination."""

    source: MirrorEntry
    target: MirrorEntry


def bind_world_contexts(canonical, parent_by_index, local_records) -> dict:
    """Compose each joint's bind matrix and its parent's, both in model space."""

    bind_worlds = {}

    def resolve(index):
        if index in bind_worlds:
            return bind_worlds[index]
        local, _orient, _translation = local_records[index]
        parent_index = parent_by_index[index]
        world = local * resolve(parent_index) if parent_index is not None else local
        bind_worlds[index] = world
        return world

    result = {}
    for index, joint in canonical.items():
        world = resolve(index)
        parent_index = parent_by_index[index]
        parent = resolve(parent_index) if parent_index is not None else type(world)()
        _local, orient, _translation = local_records[index]
        result[joint] = {
            "joint_orient": tuple(
                float(getattr(orient, component)) for component in ("x", "y", "z", "w")
            ),
            "bind_world_matrix": tuple(float(value) for value in world),
            "bind_parent_matrix": tuple(float(value) for value in parent),
        }
    return result


def _side_key(name: str) -> tuple[str, str] | None:
    """Return ``(side, base)`` for one explicit left/right name.

    PMX Japanese names use ``左``/``右``.  English metadata additionally
    accepts Left/Right words and conventional ``_L``/``_R`` suffixes.  Names
    without an explicit side (including center/root bones) are unpaired.
    """

    normalized = unicodedata.normalize("NFKC", str(name or "")).strip()
    if not normalized:
        return None
    for marker, side in (("左", "L"), ("右", "R")):
        if normalized.count(marker):
            if normalized.count(marker) != 1:
                return None
            base = normalized.replace(marker, "", 1)
            return side, _base_key(base)

    lowered = normalized.casefold()
    word = re.search(r"(?:^|[\s_.-])(left|right)(?=$|[\s_.-])", lowered)
    if word is None:
        word = re.search(
            r"^(left|right)(?=[A-Z0-9_\-. ])", normalized, flags=re.IGNORECASE
        )
    if word is not None:
        side = "L" if word.group(1).casefold() == "left" else "R"
        base = normalized[: word.start(1)] + normalized[word.end(1) :]
        return side, _base_key(base)

    suffix = re.search(r"(?:^|[\s_.-])([lr])$", lowered)
    if suffix is not None:
        return suffix.group(1).upper(), _base_key(normalized[: suffix.start(1)])
    return None


def _base_key(value: str) -> str:
    """Normalize a side-stripped name while preserving non-Latin scripts."""

    return re.sub(r"[^\w\u0080-\uffff]+", "", value.casefold())


def build_mirror_pairs(entries: Iterable[MirrorEntry]) -> Mapping[str, MirrorEntry]:
    """Build an identity-to-opposite map, rejecting ambiguous pairs."""

    unique = {}
    for entry in entries:
        if not entry.identity or entry.identity in unique:
            raise MirrorActionError("duplicate or missing mirror identity")
        if not entry.node or not entry.joint:
            raise MirrorActionError("mirror entry is incomplete")
        unique[entry.identity] = entry

    candidates: dict[tuple[str, str], set[str]] = {}
    for entry in unique.values():
        for name in entry.names:
            key = _side_key(name)
            if key is not None and key[1]:
                candidates.setdefault(key, set()).add(entry.identity)

    result: dict[str, MirrorEntry] = {}
    for (side, base), identities in candidates.items():
        opposite = "R" if side == "L" else "L"
        opposite_ids = candidates.get((opposite, base), set())
        if len(identities) != 1 or len(opposite_ids) != 1:
            continue
        identity = next(iter(identities))
        opposite_id = next(iter(opposite_ids))
        if identity == opposite_id:
            continue
        existing = result.get(identity)
        target = unique[opposite_id]
        if existing is not None and existing.identity != target.identity:
            raise MirrorActionError("ambiguous mirror counterpart")
        result[identity] = target
    return result


def mirrored_transform_values(
    translation: Iterable[float],
    rotation: Iterable[float],
    *,
    source_basis=IDENTITY_QUATERNION,
    target_basis=IDENTITY_QUATERNION,
) -> tuple[tuple[float, float, float], tuple[float, float, float]]:
    """Mirror one XYZ transform through source and target authoring bases."""

    translation = tuple(float(value) for value in translation)
    if len(translation) != 3 or not all(math.isfinite(value) for value in translation):
        raise MirrorActionError("mirror translation must contain XYZ")
    tx, ty, tz = translation
    rotation = tuple(float(value) for value in rotation)
    if len(rotation) != 3 or not all(math.isfinite(value) for value in rotation):
        raise MirrorActionError("mirror rotation must contain XYZ")
    if source_basis == IDENTITY_QUATERNION and target_basis == IDENTITY_QUATERNION:
        rx, ry, rz = rotation
        return (-tx, ty, tz), (rx, -ry, -rz)
    control_quaternion = _quaternion_from_euler_degrees(rotation)
    source_bone = control_to_bone(control_quaternion, source_basis)
    x, y, z, w = source_bone
    mirrored_bone = (x, -y, -z, w)
    target_quaternion = bone_to_control(mirrored_bone, target_basis)
    return (-tx, ty, tz), _euler_degrees_from_quaternion(target_quaternion)


def resolve_mirror_mappings(model_root: str, nodes: Iterable[str], metadata: Mapping, cmds) -> list[MirrorMapping]:
    """Pair joints or controllers with their opposite side.

    ``metadata`` is the Control Rig metadata with an explicit ``owner``.
    """

    entries = _mirror_entries(model_root, metadata, cmds)
    entry_by_node = {entry.node: entry for entry in entries}
    pair_by_identity = build_mirror_pairs(entries)
    mappings = []
    for node in nodes:
        paths = cmds.ls(node, long=True) or []
        entry = entry_by_node.get(str(paths[0])) if len(paths) == 1 else None
        if entry is None:
            raise ValueError(f"selection is not a validated MMD node: {node}")
        target = pair_by_identity.get(entry.identity)
        if target is None:
            raise ValueError(f"no unique mirror pair for {node}")
        mappings.append(MirrorMapping(entry, target))
    if metadata["owner"] != "CONTROL_OWNED":
        return mappings
    oriented = [
        mapping
        for mapping in mappings
        if mapping.source.authoring_basis != IDENTITY_QUATERNION
        and mapping.target.authoring_basis != IDENTITY_QUATERNION
    ]
    if not oriented:
        return mappings
    contexts = _joint_contexts(
        [entry.joint for mapping in oriented for entry in (mapping.source, mapping.target)], cmds
    )
    return [
        MirrorMapping(
            replace(mapping.source, **contexts[mapping.source.joint]),
            replace(mapping.target, **contexts[mapping.target.joint]),
        )
        if mapping in oriented
        else mapping
        for mapping in mappings
    ]


def _mirror_entries(model_root: str, metadata: Mapping, cmds) -> list[MirrorEntry]:
    """Build UUID-authoritative joint/control entries for this model."""

    joints = [
        str(joint)
        for joint in cmds.listRelatives(model_root, allDescendents=True, type="joint", fullPath=True) or []
        if cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=joint, exists=True)
    ]
    control_owned = metadata["owner"] == "CONTROL_OWNED"
    controls = _controls_by_joint(metadata, cmds) if control_owned else {}
    contexts = {} if control_owned else _joint_contexts(joints, cmds)
    entries = []
    seen_nodes = set()
    for joint in joints:
        names = [
            cmds.getAttr(f"{joint}.{attribute}")
            for attribute in (ATTR_MMD_BONE_NAME, ATTR_MMD_BONE_NAME_EN)
            if cmds.attributeQuery(attribute, node=joint, exists=True)
        ]
        names = tuple(dict.fromkeys(str(name) for name in names if name))
        if not names:
            continue
        identity = str(cmds.ls(joint, uuid=True)[0])
        if not control_owned:
            entries.append(MirrorEntry(identity, joint, joint, names, **contexts[joint]))
            continue
        # A joint without exactly one controller cannot be mirrored.
        if len(controls.get(joint, {})) != 1:
            continue
        ((node, basis),) = controls[joint].items()
        if node in seen_nodes:
            raise MirrorActionError("ambiguous Control Rig mirror node ownership")
        seen_nodes.add(node)
        entries.append(MirrorEntry(identity, node, joint, names, basis))
    return entries


def _controls_by_joint(metadata: Mapping, cmds) -> dict:
    """Map each bound joint to its controllers and their authoring bases."""

    from .mmd_control_rig_builder import resolve_mmd_control_rig_binding_joint

    bindings = metadata.get("bindings") or {}
    records = metadata.get("authoringBases") or {}
    bases = {}
    result = {}
    for role, control_uuid in (metadata.get("controls") or {}).items():
        paths = cmds.ls(control_uuid, long=True) or []
        if len(paths) != 1 or records.get(role) is None:
            raise MirrorActionError(f"Control Rig mirror basis is unavailable: {role}")
        path = str(paths[0])
        basis = validate_basis_record(records[role]).quaternion
        if bases.setdefault(path, basis) != basis:
            raise MirrorActionError(f"ambiguous Control Rig mirror basis: {path}")
        if bindings.get(role):
            joint = resolve_mmd_control_rig_binding_joint(cmds, bindings[role])
            result.setdefault(joint, {})[path] = basis
    return result


def _joint_contexts(joints: Iterable[str], cmds) -> dict:
    """Build JO and bind-world records without changing Maya time."""

    import maya.api.OpenMaya as om

    from ..converters.vmd_import_state import has_bind_translate, resolve_bind_translate

    parents = {}
    pending = list(joints)
    while pending:
        joint = pending.pop()
        if joint in parents:
            continue
        parents[joint] = (cmds.listRelatives(joint, parent=True, type="joint", fullPath=True) or [None])[0]
        if parents[joint]:
            pending.append(parents[joint])
    canonical = {}
    local_records = {}
    for joint in parents:
        if not cmds.attributeQuery(ATTR_MMD_BONE_INDEX, node=joint, exists=True):
            raise MirrorActionError(f"MMD mirror parent context is unavailable: {joint}")
        index = int(cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_INDEX}"))
        if index in canonical:
            raise MirrorActionError(f"MMD mirror bone index is ambiguous: {index}")
        if not has_bind_translate(joint):
            raise MirrorActionError(f"MMD mirror bind translation is unavailable: {joint}")
        canonical[index] = joint
        translation = resolve_bind_translate(joint)
        orient = om.MEulerRotation(
            *(math.radians(value) for value in cmds.getAttr(f"{joint}.jointOrient")[0])
        ).asQuaternion()
        transform = om.MTransformationMatrix()
        transform.setTranslation(om.MVector(*translation), om.MSpace.kTransform)
        transform.setRotation(orient)
        local_records[index] = (transform.asMatrix(), orient, translation)
    index_by_joint = {joint: index for index, joint in canonical.items()}
    parent_by_index = {index: index_by_joint.get(parents[joint]) for index, joint in canonical.items()}
    return bind_world_contexts(canonical, parent_by_index, local_records)


class MirrorPoseTransaction:
    """Mirror current transform values without changing animation topology."""

    def __init__(
        self,
        adapter,
        *,
        model_root: str,
        model_uuid: str,
        mappings: Iterable[MirrorMapping],
        scope_roots: Iterable[str] | None = None,
    ):
        self.adapter = adapter
        self.model_root = str(model_root)
        self.model_uuid = str(model_uuid)
        self.mappings = tuple(mappings)
        self.scope_roots = tuple(
            dict.fromkeys(str(scope) for scope in (scope_roots or (model_root,)))
        )
        self._snapshots: dict[str, tuple[dict[str, object], dict[str, tuple[str, ...]], dict[str, bool]]] = {}

    def apply(self) -> int:
        """Apply one atomic current-frame mirror operation."""

        if not self.mappings:
            raise MirrorActionError("no mirror mappings")
        cmds = self.adapter._cmds
        self._assert_model_uuid(cmds)
        nodes = []
        for mapping in self.mappings:
            nodes.extend((mapping.source.node, mapping.target.node))
        self._capture(cmds, nodes)
        # Read every source before the first write: a source may also be a target.
        target_locals = {}
        for mapping in self.mappings:
            if (
                mapping.source.bind_world_matrix is None
                or mapping.target.bind_world_matrix is None
            ):
                continue
            target = mapping.target.joint
            if target in target_locals:
                raise MirrorActionError(f"duplicate mirror target: {target}")
            target_locals[target] = self._mirrored_local_transform(cmds, mapping)
        chunk = "Animator Mirror Pose " + uuid4().hex
        opened = self._open_undo(chunk)
        try:
            # Parent-side targets must settle before descendants are solved.
            # Stable depth ordering also covers intervening, unselected joints
            # (for example an arm-twist joint between arm and elbow).
            write_mappings = sorted(
                self.mappings,
                key=lambda mapping: mapping.target.joint.count("|"),
            )
            for mapping in write_mappings:
                source_values = self._snapshots[mapping.source.node][0]
                target = mapping.target.node
                if (
                    mapping.source.bind_world_matrix is not None
                    and mapping.target.bind_world_matrix is not None
                ):
                    if mapping.target.node == mapping.target.joint:
                        translation, rotation = self._mirrored_mmd_joint_values(
                            mapping,
                            target_locals[mapping.target.joint],
                        )
                    else:
                        translation, rotation = self._mirrored_control_values(
                            mapping,
                            target_locals[mapping.target.joint],
                        )
                else:
                    translation, rotation = mirrored_transform_values(
                        (source_values[channel] for channel in _CHANNELS[:3]),
                        (source_values[channel] for channel in _CHANNELS[3:]),
                        source_basis=mapping.source.authoring_basis,
                        target_basis=mapping.target.authoring_basis,
                    )
                mirrored_values = dict(zip(_CHANNELS, (*translation, *rotation)))
                layered_values = {}
                for channel, value in mirrored_values.items():
                    incoming = self._snapshots[target][1][channel]
                    if opened and self._is_layer_blend(cmds, incoming):
                        layered_values[channel] = value
                        continue
                    if incoming and not self._is_direct_anim_curve(cmds, incoming):
                        raise MirrorActionError(
                            f"mirror target has an unsupported writer: {target}.{channel}"
                        )
                    if incoming and not opened:
                        raise MirrorActionError(
                            "Mirror Pose requires Maya Undo for keyed targets"
                        )
                    self._write_channel(
                        cmds,
                        f"{target}.{channel}",
                        value,
                        self._snapshots[target][2][channel],
                        writer=incoming[0] if incoming else None,
                    )
                if layered_values:
                    self._write_layered_channels(cmds, target, layered_values)
            return len(self.mappings)
        except Exception as exc:
            try:
                if opened:
                    self._close_undo(opened)
                    opened = False
                    # An empty chunk never enters the queue. Undo would then
                    # revert the user's preceding action.
                    if cmds.undoInfo(query=True, undoName=True) == chunk:
                        cmds.undo()
                    self._restore(cmds)
                else:
                    self._restore(cmds)
            except Exception as rollback_error:
                raise MirrorActionError(
                    f"Mirror Pose failed and rollback was incomplete: {rollback_error}"
                ) from exc
            raise MirrorActionError(str(exc)) from exc
        finally:
            self._close_undo(opened)

    def _capture(self, cmds, nodes: Iterable[str]) -> None:
        for node in dict.fromkeys(nodes):
            paths = cmds.ls(node, long=True) or []
            if len(paths) != 1 or str(paths[0]) != str(node):
                raise MirrorActionError(f"ambiguous mirror node: {node}")
            try:
                rotate_order = int(cmds.getAttr(f"{node}.rotateOrder"))
            except Exception:
                # Lightweight doubles and older imported joints may omit the
                # optional plug; the MMD contract defaults to XYZ (0).
                rotate_order = 0
            if rotate_order != 0:
                raise MirrorActionError(
                    f"unsupported non-XYZ rotate order on mirror node: {node}"
                )
            values = {}
            incoming = {}
            locks = {}
            for channel in _CHANNELS:
                plug = f"{node}.{channel}"
                try:
                    values[channel] = float(cmds.getAttr(plug))
                    incoming[channel] = tuple(
                        str(source)
                        for source in (
                            cmds.listConnections(
                                plug,
                                source=True,
                                destination=False,
                                plugs=True,
                            )
                            or []
                        )
                    )
                    locks[channel] = bool(cmds.getAttr(plug, lock=True))
                except Exception as exc:
                    raise MirrorActionError(f"mirror channel unavailable: {plug}") from exc
            self._snapshots[str(node)] = (values, incoming, locks)

    def _mirrored_local_transform(self, cmds, mapping: MirrorMapping):
        """Reflect the source's motion relative to its parent onto the target.

        Working relative to the parent keeps the target attached to the body
        when the motion has moved or turned the whole model. A control is read
        from its own channels: its joint also holds the IK result, which must
        not end up on the opposite control.
        """

        try:
            import maya.api.OpenMaya as om

            reflection = om.MMatrix(
                (
                    -1.0, 0.0, 0.0, 0.0,
                    0.0, 1.0, 0.0, 0.0,
                    0.0, 0.0, 1.0, 0.0,
                    0.0, 0.0, 0.0, 1.0,
                )
            )
            source, target = mapping.source, mapping.target
            if source.node == source.joint:
                source_local = om.MMatrix(
                    cmds.xform(source.joint, query=True, matrix=True, objectSpace=True)
                )
            else:
                values = self._snapshots[source.node][0]
                control_rotation = _quaternion_from_euler_degrees(
                    values[channel] for channel in _CHANNELS[3:]
                )
                bone_rotation = om.MQuaternion(
                    *control_to_bone(control_rotation, source.authoring_basis)
                )
                source_local = (bone_rotation * om.MQuaternion(*source.joint_orient)).asMatrix()
            source_delta = (
                om.MMatrix(source.bind_world_matrix).inverse()
                * source_local
                * om.MMatrix(source.bind_parent_matrix)
            )
            local = om.MTransformationMatrix(
                om.MMatrix(target.bind_world_matrix)
                * reflection
                * source_delta
                * reflection
                * om.MMatrix(target.bind_parent_matrix).inverse()
            )
            scale = local.scale(om.MSpace.kTransform)
            shear = local.shear(om.MSpace.kTransform)
        except Exception as exc:
            raise MirrorActionError(
                f"MMD mirror solve failed: {mapping.target.node}"
            ) from exc
        if any(abs(value - 1.0) > 1.0e-6 for value in scale) or any(
            abs(value) > 1.0e-6 for value in shear
        ):
            raise MirrorActionError(
                f"mirror target requires unsupported scale or shear: {target.joint}"
            )
        return local

    def _mirrored_mmd_joint_values(
        self,
        mapping: MirrorMapping,
        local,
    ):
        """Solve target TR channels from its mirrored local transform."""

        try:
            import maya.api.OpenMaya as om

            translate = local.translation(om.MSpace.kTransform)
            total_rotation = local.rotation(asQuaternion=True)
            joint_orient = om.MQuaternion(*mapping.target.joint_orient)
            rotate = total_rotation * joint_orient.inverse()
            translation = (float(translate.x), float(translate.y), float(translate.z))
            rotation = self._closest_target_rotation(om, mapping, rotate)
        except MirrorActionError:
            raise
        except Exception as exc:
            raise MirrorActionError(
                f"MMD mirror channel solve failed: {mapping.target.node}"
            ) from exc
        if not all(math.isfinite(value) for value in (*translation, *rotation)):
            raise MirrorActionError(f"MMD mirror result is invalid: {mapping.target.node}")
        return translation, rotation

    def _mirrored_control_values(
        self,
        mapping: MirrorMapping,
        local,
    ):
        """Solve a Control Rig target from its driven joint's local transform."""

        try:
            import maya.api.OpenMaya as om

            total_rotation = local.rotation(asQuaternion=True)
            joint_orient = om.MQuaternion(*mapping.target.joint_orient)
            bone_rotation = total_rotation * joint_orient.inverse()
            control_rotation = bone_to_control(
                tuple(
                    float(getattr(bone_rotation, component))
                    for component in ("x", "y", "z", "w")
                ),
                mapping.target.authoring_basis,
            )
            control_quaternion = om.MQuaternion(*control_rotation)
            source_values = self._snapshots[mapping.source.node][0]
            translation = (
                -float(source_values["translateX"]),
                float(source_values["translateY"]),
                float(source_values["translateZ"]),
            )
            rotation = self._closest_target_rotation(om, mapping, control_quaternion)
        except MirrorActionError:
            raise
        except Exception as exc:
            raise MirrorActionError(
                f"Control Rig mirror channel solve failed: {mapping.target.node}"
            ) from exc
        if not all(math.isfinite(value) for value in (*translation, *rotation)):
            raise MirrorActionError(f"Control Rig mirror result is invalid: {mapping.target.node}")
        return translation, rotation

    def _closest_target_rotation(self, om, mapping, quaternion):
        euler = quaternion.asEulerRotation()
        euler.reorderIt(om.MEulerRotation.kXYZ)
        current = self._snapshots[mapping.target.node][0]
        reference = om.MEulerRotation(
            *(math.radians(float(current[f"rotate{axis}"])) for axis in "XYZ"),
            om.MEulerRotation.kXYZ,
        )
        euler = euler.closestSolution(reference)
        return tuple(math.degrees(float(value)) for value in (euler.x, euler.y, euler.z))

    def _restore(self, cmds) -> None:
        self._assert_model_uuid(cmds)
        for node, (values, incoming, locks) in self._snapshots.items():
            for channel in _CHANNELS:
                plug = f"{node}.{channel}"
                current = tuple(
                    str(source)
                    for source in (
                        cmds.listConnections(
                            plug,
                            source=True,
                            destination=False,
                            plugs=True,
                        )
                        or []
                    )
                )
                if current != incoming[channel]:
                    raise MirrorActionError(f"mirror topology changed: {plug}")
                if not incoming[channel]:
                    self._set_channel(cmds, plug, values[channel], locks[channel])

    @staticmethod
    def _set_channel(cmds, plug: str, value: float, locked: bool) -> None:
        if locked:
            cmds.setAttr(plug, lock=False)
        try:
            cmds.setAttr(plug, value)
        finally:
            if locked:
                cmds.setAttr(plug, lock=True)

    @classmethod
    def _write_channel(
        cls,
        cmds,
        plug: str,
        value: float,
        locked: bool,
        *,
        writer: str | None,
    ) -> None:
        if not writer:
            cls._set_channel(cmds, plug, value, locked)
            return
        if locked:
            cmds.setAttr(plug, lock=False)
        try:
            current_time = float(cmds.currentTime(query=True))
            node, channel = plug.rsplit(".", 1)
            cmds.setKeyframe(
                node,
                attribute=channel,
                time=(current_time,),
            )
            curve = writer.rsplit(".", 1)[0]
            cmds.keyframe(
                curve,
                edit=True,
                time=(current_time, current_time),
                valueChange=float(value),
                absolute=True,
            )
        finally:
            if locked:
                cmds.setAttr(plug, lock=True)

    def _write_layered_channels(self, cmds, target: str, values: Mapping[str, float]) -> None:
        """Key animation-layer channels on the current frame of one layer.

        The user's selected layer wins. Otherwise the key goes to the layer that
        already holds the bone's keys: a key on the base layer would offset the
        whole motion.
        """

        layer = selected_pose_layer(cmds)
        if layer == cmds.animLayer(query=True, root=True):
            layer = None
        locks = self._snapshots[target][2]
        by_layer: dict[str, list[str]] = {}
        try:
            for channel, value in values.items():
                plug = f"{target}.{channel}"
                if locks[channel]:
                    cmds.setAttr(plug, lock=False)
                validate_pose_input(cmds, plug)
                key_layer = layer or self._keyed_layer(cmds, plug)
                if key_layer == layer:
                    cmds.animLayer(layer, edit=True, attribute=plug)
                by_layer.setdefault(key_layer, []).append(channel)
            for key_layer in by_layer:
                if cmds.animLayer(key_layer, query=True, lock=True):
                    raise MirrorActionError(f"animation layer is locked: {key_layer}")
                if (
                    cmds.animLayer(key_layer, query=True, mute=True)
                    or cmds.animLayer(key_layer, query=True, weight=True) <= 0
                ):
                    raise MirrorActionError(
                        f"animation layer is muted or has zero weight: {key_layer}"
                    )
            # Rotation layers blend XYZ together, so set every value before keying.
            for channel, value in values.items():
                cmds.setAttr(f"{target}.{channel}", value)
            for key_layer, channels in by_layer.items():
                cmds.setKeyframe(target, attribute=channels, animLayer=key_layer)
            # Recompute the layer blends so the check sees the keys, not the
            # values set above. Moving time would discard unkeyed poses.
            plugs = [f"{target}.{channel}" for channel in values]
            writers = cmds.listConnections(plugs, source=True, destination=False) or []
            blends = cmds.ls(cmds.listHistory(writers, pruneDagObjects=True) or [], type="animBlendNodeBase")
            cmds.dgdirty(blends)
            for channel, value in values.items():
                if abs(float(cmds.getAttr(f"{target}.{channel}")) - value) > 1.0e-3:
                    raise MirrorActionError(
                        f"another layer hides the key on {', '.join(by_layer)}: "
                        f"{target}.{channel}"
                    )
        finally:
            for channel in values:
                if locks[channel]:
                    cmds.setAttr(f"{target}.{channel}", lock=True)

    @staticmethod
    def _keyed_layer(cmds, plug: str) -> str:
        """Return the layer that already holds the keys of ``plug``."""

        keyed = [
            str(layer)
            for layer in cmds.ls(type="animLayer") or []
            if cmds.animLayer(layer, query=True, findCurveForPlug=plug)
        ]
        if len(keyed) == 1:
            return keyed[0]
        best = str(cmds.animLayer([plug], query=True, bestLayer=True))
        return best if best in keyed or not keyed else keyed[-1]

    @staticmethod
    def _is_layer_blend(cmds, incoming: tuple[str, ...]) -> bool:
        return len(incoming) == 1 and str(
            cmds.nodeType(incoming[0].split(".", 1)[0])
        ).startswith("animBlendNode")

    @staticmethod
    def _is_direct_anim_curve(cmds, incoming: tuple[str, ...]) -> bool:
        if len(incoming) != 1:
            return False
        try:
            node = incoming[0].rsplit(".", 1)[0]
            return str(cmds.nodeType(node)).startswith("animCurve")
        except Exception:
            return False

    def _assert_model_uuid(self, cmds) -> None:
        roots = cmds.ls(self.model_root, uuid=True) or []
        if len(roots) != 1 or str(roots[0]) != self.model_uuid:
            raise MirrorActionError("MMD model UUID changed during Mirror Pose")
        root_paths = cmds.ls(self.model_root, long=True) or []
        if len(root_paths) != 1:
            raise MirrorActionError("MMD model root is ambiguous during Mirror Pose")
        scopes = []
        for scope in self.scope_roots:
            paths = cmds.ls(scope, long=True) or []
            if len(paths) != 1:
                raise MirrorActionError(f"Mirror Pose scope is ambiguous: {scope}")
            scopes.append(str(paths[0]))
        root_path = str(root_paths[0])
        if root_path not in scopes:
            scopes.insert(0, root_path)
        for mapping in self.mappings:
            for node in (mapping.source.node, mapping.target.node):
                paths = cmds.ls(node, long=True) or []
                if len(paths) != 1:
                    raise MirrorActionError(f"ambiguous mirror node: {node}")
                path = str(paths[0])
                if not any(path == scope or path.startswith(scope + "|") for scope in scopes):
                    raise MirrorActionError(f"mirror node is outside model scope: {node}")

    def _open_undo(self, name: str) -> bool:
        try:
            self.adapter.undo_info(openChunk=True, chunkName=name)
            return True
        except Exception:
            return False

    def _close_undo(self, opened: bool) -> None:
        if opened:
            try:
                self.adapter.undo_info(closeChunk=True)
            except Exception:
                pass


def _quaternion_from_euler_degrees(values) -> tuple[float, float, float, float]:
    """Convert Maya XYZ Euler degrees to an xyzw quaternion."""

    x, y, z = (math.radians(float(value)) * 0.5 for value in values)
    cx, sx = math.cos(x), math.sin(x)
    cy, sy = math.cos(y), math.sin(y)
    cz, sz = math.cos(z), math.sin(z)
    return (
        sx * cy * cz - cx * sy * sz,
        cx * sy * cz + sx * cy * sz,
        cx * cy * sz - sx * sy * cz,
        cx * cy * cz + sx * sy * sz,
    )


def _euler_degrees_from_quaternion(quaternion) -> tuple[float, float, float]:
    """Convert an xyzw quaternion to Maya XYZ Euler degrees."""

    x, y, z, w = (float(value) for value in quaternion)
    sinr = 2.0 * (w * x + y * z)
    cosr = 1.0 - 2.0 * (x * x + y * y)
    roll = math.atan2(sinr, cosr)
    sinp = 2.0 * (w * y - z * x)
    pitch = math.copysign(math.pi / 2.0, sinp) if abs(sinp) >= 1.0 else math.asin(sinp)
    siny = 2.0 * (w * z + x * y)
    cosy = 1.0 - 2.0 * (y * y + z * z)
    yaw = math.atan2(siny, cosy)
    return tuple(math.degrees(value) for value in (roll, pitch, yaw))
