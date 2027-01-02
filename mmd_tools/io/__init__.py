"""
MMDファイルのインポートとエクスポート機能を提供するパッケージ。

Mayaがない環境でも``Exporter``を組み立てられるように、使うときに読み込む。
"""

from importlib import import_module
from typing import Any


_EXPORT_MODULES = {
    "ImportResult": ".mmd_importer",
    "import_model": ".mmd_importer",
    "import_vmd": ".mmd_importer",
    "import_vpd": ".vpd_importer",
    "export_model": ".exporter",
    "export_vmd": ".exporter",
    "export_vpd": ".exporter",
    "Exporter": ".exporter",
    "ExportRequest": ".exporter",
    "ExportResult": ".exporter",
    "MMDImportException": "..core.exceptions",
    "MMDExportException": "..core.exceptions",
}

__all__ = list(_EXPORT_MODULES)


def __getattr__(name: str) -> Any:
    """Load one public import or export symbol only when a caller requests it."""
    module_name = _EXPORT_MODULES.get(name)
    if module_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(module_name, __name__), name)
    globals()[name] = value
    return value


def __dir__() -> list:
    """Expose lazy public symbols to introspection tools."""
    return sorted(set(globals()) | set(__all__))
