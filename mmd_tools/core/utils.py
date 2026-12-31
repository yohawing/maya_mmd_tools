# Utility関数

import struct
from collections.abc import Mapping
from typing import Any, Dict, List, Tuple

from mmd_tools.core.pmx_data.header import PmxEncoding


def copy_diagnostics(value: Any) -> Any:
    """Return a detached copy of nested diagnostics: mappings get str keys, tuples become lists."""

    if isinstance(value, Mapping):
        return {str(key): copy_diagnostics(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [copy_diagnostics(item) for item in value]
    return value


def unique_json_object(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
    """Build a JSON object from pairs, rejecting duplicate field names."""
    value: Dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"duplicate JSON field {key!r}")
        value[key] = item
    return value


def _is_pmx_utf16le_encoding(encoding) -> bool:
    """Return whether a PMX encoding value represents UTF-16LE."""
    if isinstance(encoding, str):
        return encoding.lower().replace("_", "-") in {"utf-16-le", "utf16-le", "utf-16le", "utf16le"}
    return encoding == PmxEncoding.UTF16LE or encoding == int(PmxEncoding.UTF16LE)


def parsePMXString(f, encoding=0):
    """PMX形式の文字列をファイルから読み込み、通常の文字列に変換します。

    Args:
        f: バイナリ読み込みモードで開かれたファイルハンドル
        encoding (int): 文字エンコーディング（0: UTF-16LE, 1: UTF-8）

    Returns:
        str: 読み込まれた文字列

    """
    (length,) = struct.unpack("<i", f.read(4))
    if length == 0:
        return ""
    (buf,) = struct.unpack("<%ds" % length, f.read(length))
    return buf.decode("utf-16-le" if _is_pmx_utf16le_encoding(encoding) else "utf-8", errors="replace")


def decodePMDString(byteString):
    """PMD形式のバイト文字列を通常の文字列に変換します。

    Args:
        byteString (bytes): デコードするバイト列

    Returns:
        str: デコードされた文字列
    """
    if not byteString:
        return ""
    return decodeCp932String(byteString)


def decodeCp932String(byteString):
    """
    CP932形式のバイト文字列を通常の文字列に変換します。

    Args:
        byteString (bytes): デコードするバイト列
    Returns:
        str: デコードされた文字列
    """
    try:
        null_index = byteString.index(b"\x00")
        byteString = byteString[:null_index]
    except ValueError:
        # ヌル文字が見つからない場合は、文字列全体を使用します
        pass
    return byteString.decode("cp932", errors="replace")


def encodeCp932String(string):
    """通常の文字列をCP932形式のバイト文字列に変換します。

    Args:
        string (str): エンコードする文字列

    Returns:
        bytes: CP932形式のバイト列
    """
    try:
        return string.encode("cp932")
    except UnicodeEncodeError:
        return b"\x00" + string.encode("cp932", errors="replace")[1:]


def encodePMDString(string, length):
    """
    文字列をPMD形式（固定長Shift-JIS）にエンコードします。

    Args:
        string (str): エンコードする文字列
        length (int): 固定長バイト数

    Returns:
        bytes: 固定長のバイト列
    """
    if not string:
        return b"\x00" * length

    encoded = encodeCp932String(string)
    if len(encoded) <= length:
        # 固定長にちょうど収まる文字列は終端を削らず、そのまま保持する。
        return encoded + b"\x00" * (length - len(encoded))

    # CP932 の 2-byte 文字の途中で切ると、読み戻し時に replacement
    # character が入り、VMD の track 名が変化する。最大長まで取り、
    # decode できる文字境界まで戻してから null padding する。
    truncated = encoded[:length]
    while truncated:
        try:
            truncated.decode("cp932")
        except UnicodeDecodeError:
            truncated = truncated[:-1]
        else:
            break
    return truncated + b"\x00" * (length - len(truncated))


def get_pmx_encoding_string(encoding_flag: PmxEncoding) -> str:
    """
    PMXのエンコーディングフラグ（0または1）を文字列に変換

    Args:
        encoding_flag (int): 0=UTF-16LE, 1=UTF-8

    Returns:
        str: エンコーディング文字列
    """
    return "utf-16-le" if _is_pmx_utf16le_encoding(encoding_flag) else "utf-8"


def choose_index_size(count: int) -> int:
    """Return the unsigned PMX vertex index byte size for an element count."""
    if count <= 0xFF:
        return 1
    if count <= 0xFFFF:
        return 2
    return 4


def choose_reference_index_size(count: int) -> int:
    """Return the signed PMX reference index byte size for an element count."""
    if count <= 0x7F:
        return 1
    if count <= 0x7FFF:
        return 2
    return 4


def fan_triangulate(polygon_indices: list) -> list:
    """Convert a polygon index list to triangle indices using fan triangulation."""
    if len(polygon_indices) < 3:
        raise ValueError(f"Polygon must have at least 3 vertices, got {len(polygon_indices)}")
    triangles = []
    for i in range(1, len(polygon_indices) - 1):
        triangles.append([polygon_indices[0], polygon_indices[i], polygon_indices[i + 1]])
    return triangles


def encodePMXString(string, encoding=PmxEncoding.UTF16LE):
    """
    文字列をPMX形式（長さプレフィックス付き）にエンコードします。

    Args:
        string (str): エンコードする文字列
        encoding (str): 文字エンコーディング

    Returns:
        bytes: 長さプレフィックス付きのバイト列
    """
    if not string:
        return struct.pack("<i", 0)
    if _is_pmx_utf16le_encoding(encoding):
        encoded = string.encode("utf-16-le")
    else:
        encoded = string.encode("utf-8")
    return struct.pack("<i", len(encoded)) + encoded


# Unicode文字列変換API（シンプルインターフェース）
def convert_utf8_to_ascii(text):
    """
    Unicode文字列（日本語・中国語等）をMaya互換ASCII文字列に変換

    Args:
        text (str): 変換対象の文字列

    Returns:
        str: Maya互換ASCII文字列

    Examples:
        >>> convert_unicode_to_maya_safe("ボーン")
        'bone'
        >>> convert_unicode_to_maya_safe("骨骼")
        'bone'
        >>> convert_unicode_to_maya_safe("左足IK")
        'utfb64_5bem6Laz...'
    """
    from .unicode_converter import get_converter

    return get_converter().convert(text)


def convert_utf8_to_ascii_batch(names):
    """
    複数のUnicode文字列を一括でMaya互換文字列に変換
    重複しない名前を保証します

    Args:
        names (list): 変換対象文字列のリスト

    Returns:
        dict: 元の文字列 -> 変換後文字列のマッピング

    Examples:
        >>> convert_utf8_to_ascii_batch(["ボーン", "骨骼", "材質01"])
        {'ボーン': 'bone', '骨骼': 'bone_1', '材質01': 'material_01'}
    """
    from .unicode_converter import get_converter

    return get_converter().batch_convert(names)


def get_encoding_type(text):
    """
    文字列のエンコード方式を判定

    Args:
        text (str): 判定対象文字列

    Returns:
        str: エンコード方式 ('base64', 'dictionary', 'original')

    Examples:
        >>> get_encoding_type("bone")
        'dictionary'
        >>> get_encoding_type("utfb64_...")
        'base64'
    """
    from .unicode_converter import get_converter

    return get_converter().get_encoding_type(text)


def is_unicode_converted_name(text):
    """
    文字列がUnicodeから変換されたものかチェック

    Args:
        text (str): チェック対象文字列

    Returns:
        bool: Unicodeから変換された場合True
    """
    from .unicode_converter import get_converter

    converter = get_converter()
    return converter.is_converted_base64(text) or converter.is_dictionary_converted(text)


def add_dictionary_entry(unicode_text: str, ascii_text: str):
    """
    辞書エントリを追加します（メモリ内のみ）

    Args:
        unicode_text: Unicode文字列
        ascii_text: ASCII対訳
    """
    from .unicode_converter import get_converter

    converter = get_converter()
    converter.add_dictionary_entry(unicode_text, ascii_text)


def get_dictionary_info():
    """
    辞書情報を取得します

    Returns:
        Dict: 辞書情報
    """
    from .unicode_converter import get_converter

    converter = get_converter()
    return converter.get_dictionary_info()


def reload_dictionary(dictionary_path: str = None):
    """
    辞書ファイルを再読み込みします

    Args:
        dictionary_path: 辞書ファイルのパス
    """
    from .unicode_converter import get_converter

    converter = get_converter()
    converter.reload_dictionary(dictionary_path)


# ベクトル演算関数
def subtract_vectors(v1: List[float], v2: List[float]) -> List[float]:
    """
    ベクトルの減算を行います（v1 - v2）

    Args:
        v1: ベクトル1 [x, y, z]
        v2: ベクトル2 [x, y, z]

    Returns:
        結果ベクトル [x, y, z]
    """
    return [v1[0] - v2[0], v1[1] - v2[1], v1[2] - v2[2]]


def vector_length(v: List[float]) -> float:
    """
    ベクトルの長さを計算します

    Args:
        v: ベクトル [x, y, z]

    Returns:
        ベクトルの長さ
    """
    import math

    return math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])


