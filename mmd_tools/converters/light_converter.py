# -*- coding: utf-8 -*-
"""インポート時に作る MMD ライトコントローラ。

MMD のライトはモデル全体に1つの平行光源。これを Maya 上で**操作可能なヌル
（draw 付き・MMD パラメータ付き）**として作る。

構成（get-or-create。既に MMD ライトがあれば再利用）:
- コントローラ用の transform（ヌル）= 操作ハンドル。`ATTR_MMD_LIGHT` タグ付き。
- その下に **directionalLight シェイプを再ペアレント**。こうすると VMD ライト
  アニメ（`*.mmd_light` ノードを探し、その配下の directionalLight シェイプに
  color、transform に rotate をキーする）が**無改修で動く**。
- 方向を示す **矢印 NURBS カーブ**を draw として同じ transform 配下に持つ。
- MMD パラメータ `mmd_light_color` をキー可能アトリビュートで持ち、ライトの
  color に接続。

シェーダーへの結線は `wire_mmd_shaders_to_mmd_light` が担当する。hardware shader は
Maya のシーンライト自動バインド（DIRECTION/LIGHTCOLOR）を使わず、コントローラの
worldMatrix（→ `MMDLightDirection`）と `mmd_light_color`（→ `MMDLightColor`）
だけを光源として参照する。ヌルを回すと MMD ライトベクトルが Viewport 2.0 で
ライブに変わる。
"""

from __future__ import annotations

import math
from typing import Optional, Sequence

from maya import cmds

from ..core.constants import ATTR_MMD_LIGHT, DEFAULT_LIGHT_NAME
from ..core.logger import get_logger
from ..core.maya_undo import undo_chunk_or_revert
from ..core.namespace_utils import NamespaceUtils

logger = get_logger("mmd_tools.converters.light_converter")

# MMD 既定のライト進行方向（MMD/マニフェスト空間）。MMD(左手系)→Maya(右手系) は
# (-x, y, -z)（ノート §13、GoldenOracle ゴールデン検証済みの harness と同一規約）。
_MMD_DEFAULT_DIRECTION = (0.5, -1.0, 1.0)

# MMD's default directional-light color is 154/255 on each RGB channel. Keep
# this as the creation-time default only: get-or-create must preserve any
# authored or animated color on an existing controller.
_MMD_DEFAULT_LIGHT_COLOR = 154.0 / 255.0

# VMD self-shadow state is scene-wide in MMD, so keep it on the existing
# tagged light controller rather than creating another settings node.
MMD_SELF_SHADOW_MODE_ATTR = "mmd_self_shadow_mode"
MMD_SELF_SHADOW_DISTANCE_ATTR = "mmd_self_shadow_distance"
_MMD_SELF_SHADOW_MODE_ENUM = "OFF:MODE1:MODE2"


def _direction_to_euler(dx: float, dy: float, dz: float):
    """Maya ライトのローカル -Z を (dx,dy,dz) へ向ける (rx, ry, 0) を degrees で返す。

    VmdConverter._convert_light_animation と同じ式。
    """
    length = math.sqrt(dx * dx + dy * dy + dz * dz)
    if length < 1e-10:
        return (0.0, 0.0, 0.0)
    dx, dy, dz = dx / length, dy / length, dz / length
    rx = math.asin(max(-1.0, min(1.0, dy)))
    cos_rx = math.cos(rx)
    ry = math.atan2(-dx / cos_rx, -dz / cos_rx) if abs(cos_rx) > 1e-10 else 0.0
    return (math.degrees(rx), math.degrees(ry), 0.0)


def find_mmd_light() -> Optional[str]:
    """Return the transform of the scene's MMD light, or None when there is none."""
    existing = cmds.ls(f"*.{ATTR_MMD_LIGHT}", objectsOnly=True, long=True) or []
    root_lights = [
        node
        for node in existing
        if node.rsplit("|", 1)[-1] == DEFAULT_LIGHT_NAME
    ]
    if root_lights:
        return root_lights[0]
    return existing[0] if existing else None


def ensure_mmd_light_shadow_attrs(light_transform: str) -> str:
    """Ensure the existing tagged light exposes VMD self-shadow channels."""
    if not light_transform or not cmds.objExists(light_transform):
        return light_transform

    if not cmds.attributeQuery(MMD_SELF_SHADOW_MODE_ATTR, node=light_transform, exists=True):
        cmds.addAttr(
            light_transform,
            longName=MMD_SELF_SHADOW_MODE_ATTR,
            attributeType="enum",
            enumName=_MMD_SELF_SHADOW_MODE_ENUM,
            defaultValue=1,
            keyable=True,
        )

    distance_plug = f"{light_transform}.{MMD_SELF_SHADOW_DISTANCE_ATTR}"
    if not cmds.attributeQuery(MMD_SELF_SHADOW_DISTANCE_ATTR, node=light_transform, exists=True):
        cmds.addAttr(
            light_transform,
            longName=MMD_SELF_SHADOW_DISTANCE_ATTR,
            attributeType="double",
            keyable=True,
        )
        cmds.setAttr(distance_plug, 0.0)

    return light_transform


