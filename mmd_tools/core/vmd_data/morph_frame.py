import struct

from mmd_tools.core import utils


_MORPH = struct.Struct("<15sIf")


class VmdMorphFrame:
    """One morph key of a VMD motion."""

    def __init__(self):
        self.morph_name: str = ""
        self.frame_number: int = 0
        self.value: float = 0.0

    @classmethod
    def size(cls):
        # モーフ名(15) + フレーム番号(4) + モーフ値(4)　合計 23
        return 15 + 4 + 4

    def parse(self, data, decode_name=None):
        """
        バイトデータからVMDモーフフレームデータを解析し、自身の属性に格納する。

        Args:
            data (bytes): モーフフレームデータ。
        """
        self.morph_name = (decode_name or utils.decodePMDString)(data[:15])
        self.frame_number = struct.unpack_from("<I", data, 15)[0]
        self.value = struct.unpack_from("<f", data, 19)[0]

    def write(self, encode_name=None):
        """
        VMDモーフフレームデータをバイトデータに変換する。

        Returns:
            bytes: モーフフレームのバイナリデータ。
        """
        name = (encode_name or utils.encodePMDString)(self.morph_name, 15)
        return _MORPH.pack(name, self.frame_number, self.value)
