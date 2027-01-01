import struct
from typing import Tuple


class PmxFace:
    """One triangle of a PMX model, as three vertex indices."""

    def __init__(self, vertex_index_size=2):
        # デフォルト値を設定（vertex_index_size=2 (unsigned short)）
        self.vertex_index_size = vertex_index_size
        self.indices: Tuple[int, int, int] = (0, 0, 0)

    def parse(self, f):
        """
        ファイルハンドルからPMX面データを解析し、自身の属性に格納する。

        Args:
            f (file): バイナリ読み込みモードで開かれたファイルハンドル。
        """
        if self.vertex_index_size == 1:
            self.indices = struct.unpack("<BBB", f.read(3))
        elif self.vertex_index_size == 2:
            self.indices = struct.unpack("<HHH", f.read(6))
        elif self.vertex_index_size == 4:
            self.indices = struct.unpack("<III", f.read(12))
        else:
            raise ValueError(f"Unsupported vertex index size: {self.vertex_index_size}")

    def write(self, f):
        """
        PMX面データをファイルハンドルに書き込む。

        Args:
            f (file): バイナリ書き込みモードで開かれたファイルハンドル。
        """
        if self.vertex_index_size == 1:
            f.write(struct.pack("<BBB", *self.indices))
        elif self.vertex_index_size == 2:
            f.write(struct.pack("<HHH", *self.indices))
        elif self.vertex_index_size == 4:
            f.write(struct.pack("<III", *self.indices))
        else:
            raise ValueError(f"Unsupported vertex index size: {self.vertex_index_size}")