def _add_arrow_shape(parent: str, length: float = 8.0) -> None:
    """-Z を指す矢印カーブを作り、シェイプを *parent* 配下へ移す。"""
    h = length
    head = length * 0.22
    pts = [
        (0, 0, 0), (0, 0, -h),
        (head, 0, -h + head), (0, 0, -h), (-head, 0, -h + head),
        (0, 0, -h), (0, head, -h + head), (0, 0, -h), (0, -head, -h + head),
    ]
    crv = cmds.curve(degree=1, point=pts, name=f"{DEFAULT_LIGHT_NAME}_dir")
    shape = cmds.listRelatives(crv, shapes=True)[0]
    cmds.parent(shape, parent, shape=True, relative=True)
    cmds.delete(crv)


def get_or_create_mmd_light() -> str:
    """Return the transform of the scene's MMD light, which is created if there is none.

    Its attributes hold what a VMD can animate: ``mmd_light_color``, ``mmd_self_shadow_mode``
    (0 is off) and ``mmd_self_shadow_distance``.
    """
    existing = find_mmd_light()
    if existing:
        ensure_mmd_light_shadow_attrs(existing)
        logger.debug("Reusing existing MMD light controller: %s", existing)
        return existing

    with undo_chunk_or_revert(cmds, "Create MMD Light"), NamespaceUtils.root_namespace_context():
        # 操作ハンドルとなるヌル。
        ctrl = cmds.group(empty=True, name=DEFAULT_LIGHT_NAME)

        # directionalLight を作り、シェイプをコントローラ配下へ再ペアレント。
        light_shape = cmds.directionalLight()
        tmp_transform = cmds.listRelatives(light_shape, parent=True)[0]
        light_shape = cmds.parent(light_shape, ctrl, shape=True, relative=True)[0]
        cmds.delete(tmp_transform)

        # 方向を示す矢印 draw。
        _add_arrow_shape(ctrl)

        # MMD パラメータ / タグ。
        cmds.addAttr(ctrl, longName=ATTR_MMD_LIGHT, attributeType="bool")
        cmds.setAttr(f"{ctrl}.{ATTR_MMD_LIGHT}", True)
        cmds.addAttr(ctrl, longName="mmd_light_color", usedAsColor=True, attributeType="float3")
        cmds.addAttr(ctrl, longName="mmd_light_colorR", attributeType="float", parent="mmd_light_color")
        cmds.addAttr(ctrl, longName="mmd_light_colorG", attributeType="float", parent="mmd_light_color")
        cmds.addAttr(ctrl, longName="mmd_light_colorB", attributeType="float", parent="mmd_light_color")
        cmds.setAttr(
            f"{ctrl}.mmd_light_color",
            _MMD_DEFAULT_LIGHT_COLOR,
            _MMD_DEFAULT_LIGHT_COLOR,
            _MMD_DEFAULT_LIGHT_COLOR,
            type="float3",
        )
        ensure_mmd_light_shadow_attrs(ctrl)
        try:
            cmds.connectAttr(f"{ctrl}.mmd_light_color", f"{light_shape}.color", force=True)
        except Exception:
            logger.debug("Failed to connect mmd_light_color", exc_info=True)

        # MMD 既定方向へ向ける（進行方向を Maya 空間 (-x, y, -z) に変換して -Z を合わせる）。
        rx, ry, rz = _direction_to_euler(
            -_MMD_DEFAULT_DIRECTION[0], _MMD_DEFAULT_DIRECTION[1], -_MMD_DEFAULT_DIRECTION[2]
        )
        cmds.setAttr(f"{ctrl}.rotateX", rx)
        cmds.setAttr(f"{ctrl}.rotateY", ry)
        cmds.setAttr(f"{ctrl}.rotateZ", rz)
        # 平行光源なので位置はシェーディングに無関係。掴みやすいようモデル上方へ。
        cmds.setAttr(f"{ctrl}.translateY", 30.0)

    logger.info("Created MMD light controller: %s (rx=%.1f, ry=%.1f)", ctrl, rx, ry)
    matches = cmds.ls(ctrl, long=True) or []
    return matches[0] if matches else ctrl


