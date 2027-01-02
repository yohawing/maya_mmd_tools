"""VPDデータをMayaのポーズに変換するモジュール"""

import math
from typing import Any, Dict, List, Optional, Sequence

import maya.cmds as cmds
import maya.api.OpenMaya as om

from mmd_tools.core.logger import get_logger
from mmd_tools.core.constants import ATTR_MMD_BONE_NAME
from mmd_tools.core.coordinate_transform import mmd_point_to_maya
from mmd_tools.core.maya_distance import plug_distance_scale, ui_distance_scale
from mmd_tools.core.vpd_data.bone_pose import BonePose
from mmd_tools.converters.vmd_import_state import resolve_bind_translate
from mmd_tools.converters.vmd_scene_collector import _build_rotation_export_context
from mmd_tools.converters.vpd_scene_collector import resolve_vpd_input_plugs
from mmd_tools.scene import SceneModels

logger = get_logger(__name__)

_POSE_LAYER = "VPD_Pose"


def _has_motion(input_plugs) -> bool:
    """ポーズ用レイヤー以外に、値の変わるカーブがあるかを返す。"""
    plugs = [plug for channel_plugs in input_plugs.values() for plug in channel_plugs]
    if not plugs:
        return False
    curves = set(cmds.keyframe(plugs, query=True, name=True) or [])
    curves.update(cmds.listConnections(plugs, source=True, destination=False, type="animCurve") or [])
    if cmds.objExists(_POSE_LAYER):
        curves.difference_update(cmds.animLayer(_POSE_LAYER, query=True, animCurves=True) or [])
    return any(len(set(cmds.keyframe(curve, query=True, valueChange=True) or [])) > 1 for curve in curves)


def _key_only_this_frame(plugs: Sequence[str], time: float, layer: str) -> None:
    """現在値のキーをレイヤーに打ち、前後のフレームではレイヤーの値を変えない。"""
    neighbours = (time - 1, time + 1)
    layer_curves = [cmds.animLayer(layer, query=True, findCurveForPlug=plug) for plug in plugs]
    kept = [
        [cmds.keyframe(curve[0], query=True, eval=True, time=(t,))[0] for t in neighbours] if curve else (0.0, 0.0)
        for curve in layer_curves
    ]
    # Key every axis first: a guard key re-evaluates the node and drops axis values that have no key yet.
    for plug in plugs:
        cmds.setKeyframe(plug, time=time, animLayer=layer)
    for plug, values in zip(plugs, kept):
        curve = cmds.animLayer(layer, query=True, findCurveForPlug=plug)[0]
        for neighbour, value in zip(neighbours, values):
            cmds.setKeyframe(curve, time=neighbour, value=value)
            cmds.keyTangent(curve, time=(neighbour,), inTangentType="linear", outTangentType="linear")


