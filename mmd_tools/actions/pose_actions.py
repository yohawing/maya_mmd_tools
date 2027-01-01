"""Action boundaries for pose manipulation in the Animator Toolset."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..adapters.maya_cmds_adapter import MayaCmdsAdapter


# -- Clean Curves (stub) ----------------------------------------------


@dataclass
class CleanCurvesRequest:
    joints: list[str]


@dataclass
class CleanCurvesResult:
    succeeded: bool = False
    removed_count: int = 0
    error: Exception | None = None


class CleanCurvesAction:
    """Remove redundant animation keys. Not yet implemented."""

    def __init__(self, maya_adapter: MayaCmdsAdapter):
        self._adapter = maya_adapter

    def execute(self, request: CleanCurvesRequest) -> CleanCurvesResult:
        return CleanCurvesResult(
            error=NotImplementedError("Clean Curves not yet implemented")
        )