def set_mmd_light_direction(direction: Sequence[float], color: Optional[Sequence[float]] = None) -> str:
    """Point the scene's MMD light and return its transform. The light is created if there is none. No key is set.

    ``direction`` is the way the light travels, as a vector in Maya world space. ``color`` is RGB from 0 to 1.
    To animate the light, key ``rotate`` and ``mmd_light_color`` of the transform.
    """
    # Read every value first, so that a bad one leaves the scene as it was.
    x, y, z = (float(value) for value in direction)
    rgb = None if color is None else tuple(float(value) for value in color)
    if rgb is not None and len(rgb) != 3:
        raise ValueError("color needs three numbers")
    rx, ry, rz = _direction_to_euler(x, y, z)
    # Connected shaders cannot be set directly; they follow the rotation of this transform.
    with undo_chunk_or_revert(cmds, "Set MMD Light"):
        ctrl = get_or_create_mmd_light()
        cmds.setAttr(f"{ctrl}.rotateX", rx)
        cmds.setAttr(f"{ctrl}.rotateY", ry)
        cmds.setAttr(f"{ctrl}.rotateZ", rz)
        if rgb is not None:
            cmds.setAttr(f"{ctrl}.mmd_light_color", *rgb, type="float3")
    return ctrl


def _get_or_create_light_direction_node(ctrl: str) -> str:
    """*ctrl* のワールド -Z 方向を出力する vectorProduct を get-or-create する。

    directionalLight はローカル -Z へ照射する。シェーダーの ``MMDLightDirection``
    は「光が進む向き」（= ライトのワールド -Z）を期待し、内部で
    ``lightDir = -normalize(MMDLightDirection)`` として面→光ベクトルに直す。
    そこで ``vectorProduct`` の Vector Matrix Product で ``(0,0,-1)`` を
    ``ctrl.worldMatrix`` で変換し、ワールド -Z を得る。ヌルを回すと出力が
    ライブに変わるので、結線するだけでコントローラがライト方向を駆動できる。
    """
    node_name = f"{DEFAULT_LIGHT_NAME}_dirVP"
    # 既に ctrl.worldMatrix を入力に持つ vectorProduct があれば再利用。
    existing = (
        cmds.listConnections(f"{ctrl}.worldMatrix[0]", type="vectorProduct", source=False, destination=True)
        or []
    )
    if existing:
        return existing[0]

    with NamespaceUtils.root_namespace_context():
        vp = cmds.createNode("vectorProduct", name=node_name)
    # operation 3 = Vector Matrix Product（平行移動を無視＝方向ベクトル用）。
    # 4 の Point Matrix Product だとヌルの translate が方向に足し込まれてしまう。
    cmds.setAttr(f"{vp}.operation", 3)
    cmds.setAttr(f"{vp}.normalizeOutput", 1)
    cmds.setAttr(f"{vp}.input1", 0.0, 0.0, -1.0, type="double3")
    cmds.connectAttr(f"{ctrl}.worldMatrix[0]", f"{vp}.matrix", force=True)
    return vp


def wire_mmd_shaders_to_mmd_light(shaders, ctrl: str = None) -> int:
    """各 dx11Shader / GLSLShader をMMDライトへ結線し、結線数を返す。

    シェーダーは Maya のシーンライト自動バインド（DIRECTION/LIGHTCOLOR）を
    使わず、``MMDLightDirection`` / ``MMDLightColor`` uniform のみを光源として
    参照する。これらをコントローラから**明示結線**することで、ビューポートの
    ライトモード（Use Default/All Lights）に依存せずコントローラが効く。

    GUI のhardware shaderはeffect評価後にuniform属性を生成するため、本関数は
    refresh / uniform sync の後に呼ぶこと。
    """
    if not shaders:
        return 0
    if ctrl is None:
        ctrl = find_mmd_light()
    if not ctrl or not cmds.objExists(ctrl):
        logger.debug("No MMD light found; skipping wiring")
        return 0

    try:
        vp = _get_or_create_light_direction_node(ctrl)
    except Exception:
        logger.debug("Failed to create light direction node", exc_info=True)
        return 0

    wired = 0
    for shader in shaders:
        if not shader or not cmds.objExists(shader):
            continue
        shader_type = cmds.nodeType(shader)
        if shader_type == "dx11Shader":
            direction_attr, color_attr = "MMDLightDirection", "MMDLightColor"
        elif shader_type == "GLSLShader":
            direction_attr, color_attr = "MmdControllerLightVector", "MmdControllerLightRgb"
        else:
            continue
        try:
            shader_wired = False
            if cmds.attributeQuery(direction_attr, node=shader, exists=True):
                cmds.connectAttr(f"{vp}.output", f"{shader}.{direction_attr}", force=True)
                shader_wired = True
            if cmds.attributeQuery(color_attr, node=shader, exists=True):
                cmds.connectAttr(f"{ctrl}.mmd_light_color", f"{shader}.{color_attr}", force=True)
                shader_wired = True
            if shader_wired:
                wired += 1
        except Exception:
            logger.debug("Failed to wire light: %s", shader, exc_info=True)

    if wired:
        logger.info("Wired MMD light to %d hardware shader nodes", wired)
    return wired


def wire_dx11_shaders_to_mmd_light(shaders, ctrl: str = None) -> int:
    """Backward-compatible alias for the shared hardware-shader light binder."""
    return wire_mmd_shaders_to_mmd_light(shaders, ctrl)