class VpdConverter:
    """VPDデータをMayaポーズに変換するクラス

    VPDファイルのボーンポーズデータをMayaのジョイントに適用します。
    座標系変換とボーン名のマッピングを行います。
    """

    def __init__(self) -> None:
        """VpdConverterの初期化"""
        self.bone_name_mapping: Dict[str, str] = {}  # MMDボーン名 -> Mayaジョイント名のマッピング
        self.use_animation_layers: bool = True  # アニメーションレイヤーの使用フラグ
        self.anim_layer: Optional[str] = None  # 現在のアニメーションレイヤー名
        self.motion_scale: float = 1.0  # 移動量に掛ける、モデルの読み込み時の倍率
        self.has_motion: bool = False  # 読む前のモデルに、ポーズ以外の動きがあるか

    def convert(self, vpd_data: Any, model_root: str, *, create_keyframe: bool = True) -> int:
        """VPDデータをモデルに適用し、適用できたボーンの数を返す。

        Args:
            vpd_data (VpdData): VPDデータ
            model_root (str): 対象モデルの root transform
            create_keyframe (bool): 現在のフレームにキーを打つか
        """
        logger.info("Starting VPD pose conversion")

        joints = cmds.listRelatives(model_root, allDescendents=True, type="joint", fullPath=True) or []
        if not joints:
            logger.warning("Target joint not found")
            return 0
        self._build_name_mappings(joints)
        self.motion_scale = SceneModels().get_motion_scale(model_root)
        try:
            self._rotation_export_context = _build_rotation_export_context(joints)
        except Exception as exc:
            raise ValueError(f"VPD rotation context could not be built: {exc}") from exc
        self._input_plugs = resolve_vpd_input_plugs(joints, model_root)
        self._validate_pose_conversions(vpd_data.bone_poses, joints)
        self.has_motion = create_keyframe and _has_motion(self._input_plugs)

        current_frame = cmds.currentTime(query=True)

        # アニメーションレイヤーの作成または選択
        if self.use_animation_layers and create_keyframe:
            self._setup_animation_layer(_POSE_LAYER)

        # ボーンポーズを適用
        applied_count = 0

        for bone_pose in vpd_data.bone_poses:
            joint = self._apply_bone_pose(bone_pose, joints, create_keyframe, current_frame)
            if joint:
                applied_count += 1

        logger.info(f"VPD pose conversion completed: applied {applied_count}/{len(vpd_data.bone_poses)} bones")

        return applied_count

    def _build_name_mappings(self, joints: Sequence[str]) -> None:
        """PMX/PMDのボーン名からジョイントへの対応を作る。"""
        logger.debug("Building bone name mapping")
        self.bone_name_mapping = {}

        # CustomAttributesから元のボーン名を取得
        for joint in joints:
            # PMX/PMDボーン名属性をチェック
            if cmds.attributeQuery(ATTR_MMD_BONE_NAME, node=joint, exists=True):
                original_name = cmds.getAttr(f"{joint}.{ATTR_MMD_BONE_NAME}")
                if original_name:
                    self.bone_name_mapping[original_name] = joint
                    logger.debug(f"Bone mapping: {original_name} -> {joint}")

        logger.debug(f"Built {len(self.bone_name_mapping)} bone mappings")

    def _find_maya_joint(self, mmd_bone_name: str, joints: Sequence[str]) -> Optional[str]:
        """MMDボーン名に対応するMayaジョイントを探す

        Args:
            mmd_bone_name (str): MMDのボーン名
            joints (list): 検索対象のジョイントリスト

        Returns:
            str: 見つかったジョイント名、見つからない場合はNone
        """
        # CustomAttributesベースのマッピングから探す
        if mmd_bone_name in self.bone_name_mapping:
            return self.bone_name_mapping[mmd_bone_name]

        # 完全一致を試す（ジョイント名がそのままMMDボーン名と一致する場合）
        for joint in joints:
            joint_leaf = joint.rsplit("|", 1)[-1]
            joint_name = joint_leaf.split(":")[-1] if ":" in joint_leaf else joint_leaf
            if joint_name == mmd_bone_name:
                return joint

        return None

    def _apply_bone_pose(
        self,
        bone_pose: BonePose,
        joints: Sequence[str],
        create_keyframe: bool = True,
        frame_time: Optional[float] = None,
    ) -> Optional[str]:
        """単一のボーンポーズを適用

        Args:
            bone_pose (BonePose): ボーンポーズデータ
            joints (list): ジョイントのリスト
            create_keyframe (bool): キーフレームを作成するか
            frame_time (float): キーフレームを設定する時間

        Returns:
            str: 適用したジョイント名、失敗した場合はNone
        """
        # 対応するMayaジョイントを探す
        maya_joint = self._find_maya_joint(bone_pose.bone_name, joints)

        if not maya_joint:
            logger.debug(f"No joint found for bone '{bone_pose.bone_name}'")
            return None

        try:
            layer = self.anim_layer if create_keyframe and self.use_animation_layers else None
            plugs = self._input_plugs[maya_joint]

            # VPD position is a bind-relative motion delta, matching VMD.
            position_delta = self._convert_position_mmd_to_maya(bone_pose.position)
            bind_position = resolve_bind_translate(maya_joint)
            unit_scale = ui_distance_scale()
            position = [
                (float(bind) * unit_scale + float(delta)) / plug_distance_scale(plug)
                for bind, delta, plug in zip(bind_position, position_delta, plugs)
            ]
            rotation = self._convert_quaternion_to_joint_rotate(maya_joint, bone_pose.quaternion)
            time = frame_time if frame_time is not None else cmds.currentTime(query=True)
            for channel_plugs, values in ((plugs[:3], position), (plugs[3:], rotation)):
                if all(
                    abs(float(cmds.getAttr(plug)) - value) <= 1.0e-5
                    for plug, value in zip(channel_plugs, values)
                ):
                    continue
                if not all(cmds.getAttr(plug, settable=True) for plug in channel_plugs):
                    raise RuntimeError(f"{channel_plugs[0]} is locked or driven by another node")
                if layer:
                    cmds.animLayer(layer, edit=True, attribute=channel_plugs)
                for plug, value in zip(channel_plugs, values):
                    cmds.setAttr(plug, value)
                if layer and self.has_motion:
                    _key_only_this_frame(channel_plugs, time, layer)
                elif create_keyframe:
                    for plug in channel_plugs:
                        cmds.setKeyframe(plug, time=time, **({"animLayer": layer} if layer else {}))

            logger.debug(f"Applying bone '{bone_pose.bone_name}' to '{maya_joint}'")
            return maya_joint

        except Exception as e:
            logger.warning(f"Failed to apply bone '{bone_pose.bone_name}': {e}")
            return None

    def _convert_position_mmd_to_maya(self, position: Sequence[float]) -> List[float]:
        """MMDの位置座標をMayaの座標系に変換

        Args:
            position (list): MMDの位置 [x, y, z]

        Returns:
            list: Mayaの位置 [x, y, z]
        """
        return list(mmd_point_to_maya(position, self.motion_scale))

    def _convert_quaternion_to_joint_rotate(
        self, joint: str, quaternion: Sequence[float]
    ) -> List[float]:
        """Invert the bind/JO/rotateOrder-aware VMD/VPD export transform."""

        if len(quaternion) != 4:
            raise ValueError("VPD quaternion must contain XYZW")
        values = [float(value) for value in quaternion]
        if not all(math.isfinite(value) for value in values):
            raise ValueError("VPD quaternion must contain finite values")
        context = getattr(self, "_rotation_export_context", {}).get(joint)
        if context is None:
            raise ValueError(f"VPD rotation context is unavailable: {joint}")
        order = int(context["rotateOrder"])
        if not 0 <= order <= 5:
            raise ValueError(f"VPD target rotateOrder is invalid: {joint}: {order}")
        qx, qy, qz, qw = values
        motion = om.MQuaternion(-qx, -qy, qz, qw)
        total = (
            context["bindCorrection"]
            * motion
            * context["parentCorrection"]
        )
        rotate = total * context["jointOrient"].inverse()
        euler = rotate.asEulerRotation()
        order_map = (
            om.MEulerRotation.kXYZ,
            om.MEulerRotation.kYZX,
            om.MEulerRotation.kZXY,
            om.MEulerRotation.kXZY,
            om.MEulerRotation.kYXZ,
            om.MEulerRotation.kZYX,
        )
        euler.reorderIt(order_map[order])
        reference = om.MEulerRotation(
            *(
                math.radians(float(cmds.getAttr(plug)))
                for plug in self._input_plugs[joint][3:]
            ),
            order_map[order],
        )
        euler = euler.closestSolution(reference)
        return [math.degrees(euler.x), math.degrees(euler.y), math.degrees(euler.z)]

    def _validate_pose_conversions(
        self,
        bone_poses: Sequence[BonePose],
        joints: Sequence[str],
    ) -> None:
        """Validate every mapped pose conversion before the first scene write."""

        for bone_pose in bone_poses:
            joint = self._find_maya_joint(bone_pose.bone_name, joints)
            if joint is None:
                continue
            position = [float(value) for value in bone_pose.position]
            if len(position) != 3 or not all(math.isfinite(value) for value in position):
                raise ValueError(
                    f"VPD position must contain three finite values: {bone_pose.bone_name}"
                )
            self._convert_quaternion_to_joint_rotate(joint, bone_pose.quaternion)

    def _setup_animation_layer(self, layer_name: str) -> None:
        """アニメーションレイヤーを作成または選択

        Args:
            layer_name (str): レイヤー名
        """
        # 既存のレイヤーを確認
        existing_layers = cmds.ls(type="animLayer")

        if layer_name in existing_layers:
            # 既存のレイヤーを使用
            self.anim_layer = layer_name
            logger.debug(f"Using existing animation layer: {layer_name}")
        else:
            # 新しいレイヤーを作成
            self.anim_layer = cmds.animLayer(layer_name, override=False, weight=1.0)
            logger.debug(f"Created new animation layer: {layer_name}")
