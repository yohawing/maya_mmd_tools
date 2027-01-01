"""Keep a copy of the scene's keys while an operation that cannot be undone replaces them."""

from __future__ import annotations

from typing import Iterable, Optional

from maya import cmds

from mmd_tools.core.logger import get_logger

logger = get_logger(__name__)

# Time curves drive the other curves, so they come back last.
_CURVE_TYPES = ("animCurveTL", "animCurveTA", "animCurveTU", "animCurveTT")
_TIME_CURVE_MARKER = "mmdVmdRotationTimeCurve"
_LAYER_SETTINGS = (
    "mute", "solo", "weight", "override", "passthrough", "rotationAccumulationMode", "scaleAccumulationMode", "lock",
)


class AnimationBackup:
    """Copies of every keyed curve, the animation layers, and the unkeyed values of ``nodes``.

    Copying the curve nodes keeps tangents and infinity without reading single keys,
    so an import that succeeds only pays for the copy. Call ``restore`` or ``discard`` once.
    """

    def __init__(self, nodes: Iterable[str]):
        self._root = _root_layer()
        self._layers = [
            (
                layer,
                cmds.ls(layer, uuid=True)[0],
                cmds.animLayer(layer, query=True, parent=True),
                {name: cmds.getAttr(f"{layer}.{name}") for name in _LAYER_SETTINGS},
                cmds.animLayer(layer, query=True, attribute=True) or [],
            )
            for layer in _layers_below(self._root)
        ]
        # Blend nodes disappear with their layer, so remember the channel and layer they stand for.
        channels = {}
        for plug in dict.fromkeys(plug for *_, plugs in self._layers for plug in plugs):
            for layer in [self._root, *(cmds.animLayer([plug], query=True, affectedLayers=True) or [])]:
                channels[self._input(plug, layer)] = (plug, layer)

        curves = [curve for kind in _CURVE_TYPES for curve in cmds.ls(exactType=kind) or []]
        uuids = cmds.ls(curves, uuid=True) if curves else []
        self._copies = cmds.duplicate(curves, name="mmdKeyBackup") if curves else []
        # A marked copy would be taken for the model's own time curve.
        self._marked = [copy for copy in self._copies if cmds.objExists(f"{copy}.{_TIME_CURVE_MARKER}")]
        for copy in self._marked:
            cmds.setAttr(f"{copy}.{_TIME_CURVE_MARKER}", False)
        self._curves = []
        for curve, uuid, copy in zip(curves, uuids, self._copies):
            outputs = cmds.listConnections(
                f"{curve}.output", source=False, destination=True, plugs=True, skipConversionNodes=True,
            ) or []
            time = cmds.connectionInfo(f"{curve}.input", sourceFromDestination=True)
            self._curves.append((curve, uuid, copy, time, [channels.get(plug, (plug, None)) for plug in outputs]))

        plugs = {plug: (plug, None) for node in nodes for plug in _keyable_plugs(node)}
        plugs.update(channels)
        self._values = [
            (channel, cmds.getAttr(plug)) for plug, channel in plugs.items()
            if not cmds.connectionInfo(plug, isDestination=True) and cmds.getAttr(plug, settable=True)
        ]

    def _input(self, plug: str, layer) -> str:
        """Return the plug that holds the keys of a channel on a layer."""
        if layer is None:
            return plug
        if layer != self._root:
            return cmds.animLayer(layer, query=True, layeredPlug=plug)
        above = [name for name in cmds.animLayer([plug], query=True, affectedLayers=True) or [] if name != layer]
        # The lowest layer reads the base animation from its other input.
        return cmds.animLayer(above[0], query=True, layeredPlug=plug).replace(".inputB", ".inputA") if above else plug

    def discard(self) -> None:
        """Delete the copies that are not in use."""
        unused = [
            copy for copy in cmds.ls(self._copies) or []
            if not cmds.listConnections(f"{copy}.output", source=False, destination=True)
        ]
        if unused:
            cmds.delete(unused)

    def restore(self) -> None:
        """Bring back the keys, layers and values, and delete the curves and layers made since."""
        self._restore_layers()
        # Maya evaluates the axes of a quaternion rotation together, so replace all curves of a node or none.
        changed = {
            plug.split(".", 1)[0]
            for _, uuid, copy, _, channels in self._curves
            if not cmds.ls(uuid) or _keys(cmds.ls(uuid)[0]) != _keys(copy)
            for plug, _layer in channels
        }
        kept = set()
        for name, uuid, copy, time, channels in self._curves:
            original = (cmds.ls(uuid) or [None])[0]
            if original and not any(plug.split(".", 1)[0] in changed for plug, _layer in channels):
                copy = original
            targets = [target for target in (self._input(*channel) for channel in channels) if cmds.objExists(target)]
            replaced = {original} - {None, copy}
            for target in targets:
                replaced.update(cmds.listConnections(target, destination=False, type="animCurve") or [])
                if not cmds.isConnected(f"{copy}.output", target, ignoreUnitConversion=True):
                    cmds.connectAttr(f"{copy}.output", target, force=True)
            replaced.discard(copy)
            if copy == original:
                kept.add(copy)
                continue
            if replaced and not original:
                # Metadata can refer to the curve that is in place now, so take over its identity.
                uuid = cmds.ls(next(iter(replaced)), uuid=True)[0]
            if copy in self._marked:
                cmds.setAttr(f"{copy}.{_TIME_CURVE_MARKER}", True)
            if replaced:
                cmds.delete(list(replaced))
            if time and cmds.objExists(time):
                cmds.connectAttr(time, f"{copy}.input", force=True)
            cmds.rename(copy, uuid, uuid=True)
            if cmds.objExists(name):
                cmds.rename(name, "mmdReplacedKeys")  # made since, and deleted below or by a later curve
            kept.add(cmds.rename(copy, name))
        kept.update(self._copies)
        created = [curve for curve in cmds.ls(exactType=_CURVE_TYPES) or [] if curve not in kept]
        if created:
            cmds.delete(created)
        for channel, value in self._values:
            target = self._input(*channel)
            if cmds.objExists(target) and cmds.getAttr(target, settable=True) and cmds.getAttr(target) != value:
                cmds.setAttr(target, value)
        self.discard()

    def _restore_layers(self) -> None:
        known = {uuid for _, uuid, *_ in self._layers}
        for layer in _layers_below(_root_layer()):
            if cmds.objExists(layer) and cmds.ls(layer, uuid=True)[0] not in known:
                cmds.delete(layer)
        for layer, uuid, parent, settings, plugs in self._layers:
            if not cmds.ls(uuid):
                cmds.rename(cmds.animLayer(layer, parent=parent), uuid, uuid=True)
            cmds.setAttr(f"{layer}.lock", False)
            current = set(cmds.animLayer(layer, query=True, attribute=True) or [])
            for plug in current.difference(plugs):
                cmds.animLayer(layer, edit=True, removeAttribute=plug)
            for plug in plugs:
                if plug not in current and cmds.objExists(plug):
                    cmds.animLayer(layer, edit=True, attribute=plug)
            siblings = [name for name, _, other, *_ in self._layers if other == parent]
            index = siblings.index(layer)
            if index:
                cmds.animLayer(layer, edit=True, moveLayerAfter=siblings[index - 1])
            for name, value in settings.items():
                if cmds.getAttr(f"{layer}.{name}", settable=True):
                    cmds.setAttr(f"{layer}.{name}", value)


def _root_layer() -> Optional[str]:
    return cmds.animLayer(query=True, root=True) if cmds.ls(type="animLayer") else None


def _layers_below(layer: Optional[str]) -> list:
    """Return the layers under ``layer``, parents before children and in stacking order."""
    result = []
    if layer is None:
        return result
    for child in cmds.animLayer(layer, query=True, children=True) or []:
        result += [child, *_layers_below(child)]
    return result


def _keyable_plugs(node: str) -> list:
    if cmds.nodeType(node) == "joint":
        # Motion only moves and turns bones, and models have hundreds of them.
        return [f"{node}.{channel}{axis}" for channel in ("translate", "rotate") for axis in "XYZ"]
    return [f"{node}.{name}" for name in cmds.listAttr(node, keyable=True, scalar=True, multi=True) or []]


def _keys(curve: str) -> tuple:
    return (
        *(cmds.keyframe(curve, query=True, **{column: True}) for column in ("timeChange", "valueChange")),
        *(cmds.keyTangent(curve, query=True, **{column: True}) for column in ("inAngle", "outAngle")),
    )
