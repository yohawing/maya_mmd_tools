import struct
from typing import Tuple

from mmd_tools.core import utils


DEFAULT_BONE_INTERPOLATION = b"\x14" * 64
# Keep position and rotation separate so each vector must have the right length.
_BONE_POSITION = struct.Struct("<15sI3f")
_ROTATION = struct.Struct("<4f")


class VmdBoneFrame:
    """One bone key of a VMD motion.

    ``rotation`` is an x, y, z, w quaternion. ``interpolation`` holds the 64 bytes of the Bezier curves.
    """

    def __init__(self):
        # ボーン名は15文字までの文字列で表現され、VMDファイル内のボーンを識別する。
        self.bone_name: str = ""
        # フレーム番号は整数で表現され、VMDファイル内のフレームの順序を示す。
        self.frame_number: int = 0
        # 位置は3次元座標で表現される。形式は (x, y, z)
        self.position: Tuple[float, float, float] = (0.0, 0.0, 0.0)
        # 回転はクォータニオンで表現される。形式は (x, y, z, w)
        self.rotation: Tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)  # Quaternion
        # 補間データ 	キーフレーム間のモーションを算出するためのパラメタ
        # 補間パラメータは4点のベジェ曲線(0,0),(x1,y1),(x2,y2),(127,127)で
        # 表している．各軸のパラメータを
        # X軸の補間パラメータ　(X_x1,X_y1),(X_x2,X_y2)
        # Y軸の補間パラメータ　(Y_x1,Y_y1),(Y_x2,Y_y2)
        # Z軸の補間パラメータ　(Z_x1,Z_y1),(Z_x2,Z_y2)
        # 回転の補間パラメータ (R_x1,R_y1),(R_x2,R_y2)
        # とした時、補間パラメータは以下の通り.
        # X_x1,Y_x1,Z_x1,R_x1,X_y1,Y_y1,Z_y1,R_y1,
        # X_x2,Y_x2,Z_x2,R_x2,X_y2,Y_y2,Z_y2,R_y2,
        # Y_x1,Z_x1,R_x1,X_y1,Y_y1,Z_y1,R_y1,X_x2,
        # Y_x2,Z_x2,R_x2,X_y2,Y_y2,Z_y2,R_y2, 01,
        # Z_x1,R_x1,X_y1,Y_y1,Z_y1,R_y1,X_x2,Y_x2,
        # Z_x2,R_x2,X_y2,Y_y2,Z_y2,R_y2, 01, 00,
        # R_x1,X_y1,Y_y1,Z_y1,R_y1,X_x2,Y_x2,Z_x2,
        # R_x2,X_y2,Y_y2,Z_y2,R_y2, 01, 00, 00
        self.interpolation: bytes = DEFAULT_BONE_INTERPOLATION

    @classmethod
    def size(cls):
        # ボーン名(15) + フレーム番号(4) + 位置(12) + 回転(16) + 補間データ(64)　合計 111
        return 15 + 4 + 12 + 16 + 64

    def parse(self, data, decode_name=None):
        """
        バイトデータからVMDボーンフレームデータを解析し、自身の属性に格納する。

        Args:
            data (bytes): ボーンフレームデータ。
        """
        self.bone_name = (decode_name or utils.decodePMDString)(data[:15])
        self.frame_number = struct.unpack_from("<I", data, 15)[0]
        self.position = struct.unpack_from("<fff", data, 19)
        self.rotation = struct.unpack_from("<ffff", data, 31)
        self.interpolation = data[47:111]

    def write(self, encode_name=None):
        """
        VMDボーンフレームデータをバイトデータに変換する。

        Returns:
            bytes: ボーンフレームのバイナリデータ。
        """
        name = (encode_name or utils.encodePMDString)(self.bone_name, 15)
        data = _BONE_POSITION.pack(name, self.frame_number, *self.position)
        data += _ROTATION.pack(*self.rotation)
        return data + (self.interpolation if len(self.interpolation) == 64 else DEFAULT_BONE_INTERPOLATION)