def create_bone_joint_mapping(bones, maya_joints, format_type):
    """
    ボーン名とMayaジョイント名のマッピングを作成する。

    Args:
        bones: MMDボーンデータのリスト
        maya_joints: Mayaジョイント名のリスト
        format_type: "pmx" または "pmd"

    Returns:
        dict: ボーン名からMayaジョイント名へのマッピング
    """
    mapping = {}

    for i, (bone, joint_name) in enumerate(zip(bones, maya_joints)):
        # インデックスベースのボーン名を作成
        bone_key = f"bone_{i}"
        mapping[bone_key] = joint_name

        # 追加でボーンの実際の名前でもマッピング（将来の拡張用）
        if hasattr(bone, "name") and bone.name:
            mapping[bone.name] = joint_name

    return mapping


# ベクトル演算関数（Maya非依存）
def cross_product(vec1, vec2):
    """
    2つのベクトルの外積を計算する。

    Args:
        vec1 (list): ベクトル1 [x, y, z]
        vec2 (list): ベクトル2 [x, y, z]

    Returns:
        list: 外積ベクトル [x, y, z]
    """
    return [
        vec1[1] * vec2[2] - vec1[2] * vec2[1],
        vec1[2] * vec2[0] - vec1[0] * vec2[2],
        vec1[0] * vec2[1] - vec1[1] * vec2[0],
    ]


