"""Runtime morph bake helpers for VMD conversion."""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import maya.cmds as cmds

from . import vmd_profile
from .vmd_context import resolve_morph_animation_context
from .vmd_scene_keying import _ensure_fallback_allowed


def bake_morph_weights_from_runtime(
    converter_or_context,
    frame: int,
    morph_weights: list,
    pmx_morph_names: Optional[List[str]] = None,
) -> None:
    """Bake one runtime-evaluated PMX morph-weight row to Maya blendShape attrs."""
    context = resolve_morph_animation_context(converter_or_context)
    if not morph_weights:
        return

    pmx_morph_names = pmx_morph_names or []
    for index, weight in enumerate(morph_weights):
        if index >= len(pmx_morph_names):
            continue
        morph_name = pmx_morph_names[index]
        mappings = context.iter_morph_mappings(context.morph_name_mapping.get(morph_name))
        if not mappings:
            continue

        for morph_node, weight_attr, _ in mappings:
            try:
                cmds.setKeyframe(
                    morph_node,
                    attribute=weight_attr,
                    time=frame,
                    value=float(weight),
                )
            except Exception as e:
                context.logger.debug(f"runtime morph bake error for {morph_name} at frame {frame}: {e}")


def bake_morph_weight_cache_from_runtime(
    converter_or_context,
    morph_cache: List[Tuple[float, list]],
    pmx_morph_names: Optional[List[str]] = None,
) -> None:
    """Batch-key runtime-evaluated morph weight cache to blendShape/network weights."""
    context = resolve_morph_animation_context(converter_or_context)
    if not morph_cache or not pmx_morph_names:
        return

    # Bind each PMX index to its output lists once, preserving shared channels.
    width = max(len(weights) for _, weights in morph_cache)
    samples_by_node: Dict[str, Dict[str, List[Tuple[float, float]]]] = {}
    targets = []
    keyed_morphs = set()
    for index, morph_name in enumerate(pmx_morph_names):
        if index >= width:
            break
        destinations = []
        mappings = context.iter_morph_mappings(context.morph_name_mapping.get(morph_name))
        for morph_node, weight_attr, _ in mappings:
            node_samples = samples_by_node.setdefault(morph_node, {})
            destinations.append(node_samples.setdefault(weight_attr, []))
        if destinations:
            targets.append((index, destinations))
            keyed_morphs.add(morph_name)

    if not targets:
        return

    for frame, morph_weights in morph_cache:
        row_size = len(morph_weights)
        if row_size <= targets[0][0]:
            continue
        time = float(frame)
        for index, destinations in targets:
            if index >= row_size:
                break
            sample = (time, float(morph_weights[index]))
            for samples in destinations:
                samples.append(sample)

    animation_layer = context.anim_layer if context.use_animation_layers and context.anim_layer else None
    keyed_nodes = 0
    for morph_node, channel_samples in samples_by_node.items():
        samples_to_key = (
            context.samples_as_anim_layer_deltas(morph_node, channel_samples)
            if animation_layer
            else channel_samples
        )
        try:
            if context.batch_key_scalar_channels(morph_node, samples_to_key, animation_layer):
                keyed_nodes += 1
                continue
        except Exception as exc:
            context.logger.debug(f"runtime morph batch keying failed for {morph_node}: {exc}")
            for weight_attr in samples_to_key:
                _ensure_fallback_allowed(
                    morph_node,
                    weight_attr,
                    animation_layer,
                    f"runtime morph batch keying failed: {exc!r}",
                )

        for weight_attr, samples in samples_to_key.items():
            _ensure_fallback_allowed(
                morph_node,
                weight_attr,
                animation_layer,
                "batch_key_scalar_channels returned False for runtime morph samples",
            )
            for frame, weight in samples:
                try:
                    key_args = {
                        "attribute": weight_attr,
                        "time": frame,
                        "value": float(weight),
                    }
                    if animation_layer:
                        key_args["animLayer"] = animation_layer
                    with vmd_profile.scope("fallback_setKeyframe"):
                        cmds.setKeyframe(morph_node, **key_args)
                except Exception as exc:
                    context.logger.debug(
                        f"runtime morph fallback keying failed for {morph_node}.{weight_attr} at {frame}: {exc}"
                    )

    context.logger.info(
        f"runtime morph batch keying: nodes={keyed_nodes}/{len(samples_by_node)}, morphs={len(keyed_morphs)}"
    )
