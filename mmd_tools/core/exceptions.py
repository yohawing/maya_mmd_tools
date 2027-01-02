from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from ..io.exporter import ExportResult


class MMDParseException(Exception):
    """
    Custom exception for MMD parsing errors.
    """

    pass


class MMDImportException(Exception):
    """Raised when a file cannot be imported. ``reason_code`` is a short code for the reason, or None."""

    def __init__(self, message: str = "", reason_code: Optional[str] = None):
        super().__init__(message)
        self.reason_code: Optional[str] = reason_code


class MMDExportException(Exception):
    """Raised when a file was not written. ``result`` holds the details, or None if the export did not start."""

    def __init__(self, message: str = "", result: Optional["ExportResult"] = None):
        super().__init__(message)
        self.result: Optional["ExportResult"] = result


def rig_refusal(error, reason_code):
    """Keep the original exception type and args for Python callers."""
    error.reason_code = reason_code
    return error