def normalize_vector(vector):
    """
    ベクトルを正規化する。

    Args:
        vector (list): ベクトル [x, y, z]

    Returns:
        list: 正規化されたベクトル [x, y, z]
    """
    import math

    length = math.sqrt(vector[0] ** 2 + vector[1] ** 2 + vector[2] ** 2)
    if length < 1e-6:  # ゼロベクトルのチェック
        return [0.0, 0.0, 0.0]
    return [vector[0] / length, vector[1] / length, vector[2] / length]


def unmapped_mesh_vertex_base(node, list_relatives):
    """Return the first vertex number for a mesh without a valid PMX vertex map.

    A mesh made in Maya has no map, and the map of a mesh edited after import
    no longer applies, so their vertices use their Maya numbers. In a model with
    several meshes those numbers would overlap, so each mesh gets a separate range.
    The ranges follow the order of the children, which renaming a mesh keeps.

    Args:
        node: Long name of the mesh shape or its transform.
        list_relatives: ``cmds.listRelatives`` or an equivalent.
    """
    root = "|".join(node.split("|")[:2])
    shapes = list_relatives(root, allDescendents=True, type="mesh", noIntermediate=True, fullPath=True) or []
    if len(shapes) < 2:
        return 0
    position = next(i for i, name in enumerate(shapes) if name == node or name.startswith(f"{node}|"))
    return 10_000_000 * (position + 1)
