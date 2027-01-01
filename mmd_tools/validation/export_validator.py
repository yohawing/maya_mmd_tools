"""Maya-independent preflight validation for PMX model export.

The validator intentionally covers the exporter's structural input boundary,
not the complete PMX authoring schema.  It returns deterministic issue
objects so an action or a later report adapter can present the same findings.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from numbers import Integral, Number, Real
import json
import math
import re
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple


UINT32_MAX = 0xFFFFFFFF

_SEQUENCE_TYPES = (str, bytes, bytearray)
_PathComponent = Tuple[str, Any]
_BONE_REFERENCE_FIELDS = (
    "parent_index",
    "tail_pos_bone_index",
    "ik_parent_bone_index",
    "connect_bone_index",
    "grant_parent_bone_index",
    "ik_target_bone_index",
)
_PMX_MORPH_TYPE_BY_ENUM = {
    0: "group",
    1: "vertex",
    2: "bone",
    3: "uv",
    4: "additional_uv1",
    5: "additional_uv2",
    6: "additional_uv3",
    7: "additional_uv4",
    8: "material",
    9: "flip",
    10: "impulse",
}
_PMX_MORPH_TYPES = frozenset(_PMX_MORPH_TYPE_BY_ENUM.values())
_PMX_UV_MORPH_TYPES = frozenset(
    {"uv", "additional_uv1", "additional_uv2", "additional_uv3", "additional_uv4"}
)
_PMX_21_MORPH_TYPES = frozenset({"flip", "impulse"})
_PMX_IK_FLAG = 0x0020
_PMX_CONNECT_BONE_FLAG = 0x0001
_PMX_GRANT_FLAGS = 0x0300
_PMX_AXIS_FIXED_FLAG = 0x0400
_PMX_LOCAL_AXIS_FLAG = 0x0800
_PMX_EXTERNAL_PARENT_FLAG = 0x2000
DEFAULT_MAX_DISPLAY_ISSUES = 100
EXPORT_VALIDATION_SCHEMA_VERSION = 2
_ISSUE_PATH_INDEX_PATTERN = re.compile(r"\[\d+\]")
_MAX_ISSUE_SAMPLE_PATHS = 3
AGGREGATION_DISCRIMINATORS = frozenset(
    {
        "default",
        "vertex",
        "triangle",
        "material",
        "bone",
        "bones",
        "morphs",
        "curves",
        "cameras",
        "lights",
        "shadows",
        "ik",
        "payload_shape",
        "reference",
        "unsupported_feature",
        "scene_target",
        "ownership_control_rig",
        "ownership_humanik",
        "route",
        "export_option",
        "collection",
        "stale",
        "write",
        "output_presence",
        "output_header",
        "output_parse",
        "output_count",
        "output_range",
        "external_tool",
        "internal",
    }
)
_FORBIDDEN_DETAIL_KEYS = frozenset({"reason_id", "subcode"})


@dataclass(frozen=True)
class ExportValidationIssue:
    """One problem found while checking an export.

    ``severity`` is ``fatal``, ``warning`` or ``info``. ``path`` names the part of the model, ``reason``
    says what is wrong and ``action`` how to fix it. An export stops when any issue is ``blocking``.
    """

    code: str
    severity: str
    blocking: bool
    path: str
    reason: str
    action: str = ""
    details: Mapping[str, Any] = field(default_factory=dict)
    evidence: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        """Reject malformed or open-ended issue contracts at the detector boundary."""
        from .issue_catalog import get_issue_catalog_entry

        get_issue_catalog_entry(self.code)
        if self.severity not in {"fatal", "warning", "info"}:
            raise ValueError(f"unsupported validation severity: {self.severity!r}")
        if type(self.blocking) is not bool:
            raise TypeError("validation issue blocking must be a boolean")
        for name, value in (("path", self.path), ("reason", self.reason), ("action", self.action)):
            if not isinstance(value, str):
                raise TypeError(f"validation issue {name} must be a string")
        if not isinstance(self.details, Mapping):
            raise TypeError("validation issue details must be a mapping")
        if not isinstance(self.evidence, Mapping):
            raise TypeError("validation issue evidence must be a mapping")
        details = dict(self.details)
        forbidden = sorted(_FORBIDDEN_DETAIL_KEYS.intersection(details))
        if forbidden:
            raise ValueError(
                "validation issue details contain forbidden micro-code aliases: "
                + ", ".join(forbidden)
            )
        discriminator = details.get("aggregation_discriminator", "default")
        if discriminator not in AGGREGATION_DISCRIMINATORS:
            raise ValueError(
                f"unsupported validation aggregation discriminator: {discriminator!r}"
            )
        object.__setattr__(self, "details", details)
        object.__setattr__(self, "evidence", dict(self.evidence))

    def to_dict(self) -> Dict[str, Any]:
        """Return the stable machine-readable issue representation."""
        from .issue_catalog import get_issue_catalog_entry

        action = self.action or get_issue_catalog_entry(self.code).action
        return {
            "code": self.code,
            "severity": self.severity,
            "blocking": self.blocking,
            "path": self.path,
            "reason": self.reason,
            "action": action,
            "details": dict(self.details),
            "evidence": dict(self.evidence),
        }

    def __str__(self) -> str:
        """Return a compact human-readable representation."""
        location = f" at {self.path}" if self.path else ""
        return f"[{self.code}]{location}: {self.reason}"


def blocking_issue(
    code: str,
    path: str,
    message: str,
    action: str = "",
    *,
    details: Optional[Mapping[str, Any]] = None,
) -> ExportValidationIssue:
    """Create a fatal, blocking issue with a default field for the reported path."""
    issue_details = dict(details or {})
    issue_details.setdefault("field", path)
    return ExportValidationIssue(code, "fatal", True, path, message, action=action, details=issue_details)


@dataclass(frozen=True)
class ExportValidationIssueGroup:
    """One displayed issue representative and its folded occurrence count."""

    representative: ExportValidationIssue
    count: int
    path_pattern: str
    sample_paths: Tuple[str, ...]


@dataclass(frozen=True)
class ExportValidationIssueAggregation:
    """Bounded issue-list metadata shared by JSON, Markdown, and the UI."""

    max_display_issues: int
    total_occurrences: int
    shown_occurrences: int
    omitted_occurrences: int
    total_groups: int
    shown_groups: int
    omitted_groups: int
    has_blocking: bool
    requires_warning_ack: bool

    def to_dict(self) -> Dict[str, int]:
        """Return the stable machine-readable aggregation summary."""
        return {
            "max_display_issues": self.max_display_issues,
            "total_occurrences": self.total_occurrences,
            "shown_occurrences": self.shown_occurrences,
            "omitted_occurrences": self.omitted_occurrences,
            "total_groups": self.total_groups,
            "shown_groups": self.shown_groups,
            "omitted_groups": self.omitted_groups,
            "has_blocking": self.has_blocking,
            "requires_warning_ack": self.requires_warning_ack,
        }


def _issue_path_pattern(path: Any) -> str:
    """Return a nearby-path family by folding numeric sequence indices."""
    text = "" if path is None else str(path)
    return _ISSUE_PATH_INDEX_PATTERN.sub("[*]", text)


def _build_issue_groups(
    issues: Tuple[ExportValidationIssue, ...],
    max_display_issues: int,
) -> Tuple[Tuple[ExportValidationIssueGroup, ...], int]:
    """Collect only the first bounded groups while counting all group keys."""
    builders: Dict[Tuple[str, str, bool, str, str], List[Any]] = {}
    seen_keys: Set[Tuple[str, str, bool, str, str]] = set()
    total_groups = 0
    for issue in issues:
        path_pattern = _issue_path_pattern(issue.path)
        discriminator = issue.details.get("aggregation_discriminator", "default")
        key = (issue.code, issue.severity, issue.blocking, path_pattern, discriminator)
        if key not in seen_keys:
            seen_keys.add(key)
            total_groups += 1
        builder = builders.get(key)
        if builder is None:
            if len(builders) >= max_display_issues:
                continue
            builder = [issue, 0, path_pattern, []]
            builders[key] = builder
        builder[1] += 1
        if issue.path not in builder[3] and len(builder[3]) < _MAX_ISSUE_SAMPLE_PATHS:
            builder[3].append(issue.path)

    groups = tuple(
        ExportValidationIssueGroup(
            representative=builder[0],
            count=builder[1],
            path_pattern=builder[2],
            sample_paths=tuple(builder[3]),
        )
        for builder in builders.values()
    )
    return groups, total_groups


@dataclass(frozen=True)
class ExportValidationReport:
    """Issues found before an export. ``is_blocking`` is True when the file cannot be written."""

    export_format: Optional[str]
    issues: Tuple[ExportValidationIssue, ...]
    mode: str = "model"
    max_display_issues: int = DEFAULT_MAX_DISPLAY_ISSUES
    issue_aggregation: Optional[ExportValidationIssueAggregation] = field(
        init=False,
        default=None,
        repr=False,
        compare=False,
    )
    _display_issue_groups: Tuple[ExportValidationIssueGroup, ...] = field(
        init=False,
        default=(),
        repr=False,
        compare=False,
    )
    _source_issues: Tuple[ExportValidationIssue, ...] = field(
        init=False,
        default=(),
        repr=False,
        compare=False,
    )
    _summary_counts: Dict[str, int] = field(
        init=False,
        default_factory=dict,
        repr=False,
        compare=False,
    )
    _has_blocking_issue: bool = field(init=False, default=False, repr=False, compare=False)
    _requires_warning_ack: bool = field(init=False, default=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        """Bound oversized reports without changing small-report behavior."""
        if (
            isinstance(self.max_display_issues, bool)
            or not isinstance(self.max_display_issues, int)
            or self.max_display_issues <= 0
        ):
            raise ValueError("max_display_issues must be a positive integer")

        source_issues = tuple(self.issues)
        object.__setattr__(self, "_source_issues", source_issues)
        summary_counts = {
            "fatal": sum(issue.severity == "fatal" for issue in source_issues),
            "warning": sum(issue.severity == "warning" for issue in source_issues),
            "info": sum(issue.severity == "info" for issue in source_issues),
        }
        object.__setattr__(self, "_summary_counts", summary_counts)
        object.__setattr__(
            self,
            "_has_blocking_issue",
            any(issue.blocking for issue in source_issues),
        )
        object.__setattr__(
            self,
            "_requires_warning_ack",
            any(
                issue.severity == "warning" and not issue.blocking
                for issue in source_issues
            ),
        )

        if len(source_issues) <= self.max_display_issues:
            display_groups = tuple(
                ExportValidationIssueGroup(
                    representative=issue,
                    count=1,
                    path_pattern=_issue_path_pattern(issue.path),
                    sample_paths=(issue.path,),
                )
                for issue in source_issues
            )
            object.__setattr__(self, "_display_issue_groups", display_groups)
            return

        display_groups, total_groups = _build_issue_groups(
            source_issues,
            self.max_display_issues,
        )
        shown_occurrences = sum(group.count for group in display_groups)
        aggregation = ExportValidationIssueAggregation(
            max_display_issues=self.max_display_issues,
            total_occurrences=len(source_issues),
            shown_occurrences=shown_occurrences,
            omitted_occurrences=len(source_issues) - shown_occurrences,
            total_groups=total_groups,
            shown_groups=len(display_groups),
            omitted_groups=total_groups - len(display_groups),
            has_blocking=self._has_blocking_issue,
            requires_warning_ack=self._requires_warning_ack,
        )
        object.__setattr__(self, "issues", tuple(group.representative for group in display_groups))
        object.__setattr__(self, "_display_issue_groups", display_groups)
        object.__setattr__(self, "issue_aggregation", aggregation)

    @property
    def is_blocking(self) -> bool:
        """Return whether any issue must prevent the writer from running."""
        return self._has_blocking_issue

    @property
    def valid(self) -> bool:
        """Return whether the model data passed the blocking checks."""
        return not self.is_blocking

    @property
    def blocking_issues(self) -> Tuple[ExportValidationIssue, ...]:
        """Return only issues that prevent export."""
        return tuple(issue for issue in self._source_issues if issue.blocking)

    @property
    def warning_issues(self) -> Tuple[ExportValidationIssue, ...]:
        """Return non-blocking warnings that require explicit acknowledgement."""
        return tuple(
            issue
            for issue in self._source_issues
            if issue.severity == "warning" and not issue.blocking
        )

    def with_appended_issues(
        self,
        issues: Iterable[ExportValidationIssue],
        *,
        export_format: Optional[str] = None,
        mode: Optional[str] = None,
    ) -> "ExportValidationReport":
        """Return a report rebuilt from all source occurrences plus *issues*."""
        appended = tuple(issues)
        if not appended and export_format is None and mode is None:
            return self
        return ExportValidationReport(
            self.export_format if export_format is None else export_format,
            self._source_issues + appended,
            mode=self.mode if mode is None else mode,
            max_display_issues=self.max_display_issues,
        )

    def merged_with(
        self,
        other: "ExportValidationReport",
        *,
        export_format: Optional[str] = None,
        mode: Optional[str] = None,
    ) -> "ExportValidationReport":
        """Return a report containing every source occurrence from both reports."""
        return self.with_appended_issues(
            other._source_issues,
            export_format=(
                other.export_format or self.export_format
                if export_format is None
                else export_format
            ),
            mode=(other.mode or self.mode if mode is None else mode),
        )

    def filtered(
        self,
        predicate: Callable[[ExportValidationIssue], bool],
    ) -> "ExportValidationReport":
        """Return a report filtered across the unbounded source occurrence set."""
        return ExportValidationReport(
            self.export_format,
            tuple(issue for issue in self._source_issues if predicate(issue)),
            mode=self.mode,
            max_display_issues=self.max_display_issues,
        )

    @property
    def requires_warning_ack(self) -> bool:
        """Return whether export must wait for a warning acknowledgement."""
        return self._requires_warning_ack

    def has_blocking_issues(self) -> bool:
        """Compatibility-friendly method form of :attr:`is_blocking`."""
        return self.is_blocking

    @property
    def summary(self) -> str:
        """Return a stable human-readable summary of the report."""
        if not self.issues:
            return "model data passed export validation"
        summary = "; ".join(str(issue) for issue in self.issues)
        if self.issue_aggregation is not None:
            summary += (
                f"; {self.issue_aggregation.total_occurrences} total issue occurrences "
                f"({self.issue_aggregation.omitted_occurrences} omitted from display)"
            )
        return summary

    @property
    def display_issue_groups(self) -> Tuple[ExportValidationIssueGroup, ...]:
        """Return metadata aligned with the bounded :attr:`issues` list."""
        return self._display_issue_groups

    def to_dict(self) -> Dict[str, Any]:
        """Return a deterministic, JSON-serializable report representation."""
        has_non_blocking_warning = self.requires_warning_ack
        if self.is_blocking:
            status = "blocked"
        elif has_non_blocking_warning:
            status = "warning"
        else:
            status = "ready"
        payload = {
            "schema_version": EXPORT_VALIDATION_SCHEMA_VERSION,
            "status": status,
            "requires_warning_ack": has_non_blocking_warning,
            "format": self.export_format,
            "mode": self.mode,
            "summary": dict(self._summary_counts),
            "issues": self._issue_dicts(),
        }
        if self.issue_aggregation is not None:
            payload["issue_aggregation"] = self.issue_aggregation.to_dict()
        return payload

    def _issue_dicts(self) -> List[Dict[str, Any]]:
        """Render bounded issues, adding folding metadata only when needed."""
        rendered = []
        for issue, group in zip(self.issues, self._display_issue_groups):
            payload = issue.to_dict()
            if self.issue_aggregation is not None:
                payload.update(
                    {
                        "occurrence_count": group.count,
                        "path_pattern": group.path_pattern,
                        "sample_paths": list(group.sample_paths),
                    }
                )
            rendered.append(payload)
        return rendered

    def to_canonical_dict(
        self,
        *,
        target_identity: Optional[str] = None,
        snapshot_fingerprint: Optional[str] = None,
        provenance: str = "PayloadValidator",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Return the catalog-backed report used by audit artifacts.

        The canonical representation is schema v2 and contains only stable
        issue fields plus bounded evidence.
        """
        from .issue_catalog import canonical_issue_dict

        evidence_payload = dict(evidence or {})
        payload = {
            "schema_version": EXPORT_VALIDATION_SCHEMA_VERSION,
            "status": self.to_dict()["status"],
            "requires_warning_ack": self.to_dict()["requires_warning_ack"],
            "format": self.export_format,
            "mode": self.mode,
            "target_identity": target_identity,
            "snapshot_fingerprint": snapshot_fingerprint,
            "summary": self.to_dict()["summary"],
            "evidence": evidence_payload,
            "issues": [
                canonical_issue_dict(
                    issue,
                    provenance=provenance,
                    snapshot_fingerprint=snapshot_fingerprint,
                    evidence=evidence_payload,
                    occurrence_count=(group.count if self.issue_aggregation is not None else None),
                    path_pattern=(group.path_pattern if self.issue_aggregation is not None else None),
                    sample_paths=(group.sample_paths if self.issue_aggregation is not None else None),
                )
                for issue, group in zip(self.issues, self._display_issue_groups)
            ],
        }
        if self.issue_aggregation is not None:
            payload["issue_aggregation"] = self.issue_aggregation.to_dict()
        return payload

    def to_canonical_json(
        self,
        *,
        target_identity: Optional[str] = None,
        snapshot_fingerprint: Optional[str] = None,
        provenance: str = "PayloadValidator",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Return deterministic JSON for the catalog-backed audit report."""
        return json.dumps(
            self.to_canonical_dict(
                target_identity=target_identity,
                snapshot_fingerprint=snapshot_fingerprint,
                provenance=provenance,
                evidence=evidence,
            ),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

    def write_canonical_json(
        self,
        file_path,
        *,
        target_identity: Optional[str] = None,
        snapshot_fingerprint: Optional[str] = None,
        provenance: str = "PayloadValidator",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Write the catalog-backed audit JSON with one final newline."""
        with open(file_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                self.to_canonical_json(
                    target_identity=target_identity,
                    snapshot_fingerprint=snapshot_fingerprint,
                    provenance=provenance,
                    evidence=evidence,
                )
            )
            handle.write("\n")

    def to_markdown(
        self,
        *,
        target_identity: Optional[str] = None,
        snapshot_fingerprint: Optional[str] = None,
        provenance: str = "PayloadValidator",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Return the deterministic human-audit Markdown report."""
        from .issue_catalog import render_validation_report_markdown

        return render_validation_report_markdown(
            self,
            target_identity=target_identity,
            snapshot_fingerprint=snapshot_fingerprint,
            provenance=provenance,
            evidence=evidence,
        )

    def write_markdown(
        self,
        file_path,
        *,
        target_identity: Optional[str] = None,
        snapshot_fingerprint: Optional[str] = None,
        provenance: str = "PayloadValidator",
        evidence: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Write the human-audit Markdown report with one final newline."""
        with open(file_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                self.to_markdown(
                    target_identity=target_identity,
                    snapshot_fingerprint=snapshot_fingerprint,
                    provenance=provenance,
                    evidence=evidence,
                )
            )

    def to_json(self) -> str:
        """Return the canonical JSON representation of this report."""
        return json.dumps(
            self.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )

    def write_json(self, file_path) -> None:
        """Write the canonical report JSON to *file_path* with one final newline."""
        with open(file_path, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(self.to_json())
            handle.write("\n")


class ExportValidationError(ValueError):
    """Error carrying the blocking report returned by model-data preflight."""

    def __init__(self, report: ExportValidationReport):
        self.report = report
        format_name = (report.export_format or "model").upper()
        super().__init__(f"{format_name} export validation failed: {report.summary}")


class ExportValidationAcknowledgementRequired(ValueError):
    """Error returned when a warning report has not been acknowledged."""

    def __init__(self, report: ExportValidationReport):
        self.report = report
        format_name = (report.export_format or "model").upper()
        super().__init__(
            f"{format_name} export requires warning acknowledgement: {report.summary}"
        )


def structured_export_failure_report(
    error: Exception,
    export_format: Optional[str],
    *,
    mode: Optional[str] = None,
    default_path: str = "collector",
) -> Optional[ExportValidationReport]:
    """Return the lower report carried by a classified export failure.

    Host adapters may attach a stable issue code and path to an exception
    without importing the workflow layer.  Keep that conversion in the
    validation boundary so Prepare and workflow callers share one policy.
    Existing reports remain authoritative and are returned unchanged.
    """

    lower_report = getattr(error, "report", None)
    if isinstance(lower_report, ExportValidationReport):
        return lower_report
    code = getattr(error, "validation_issue_code", None)
    if not code:
        return None
    return ExportValidationReport(
        export_format,
        (
            ExportValidationIssue(
                str(code),
                "fatal",
                True,
                str(getattr(error, "validation_issue_path", default_path)),
                str(error),
                details={
                    "route": "exception_adapter",
                    "exception_type": type(error).__name__,
                    "aggregation_discriminator": "route",
                },
            ),
        ),
        mode=mode,
    )


def is_sequence(value: Any) -> bool:
    """Return whether *value* is a non-text sequence accepted by exporters."""
    return isinstance(value, Sequence) and not isinstance(value, _SEQUENCE_TYPES)


def _is_real(value: Any) -> bool:
    """Return whether *value* is a finite-checkable real number type."""
    return isinstance(value, Real) and not isinstance(value, bool)


def _is_integer(value: Any) -> bool:
    """Return whether *value* is an integer rather than a bool masquerading as one."""
    return isinstance(value, Integral) and not isinstance(value, bool)


def _is_non_finite_numeric(value: Any) -> bool:
    """Return whether the recursive numeric scan reports *value* as invalid."""
    if isinstance(value, bool) or not isinstance(value, Number):
        return False
    try:
        return not math.isfinite(value)
    except (TypeError, ValueError):
        return True


def _path_for_key(path: str, key: Any) -> str:
    """Build a deterministic path for a mapping member."""
    if isinstance(key, str) and key.isidentifier():
        return f"{path}.{key}" if path else key
    return f"{path}[{key!r}]" if path else repr(key)


def _path_for_index(path: str, index: int) -> str:
    """Build a deterministic path for a sequence member."""
    return f"{path}[{index}]" if path else f"[{index}]"


def _render_path_components(path: str, components: Sequence[_PathComponent]) -> str:
    """Render deferred mapping and sequence path components."""
    for component_type, component in components:
        if component_type == "key":
            path = _path_for_key(path, component)
        else:
            path = _path_for_index(path, component)
    return path


def _issue(
    issues: List[ExportValidationIssue],
    code: str,
    path: str,
    message: str,
    *,
    details: Optional[Mapping[str, Any]] = None,
) -> None:
    """Append one blocking error issue."""
    issue_details = dict(details or {})
    if code == "REFERENCE_INVALID":
        issue_details.setdefault("reference_kind", "index_or_count")
    elif code == "UNSUPPORTED_FEATURE":
        issue_details.setdefault("feature", path.rsplit(".", 1)[-1])
    elif code == "COLLECTION_FAILED":
        issue_details.setdefault("phase", "collection")
    issues.append(blocking_issue(code, path, message, details=issue_details))


def _scan_non_finite_numbers(
    value: Any,
    path: str,
    issues: List[ExportValidationIssue],
    active: Set[int],
) -> None:
    """Find non-finite numbers while deferring path construction."""
    _scan_non_finite_numbers_impl(value, path, issues, active, [])


def _scan_non_finite_numbers_impl(
    value: Any,
    path: str,
    issues: List[ExportValidationIssue],
    active: Set[int],
    components: List[_PathComponent],
) -> None:
    """Find non-finite numeric payloads without assuming a full schema.

    Only mappings and sequences are traversed.  This keeps the validator
    independent from Maya/native DTO classes while still covering supported
    nested vertex, bone, material, morph, and physics payloads represented by
    ordinary collector-shaped dictionaries and lists.
    """
    if isinstance(value, bool) or value is None or isinstance(value, _SEQUENCE_TYPES):
        return

    if isinstance(value, Number):
        issue_path = None
        try:
            finite = math.isfinite(value)
        except (TypeError, ValueError):
            issue_path = _render_path_components(path, components)
            _issue(
                issues,
                "INPUT_INVALID",
                issue_path,
                "numeric payload must be a real number",
            )
        else:
            if not finite:
                issue_path = _render_path_components(path, components)
                _issue(issues, "INPUT_INVALID", issue_path, "numeric payload must be finite")
        return

    if not isinstance(value, (Mapping, Sequence)):
        return

    value_id = id(value)
    if value_id in active:
        return
    active.add(value_id)
    try:
        if isinstance(value, Mapping):
            for key, child in value.items():
                components.append(("key", key))
                try:
                    _scan_non_finite_numbers_impl(child, path, issues, active, components)
                finally:
                    components.pop()
        else:
            for index, child in enumerate(value):
                components.append(("index", index))
                try:
                    _scan_non_finite_numbers_impl(child, path, issues, active, components)
                finally:
                    components.pop()
    finally:
        active.remove(value_id)


def _validate_real(value: Any, path: str, issues: List[ExportValidationIssue]) -> None:
    """Validate one real-valued field without coercing it."""
    if not _is_real(value):
        _issue(issues, "INPUT_INVALID", path, "value must be a real number")


def _validate_text_fields(
    mapping: Mapping,
    field_names: Sequence[str],
    path: str,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate optional writer-facing text fields without applying defaults."""
    for field_name in field_names:
        if field_name not in mapping:
            continue
        if not isinstance(mapping[field_name], str):
            _issue(
                issues,
                "INPUT_INVALID",
                _path_for_key(path, field_name),
                "field must be a string",
            )


def ensure_writer_safe_materials(model_data: Mapping) -> None:
    """Reject collector semantics that low-level writers would otherwise default or truncate."""
    for material_index, material in enumerate(model_data.get("materials") or ()):
        if not isinstance(material, Mapping):
            continue
        missing = material.get("semantic_missing")
        if missing:
            raise ValueError(
                f"material {material_index} has incomplete semantic data: "
                f"{', '.join(str(value) for value in missing)}"
            )


def _validate_vector_field(
    mapping: Mapping,
    field_name: str,
    expected_length: int,
    path: str,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate an optional fixed-size real-valued vector field."""
    if field_name not in mapping:
        return
    value = mapping[field_name]
    field_path = _path_for_key(path, field_name)
    if not is_sequence(value):
        _issue(issues, "INPUT_INVALID", field_path, "field must be a numeric sequence")
        return
    if len(value) != expected_length:
        _issue(
            issues,
            "INPUT_INVALID",
            field_path,
            f"field must contain exactly {expected_length} values",
        )
        return
    for index, item in enumerate(value):
        _validate_real(item, _path_for_index(field_path, index), issues)


def _validate_numeric_sequence(
    mapping: Mapping,
    field_name: str,
    path: str,
    issues: List[ExportValidationIssue],
    *,
    integer: bool = False,
) -> None:
    """Validate an optional variable-length numeric sequence field."""
    if field_name not in mapping:
        return
    value = mapping[field_name]
    field_path = _path_for_key(path, field_name)
    if not is_sequence(value):
        _issue(issues, "INPUT_INVALID", field_path, "field must be a numeric sequence")
        return
    checker = _is_integer if integer else _is_real
    message = "value must be an integer" if integer else "value must be a real number"
    for index, item in enumerate(value):
        if not checker(item):
            _issue(issues, "INPUT_INVALID", _path_for_index(field_path, index), message)


def _validate_sequence_max_length(
    mapping: Mapping,
    field_name: str,
    path: str,
    maximum: int,
    issues: List[ExportValidationIssue],
    *,
    label: str,
) -> None:
    """Reject sequence values that the selected writer would truncate."""
    if field_name not in mapping or not is_sequence(mapping[field_name]):
        return
    value = mapping[field_name]
    if len(value) > maximum:
        _issue(
            issues,
            "INPUT_INVALID",
            _path_for_key(path, field_name),
            f"{label} must contain at most {maximum} values",
        )


def _validate_numeric_fields(
    mapping: Mapping,
    field_names: Sequence[str],
    path: str,
    issues: List[ExportValidationIssue],
    *,
    integer_fields: Sequence[str] = (),
    allow_none_fields: Sequence[str] = (),
) -> None:
    """Validate optional scalar numeric fields used by the current writers."""
    integer_names = set(integer_fields)
    none_names = set(allow_none_fields)
    for field_name in field_names:
        if field_name not in mapping:
            continue
        if mapping[field_name] is None and field_name in none_names:
            continue
        field_path = _path_for_key(path, field_name)
        if field_name in integer_names:
            if not _is_integer(mapping[field_name]):
                _issue(issues, "INPUT_INVALID", field_path, "value must be an integer")
        else:
            _validate_real(mapping[field_name], field_path, issues)


def _validate_vertices(
    vertices: Sequence,
    bone_count: int,
    export_format: Optional[str],
    issues: List[ExportValidationIssue],
) -> None:
    """Validate vertex shape, optional numeric fields, and bone references."""
    expected_additional_uv_count = None
    for vertex_index, vertex in enumerate(vertices):
        vertex_path = _path_for_index("vertices", vertex_index)
        if not isinstance(vertex, Mapping):
            _issue(issues, "INPUT_INVALID", vertex_path, "vertex must be a mapping")
            continue

        if export_format == "pmx":
            if vertex.get("semantic_missing"):
                missing = vertex["semantic_missing"]
                if is_sequence(missing):
                    missing_fields = ", ".join(str(value) for value in missing)
                else:
                    missing_fields = str(missing)
                _issue(
                    issues,
                    "COLLECTION_FAILED",
                    _path_for_key(vertex_path, "semantic_missing"),
                    f"vertex semantic data is missing: {missing_fields}",
                )
            additional_uv_count = _validate_pmx_vertex_additional_uvs(
                vertex,
                vertex_path,
                issues,
            )
            if additional_uv_count is not None:
                if (
                    expected_additional_uv_count is not None
                    and additional_uv_count != expected_additional_uv_count
                ):
                    _issue(
                        issues,
                        "REFERENCE_INVALID",
                        _path_for_key(vertex_path, "additional_uvs"),
                        "all PMX vertices must use the same additional UV channel count",
                    )
                elif expected_additional_uv_count is None:
                    expected_additional_uv_count = additional_uv_count
            _validate_pmx_vertex_unsupported_fields(vertex, vertex_path, issues)
        _validate_vector_field(vertex, "position", 3, vertex_path, issues)
        _validate_vector_field(vertex, "normal", 3, vertex_path, issues)
        _validate_vector_field(vertex, "uv", 2, vertex_path, issues)
        _validate_numeric_sequence(vertex, "bone_weights", vertex_path, issues)
        numeric_fields = ("edge_magnification", "bone_weight", "edge_flag")
        _validate_numeric_fields(
            vertex,
            numeric_fields,
            vertex_path,
            issues,
            integer_fields=("edge_flag",),
        )
        _validate_sequence_max_length(
            vertex,
            "bone_weights",
            vertex_path,
            4,
            issues,
            label="PMX bone_weights",
        )

        if "bone_indices" not in vertex:
            bone_indices = (0,)
        else:
            bone_indices = vertex["bone_indices"]
            field_path = _path_for_key(vertex_path, "bone_indices")
            if not is_sequence(bone_indices):
                _issue(issues, "INPUT_INVALID", field_path, "bone_indices must be an integer sequence")
                continue
            if len(bone_indices) not in (1, 2, 4):
                _issue(
                    issues,
                    "INPUT_INVALID",
                    field_path,
                    "PMX bone_indices must contain 1, 2, or 4 values",
                )

        for index, bone_index in enumerate(bone_indices):
            index_path = _path_for_index(_path_for_key(vertex_path, "bone_indices"), index)
            if not _is_integer(bone_index):
                _issue(issues, "INPUT_INVALID", index_path, "bone index must be an integer")
                continue
            if bone_index < 0 or bone_index >= bone_count:
                _issue(
                    issues,
                    "REFERENCE_INVALID",
                    index_path,
                    f"bone index {bone_index} is outside effective bone count {bone_count}",
                )


def _validate_faces(faces: Sequence, vertex_count: int, issues: List[ExportValidationIssue]) -> None:
    """Validate polygon index sequences before exporter triangulation."""
    for face_index, face in enumerate(faces):
        face_path = _path_for_index("faces", face_index)
        if not is_sequence(face):
            _issue(issues, "INPUT_INVALID", face_path, "face must be an integer sequence")
            continue
        if len(face) < 3:
            _issue(issues, "INPUT_INVALID", face_path, "face must contain at least 3 vertex indices")
        for vertex_index, index in enumerate(face):
            index_path = _path_for_index(face_path, vertex_index)
            if not _is_integer(index):
                _issue(issues, "INPUT_INVALID", index_path, "face vertex index must be an integer")
                continue
            if index < 0 or index >= vertex_count:
                _issue(
                    issues,
                    "REFERENCE_INVALID",
                    index_path,
                    f"face vertex index {index} is outside vertex count {vertex_count}",
                )


def _expected_index_count(faces: Any) -> Optional[int]:
    """Return the writer's fan-triangulated index count for valid face shapes."""
    if not is_sequence(faces) or not faces:
        return None

    index_count = 0
    for face in faces:
        if not is_sequence(face) or len(face) < 3:
            return None
        index_count += (len(face) - 2) * 3
    return index_count


def _validate_bone_references(
    bone: Mapping,
    bone_path: str,
    bone_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate explicit bone references without adding cycle semantics."""
    for field_name in _BONE_REFERENCE_FIELDS:
        if field_name not in bone:
            continue
        field_path = _path_for_key(bone_path, field_name)
        value = bone[field_name]
        if not _is_integer(value):
            # NaN/Inf/complex values are already reported by the recursive
            # scan; avoid adding a duplicate type issue for those values.
            if not _is_non_finite_numeric(value):
                _issue(issues, "REFERENCE_INVALID", field_path, "bone reference must be an integer")
            continue
        if value != -1 and not 0 <= value < bone_count:
            _issue(
                issues,
                "REFERENCE_INVALID",
                field_path,
                f"bone reference {value} is outside effective bone count {bone_count}",
            )


def _validate_bone_ik_links(
    bone: Mapping,
    bone_path: str,
    bone_count: int,
    issues: List[ExportValidationIssue],
    *,
    required: bool = False,
) -> None:
    """Validate the supported PMX IK-link payload."""
    if "ik_links" not in bone:
        return
    value = bone["ik_links"]
    field_path = _path_for_key(bone_path, "ik_links")
    if value is None:
        if required:
            _issue(
                issues,
                "INPUT_INVALID",
                field_path,
                "bone ik_links must be a sequence",
            )
        return
    if not is_sequence(value):
        _issue(
            issues,
            "INPUT_INVALID",
            field_path,
            "bone ik_links must be a sequence",
        )
        return

    for link_index, link in enumerate(value):
        link_path = _path_for_index(field_path, link_index)
        if not isinstance(link, Mapping):
            _issue(issues, "INPUT_INVALID", link_path, "IK link must be a mapping")
            continue

        bone_index_path = _path_for_key(link_path, "bone")
        if "bone" not in link:
            _issue(
                issues,
                "REFERENCE_INVALID",
                bone_index_path,
                "IK link requires a bone index",
            )
        elif not _is_integer(link["bone"]):
            if not _is_non_finite_numeric(link["bone"]):
                _issue(
                    issues,
                    "REFERENCE_INVALID",
                    bone_index_path,
                    "IK link bone reference must be an integer",
                )
        elif link["bone"] < 0 or link["bone"] >= bone_count:
            _issue(
                issues,
                "REFERENCE_INVALID",
                bone_index_path,
                f"IK link bone index {link['bone']} is outside effective bone count {bone_count}",
            )

        if "limit_enabled" in link and not isinstance(link["limit_enabled"], bool):
            _issue(
                issues,
                "INPUT_INVALID",
                _path_for_key(link_path, "limit_enabled"),
                "IK link limit_enabled must be a boolean",
            )
        limited = link.get("limit_enabled", False) is True
        for limit_name in ("lower_limit", "upper_limit"):
            _validate_vector_field(link, limit_name, 3, link_path, issues)
            if limited and limit_name not in link:
                _issue(
                    issues,
                    "UNSUPPORTED_FEATURE",
                    _path_for_key(link_path, limit_name),
                    "limited IK links require both angle-limit vectors",
                )


def _validate_bone_ik_metadata(
    bone: Mapping,
    bone_path: str,
    bone_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Reject incomplete IK authoring and validate IK scalar boundaries."""
    metadata_fields = (
        "ik_target_bone_index",
        "ik_loop_count",
        "ik_limit_angle",
        "ik_links",
    )
    has_metadata = any(field in bone for field in metadata_fields)
    raw_flag = bone.get("bone_flag")
    has_ik_flag = _is_integer(raw_flag) and bool(int(raw_flag) & _PMX_IK_FLAG)
    if not has_ik_flag:
        if has_metadata and any(
            bone.get(field) not in (None, [], ()) for field in metadata_fields
        ):
            _issue(
                issues,
                "UNSUPPORTED_FEATURE",
                bone_path,
                "IK metadata requires the PMX IK bone flag",
            )
        return

    for field_name in metadata_fields:
        if field_name not in bone:
            _issue(
                issues,
                "UNSUPPORTED_FEATURE",
                _path_for_key(bone_path, field_name),
                f"IK bone requires {field_name}",
            )

    target = bone.get("ik_target_bone_index")
    if _is_integer(target) and target == -1:
        _issue(
            issues,
            "REFERENCE_INVALID",
            _path_for_key(bone_path, "ik_target_bone_index"),
            "IK target bone index must reference an exported bone",
        )

    loop_count = bone.get("ik_loop_count")
    if _is_integer(loop_count) and not 0 <= loop_count <= 0x7FFFFFFF:
        _issue(
            issues,
            "UNSUPPORTED_FEATURE",
            _path_for_key(bone_path, "ik_loop_count"),
            "IK loop count must fit a non-negative PMX int32",
        )

    _validate_bone_ik_links(bone, bone_path, bone_count, issues, required=True)


def _validate_bone_semantic_missing(
    bone: Mapping,
    bone_path: str,
    issues: List[ExportValidationIssue],
) -> None:
    """Block collector payloads that retained ambiguous authored bone data."""
    if "semantic_missing" not in bone or not bone["semantic_missing"]:
        return
    missing = bone["semantic_missing"]
    if is_sequence(missing):
        missing_fields = ", ".join(str(value) for value in missing)
    else:
        missing_fields = str(missing)
    _issue(
        issues,
        "COLLECTION_FAILED",
        _path_for_key(bone_path, "semantic_missing"),
        f"bone semantic data is missing: {missing_fields}",
    )


def _validate_bone_conditional_payload(
    bone: Mapping,
    bone_path: str,
    issues: List[ExportValidationIssue],
) -> None:
    """Reject omitted PMX conditional payloads when their flag is authored."""
    raw_flag = bone.get("bone_flag")
    if not _is_integer(raw_flag):
        return
    flags = int(raw_flag)
    required_fields = []
    if flags & _PMX_CONNECT_BONE_FLAG:
        required_fields.append("connect_bone_index")
    if flags & _PMX_GRANT_FLAGS:
        required_fields.extend(("grant_parent_bone_index", "grant_rate"))
    if flags & _PMX_AXIS_FIXED_FLAG:
        required_fields.append("axis_direction")
    if flags & _PMX_LOCAL_AXIS_FLAG:
        required_fields.extend(("x_axis_direction", "z_axis_direction"))
    if flags & _PMX_EXTERNAL_PARENT_FLAG:
        required_fields.append("key_value")
    for field_name in required_fields:
        if field_name not in bone:
            _issue(
                issues,
                "COLLECTION_FAILED",
                _path_for_key(bone_path, field_name),
                f"bone flag requires {field_name}",
            )


def _validate_bones(
    bones: Sequence,
    bone_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate explicit bone entries and their supported numeric payloads."""
    for bone_index, bone in enumerate(bones):
        bone_path = _path_for_index("bones", bone_index)
        if not isinstance(bone, Mapping):
            _issue(issues, "INPUT_INVALID", bone_path, "bone must be a mapping")
            continue
        _validate_bone_semantic_missing(bone, bone_path, issues)
        _validate_bone_conditional_payload(bone, bone_path, issues)
        _validate_text_fields(bone, ("name", "name_english"), bone_path, issues)
        _validate_vector_field(bone, "position", 3, bone_path, issues)
        _validate_vector_field(bone, "connect_position_offset", 3, bone_path, issues)
        _validate_vector_field(bone, "axis_direction", 3, bone_path, issues)
        _validate_vector_field(bone, "x_axis_direction", 3, bone_path, issues)
        _validate_vector_field(bone, "z_axis_direction", 3, bone_path, issues)
        _validate_bone_references(bone, bone_path, bone_count, issues)
        _validate_bone_ik_metadata(bone, bone_path, bone_count, issues)
        _validate_numeric_fields(
            bone,
            (
                "transform_layer",
                "bone_flag",
                "grant_rate",
                "key_value",
                "ik_loop_count",
                "ik_limit_angle",
            ),
            bone_path,
            issues,
            integer_fields=(
                "transform_layer",
                "bone_flag",
                "key_value",
                "ik_loop_count",
            ),
        )


def _normalize_pmx_morph_type(value: Any) -> Optional[str]:
    """Return the current PMX writer's normalized supported morph type."""
    if isinstance(value, str):
        normalized = value.lower()
        return normalized if normalized in _PMX_MORPH_TYPES else None
    if _is_integer(value):
        return _PMX_MORPH_TYPE_BY_ENUM.get(int(value))
    return None


def _validate_morph_offset_index(
    offset: Mapping,
    field_name: str,
    offset_path: str,
    effective_count: int,
    issues: List[ExportValidationIssue],
    *,
    allow_minus_one: bool = False,
) -> None:
    """Validate one required morph offset index and its effective range."""
    field_path = _path_for_key(offset_path, field_name)
    if field_name not in offset:
        _issue(
            issues,
            "INPUT_INVALID",
            field_path,
            f"morph offset requires {field_name}",
        )
        return
    value = offset[field_name]
    if not _is_integer(value):
        if not _is_non_finite_numeric(value):
            _issue(issues, "INPUT_INVALID", field_path, "morph offset index must be an integer")
        return
    if allow_minus_one and value == -1:
        return
    if value < 0 or value >= effective_count:
        _issue(
            issues,
            "REFERENCE_INVALID",
            field_path,
            f"morph offset index {value} is outside effective count {effective_count}",
        )


def _validate_pmx_morph_offsets(
    morph_type: str,
    offsets: Sequence,
    morph_path: str,
    vertex_count: int,
    bone_count: int,
    material_count: int,
    morph_count: int,
    rigid_body_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate supported PMX morph offset mappings and writer fields."""
    for offset_index, offset in enumerate(offsets):
        offset_path = _path_for_index(_path_for_key(morph_path, "offsets"), offset_index)
        if not isinstance(offset, Mapping):
            _issue(issues, "INPUT_INVALID", offset_path, "morph offset must be a mapping")
            continue

        if morph_type == "vertex":
            _validate_morph_offset_index(offset, "vertex_index", offset_path, vertex_count, issues)
            _validate_vector_field(offset, "position_offset", 3, offset_path, issues)
        elif morph_type == "bone":
            _validate_morph_offset_index(offset, "bone_index", offset_path, bone_count, issues)
            _validate_vector_field(offset, "translation", 3, offset_path, issues)
            _validate_vector_field(offset, "rotation", 4, offset_path, issues)
        elif morph_type == "group":
            _validate_morph_offset_index(offset, "morph_index", offset_path, morph_count, issues)
            _validate_numeric_fields(offset, ("morph_rate",), offset_path, issues)
        elif morph_type in _PMX_UV_MORPH_TYPES:
            _validate_morph_offset_index(offset, "vertex_index", offset_path, vertex_count, issues)
            _validate_vector_field(offset, "uv_offset", 4, offset_path, issues)
        elif morph_type == "flip":
            _validate_morph_offset_index(offset, "morph_index", offset_path, morph_count, issues)
            _validate_numeric_fields(offset, ("flip_rate",), offset_path, issues)
        elif morph_type == "impulse":
            _validate_morph_offset_index(offset, "rigid_body_index", offset_path, rigid_body_count, issues)
            _validate_vector_field(offset, "impulse", 3, offset_path, issues)
            _validate_vector_field(offset, "torque", 3, offset_path, issues)
        else:
            _validate_morph_offset_index(
                offset,
                "material_index",
                offset_path,
                material_count,
                issues,
                allow_minus_one=True,
            )
            for field_name, length in (
                ("diffuse", 4),
                ("specular", 3),
                ("ambient", 3),
                ("edge_color", 4),
                ("texture_factor", 4),
                ("sphere_texture_factor", 4),
                ("toon_texture_factor", 4),
            ):
                _validate_vector_field(offset, field_name, length, offset_path, issues)
            _validate_integer_range_field(
                offset,
                "operation_type",
                offset_path,
                0,
                0xFF,
                issues,
            )
            _validate_numeric_fields(
                offset,
                ("specular_coefficient", "edge_size"),
                offset_path,
                issues,
            )


def _validate_morphs(
    morphs: Any,
    vertex_count: int,
    bone_count: int,
    material_count: int,
    rigid_body_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate PMX morph input."""
    if morphs is None:
        return
    if not is_sequence(morphs):
        _issue(issues, "INPUT_INVALID", "morphs", "morphs must be a sequence")
        return
    if not morphs:
        return
    for morph_index, morph in enumerate(morphs):
        morph_path = _path_for_index("morphs", morph_index)
        if not isinstance(morph, Mapping):
            _issue(issues, "INPUT_INVALID", morph_path, "morph must be a mapping")
            continue

        if "type" in morph:
            type_field = "type"
        elif "morph_type" in morph:
            type_field = "morph_type"
        else:
            type_field = "type"
        raw_type = morph.get(type_field, "vertex")
        normalized_type = _normalize_pmx_morph_type(raw_type)
        if normalized_type is None:
            _issue(
                issues,
                "UNSUPPORTED_FEATURE",
                _path_for_key(morph_path, type_field),
                f"PMX morph type {raw_type!r} is unsupported",
                details={"feature": "morph_type"},
            )
            continue

        if normalized_type in _PMX_21_MORPH_TYPES:
            _issue(
                issues,
                "UNSUPPORTED_FEATURE",
                _path_for_key(morph_path, type_field),
                f"PMX model-data export policy rejects {normalized_type} morphs",
                details={"feature": normalized_type},
            )
            continue

        _validate_text_fields(morph, ("name", "name_english"), morph_path, issues)
        _validate_integer_range_field(
            morph,
            "panel",
            morph_path,
            0,
            0xFF,
            issues,
        )

        offsets = morph.get("offsets", ())
        offsets_path = _path_for_key(morph_path, "offsets")
        if not is_sequence(offsets):
            _issue(issues, "INPUT_INVALID", offsets_path, "morph offsets must be a sequence")
            continue
        _validate_pmx_morph_offsets(
            normalized_type,
            offsets,
            morph_path,
            vertex_count,
            bone_count,
            material_count,
            len(morphs),
            rigid_body_count,
            issues,
        )


def _validate_optional_reference(
    mapping: Mapping,
    field_name: str,
    path: str,
    effective_count: int,
    issues: List[ExportValidationIssue],
    *,
    type_code: str = "INPUT_INVALID",
    range_code: str = "INPUT_INVALID",
    label: str,
) -> None:
    """Validate an optional -1-or-in-range integer reference."""
    if field_name not in mapping:
        return
    field_path = _path_for_key(path, field_name)
    value = mapping[field_name]
    if not _is_integer(value):
        if not _is_non_finite_numeric(value):
            _issue(issues, type_code, field_path, f"{label} must be an integer")
        return
    if value != -1 and not 0 <= value < effective_count:
        _issue(
            issues,
            range_code,
            field_path,
            f"{label} {value} is outside effective count {effective_count}",
        )


def _validate_integer_range_field(
    mapping: Mapping,
    field_name: str,
    path: str,
    minimum: int,
    maximum: int,
    issues: List[ExportValidationIssue],
    *,
    type_code: str = "INPUT_INVALID",
    range_code: str = "INPUT_INVALID",
    allow_none: bool = False,
) -> None:
    """Validate an optional integer field and its inclusive numeric range."""
    if field_name not in mapping:
        return
    field_path = _path_for_key(path, field_name)
    value = mapping[field_name]
    if value is None and allow_none:
        return
    if not _is_integer(value):
        if not _is_non_finite_numeric(value):
            _issue(issues, type_code, field_path, "field must be an integer")
        return
    if value < minimum or value > maximum:
        _issue(
            issues,
            range_code,
            field_path,
            f"field value {value} must be in range [{minimum}, {maximum}]",
        )


def _optional_sequence(
    value: Any,
    field_name: str,
    issues: List[ExportValidationIssue],
) -> Optional[Sequence]:
    """Validate a top-level optional collection while preserving None/empty defaults."""
    if value is None:
        return None
    if not is_sequence(value):
        _issue(issues, "INPUT_INVALID", field_name, f"{field_name} must be a sequence")
        return None
    return value


def _is_meaningful_payload(value: Any) -> bool:
    """Return whether an optional ignored payload contains exportable data."""
    if value is None or _is_non_finite_numeric(value):
        return False
    if isinstance(value, Mapping) or is_sequence(value):
        return bool(value)
    if isinstance(value, _SEQUENCE_TYPES):
        return bool(value)
    if isinstance(value, Number):
        return value != 0
    return True


def _validate_pmx_vertex_unsupported_fields(
    vertex: Mapping,
    vertex_path: str,
    issues: List[ExportValidationIssue],
) -> None:
    """Reject PMX vertex payloads that the model-data writer does not retain."""
    for field_name in ("additional_uv",):
        if field_name not in vertex or not _is_meaningful_payload(vertex[field_name]):
            continue
        _issue(
            issues,
            "UNSUPPORTED_FEATURE",
            _path_for_key(vertex_path, field_name),
            "PMX model-data export does not retain the legacy additional_uv field",
        )

    for field_name in ("sdef_c", "sdef_r0", "sdef_r1"):
        if field_name not in vertex or vertex[field_name] is None:
            continue
        _issue(
            issues,
            "UNSUPPORTED_FEATURE",
            _path_for_key(vertex_path, field_name),
            "PMX model-data export does not retain vertex SDEF payload",
        )

    if "weight_transform_type" not in vertex:
        return
    value = vertex["weight_transform_type"]
    if _is_non_finite_numeric(value) or (isinstance(value, Number) and value == 0):
        return
    _issue(
        issues,
        "UNSUPPORTED_FEATURE",
        _path_for_key(vertex_path, "weight_transform_type"),
        "PMX model-data export converts skin weights to BDEF4; SDEF and QDEF payloads are unsupported",
    )


def _validate_pmx_vertex_additional_uvs(
    vertex: Mapping,
    vertex_path: str,
    issues: List[ExportValidationIssue],
) -> Optional[int]:
    """Validate one PMX vertex additional-UV channel payload.

    A missing or explicit empty field means zero channels.  The caller checks
    that every vertex uses the same count before the writer derives the PMX
    header value.
    """
    if "additional_uvs" not in vertex or vertex["additional_uvs"] is None:
        return 0
    value = vertex["additional_uvs"]
    field_path = _path_for_key(vertex_path, "additional_uvs")
    if not is_sequence(value):
        _issue(issues, "INPUT_INVALID", field_path, "field must be a channel sequence")
        return None
    channel_count = len(value)
    if channel_count > 4:
        _issue(
            issues,
            "INPUT_INVALID",
            field_path,
            "PMX supports at most four additional UV channels",
        )
    for channel_index, channel in enumerate(value[:4]):
        channel_path = _path_for_index(field_path, channel_index)
        if not is_sequence(channel):
            _issue(issues, "INPUT_INVALID", channel_path, "channel must be a numeric sequence")
            continue
        if len(channel) != 4:
            _issue(
                issues,
                "INPUT_INVALID",
                channel_path,
                "additional UV channel must contain exactly four values",
            )
            continue
        for value_index, item in enumerate(channel):
            _validate_real(item, _path_for_index(channel_path, value_index), issues)
    return channel_count


def _validate_textures(
    value: Any,
    issues: List[ExportValidationIssue],
) -> Optional[Sequence]:
    """Validate the optional PMX texture table."""
    textures = _optional_sequence(value, "textures", issues)
    if textures is None:
        return None
    for texture_index, texture in enumerate(textures):
        texture_path = _path_for_index("textures", texture_index)
        if not isinstance(texture, str) and not _is_non_finite_numeric(texture):
            _issue(
                issues,
                "INPUT_INVALID",
                texture_path,
                "PMX texture path must be a string",
            )
    return textures


def _validate_unsupported_top_level_payloads(
    model_data: Mapping,
    issues: List[ExportValidationIssue],
) -> None:
    """Reject meaningful top-level payloads ignored by the selected writer."""
    for field_name in ("ik_data", "soft_bodies", "additional_uv"):
        if field_name not in model_data or not _is_meaningful_payload(model_data[field_name]):
            continue
        _issue(
            issues,
            "UNSUPPORTED_FEATURE",
            field_name,
            f"PMX export does not retain top-level {field_name}",
            details={"feature": field_name},
        )


def _validate_display_frames(
    display_frames: Sequence,
    bone_count: int,
    morph_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate PMX display-frame mappings before normalization can drop data."""
    for frame_index, frame in enumerate(display_frames):
        frame_path = _path_for_index("display_frames", frame_index)
        if not isinstance(frame, Mapping):
            _issue(issues, "INPUT_INVALID", frame_path, "display frame must be a mapping")
            continue
        _validate_text_fields(frame, ("name", "name_english"), frame_path, issues)
        _validate_integer_range_field(
            frame,
            "special_flag",
            frame_path,
            0,
            1,
            issues,
        )
        if "elements" not in frame:
            continue
        elements_path = _path_for_key(frame_path, "elements")
        elements = frame["elements"]
        if not is_sequence(elements):
            _issue(issues, "INPUT_INVALID", elements_path, "display frame elements must be a sequence")
            continue
        for element_index, element in enumerate(elements):
            element_path = _path_for_index(elements_path, element_index)
            if not isinstance(element, Mapping):
                _issue(issues, "INPUT_INVALID", element_path, "display frame element must be a mapping")
                continue

            type_path = _path_for_key(element_path, "type")
            if "type" not in element:
                _issue(issues, "INPUT_INVALID", type_path, "display frame element requires type")
                element_type = None
            elif not _is_integer(element["type"]):
                if not _is_non_finite_numeric(element["type"]):
                    _issue(issues, "INPUT_INVALID", type_path, "display frame element type must be an integer")
                element_type = None
            elif element["type"] not in (0, 1):
                _issue(
                    issues,
                    "UNSUPPORTED_FEATURE",
                    type_path,
                    "display frame element type must be 0 (bone) or 1 (morph)",
                )
                element_type = None
            else:
                element_type = element["type"]

            index_path = _path_for_key(element_path, "index")
            if "index" not in element:
                _issue(issues, "INPUT_INVALID", index_path, "display frame element requires index")
                continue
            index = element["index"]
            if not _is_integer(index):
                if not _is_non_finite_numeric(index):
                    _issue(issues, "INPUT_INVALID", index_path, "display frame element index must be an integer")
                continue
            if element_type == 0:
                effective_count = bone_count
                label = "display frame bone index"
            elif element_type == 1:
                effective_count = morph_count
                label = "display frame morph index"
            else:
                continue
            if index < 0 or index >= effective_count:
                _issue(
                    issues,
                    "REFERENCE_INVALID",
                    index_path,
                    f"{label} {index} is outside effective count {effective_count}",
                )


def _validate_rigid_bodies(
    rigid_bodies: Sequence,
    bone_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate PMX rigid-body references, byte fields, vectors, and scalars."""
    for rigid_body_index, rigid_body in enumerate(rigid_bodies):
        rigid_body_path = _path_for_index("rigid_bodies", rigid_body_index)
        if not isinstance(rigid_body, Mapping):
            _issue(issues, "INPUT_INVALID", rigid_body_path, "rigid body must be a mapping")
            continue
        _validate_text_fields(rigid_body, ("name", "name_english"), rigid_body_path, issues)
        _validate_optional_reference(
            rigid_body,
            "related_bone_index",
            rigid_body_path,
            bone_count,
            issues,
            type_code="REFERENCE_INVALID",
            range_code="REFERENCE_INVALID",
            label="rigid body related bone index",
        )
        for field_name, minimum, maximum in (
            ("group", 0, 0xFF),
            ("collision_mask", 0, 0xFFFF),
            ("shape_type", 0, 0xFF),
            ("physics_mode", 0, 0xFF),
        ):
            _validate_integer_range_field(
                rigid_body,
                field_name,
                rigid_body_path,
                minimum,
                maximum,
                issues,
            )
        for field_name in ("size", "position", "rotation"):
            _validate_vector_field(rigid_body, field_name, 3, rigid_body_path, issues)
        _validate_numeric_fields(
            rigid_body,
            (
                "mass",
                "velocity_attenuation",
                "rotation_attenuation",
                "elasticity",
                "friction",
            ),
            rigid_body_path,
            issues,
        )


def _validate_joints(
    joints: Sequence,
    rigid_body_count: int,
    issues: List[ExportValidationIssue],
) -> None:
    """Validate PMX joint references, byte fields, and vector payloads."""
    unattached: List[str] = []
    for joint_index, joint in enumerate(joints):
        joint_path = _path_for_index("joints", joint_index)
        if not isinstance(joint, Mapping):
            _issue(issues, "INPUT_INVALID", joint_path, "joint must be a mapping")
            continue
        _validate_text_fields(joint, ("name", "name_english"), joint_path, issues)
        _validate_integer_range_field(
            joint,
            "joint_type",
            joint_path,
            0,
            0xFF,
            issues,
        )
        for field_name in ("rigid_body_a_index", "rigid_body_b_index"):
            _validate_optional_reference(
                joint,
                field_name,
                joint_path,
                rigid_body_count,
                issues,
                type_code="REFERENCE_INVALID",
                range_code="REFERENCE_INVALID",
                label=f"joint {field_name}",
            )
        if -1 in (joint.get("rigid_body_a_index"), joint.get("rigid_body_b_index")):
            unattached.append(f"{joint.get('name') or ''} (#{joint_index})")
        for field_name in (
            "position",
            "rotation",
            "translation_limit_min",
            "translation_limit_max",
            "rotation_limit_min",
            "rotation_limit_max",
            "spring_translation",
            "spring_rotation",
        ):
            _validate_vector_field(joint, field_name, 3, joint_path, issues)
    if unattached:
        # One issue lists every joint: per-joint warnings would be folded into a
        # single displayed representative and hide the other names.
        issues.append(
            ExportValidationIssue(
                "REFERENCE_INVALID",
                "warning",
                False,
                "joints",
                f"joints are missing rigid body A or B: {', '.join(unattached)}",
                action="Assign both rigid bodies in the Physics tab, or delete the joints.",
                details={"field": "joints", "reference_kind": "rigid_body"},
            )
        )


def _validate_materials(
    materials: Any,
    texture_count: int,
    issues: List[ExportValidationIssue],
    expected_index_count: Optional[int] = None,
) -> None:
    """Validate material entries and writer-facing index/range boundaries.

    Writers assign omitted ``face_count`` values from the remaining geometry,
    then correct the final material if the explicit counts do not add up.  A
    preflight report must reject only the explicit cases that would trigger
    that correction.
    """
    if materials is None:
        return
    if not is_sequence(materials):
        _issue(issues, "INPUT_INVALID", "materials", "materials must be a sequence")
        return
    if not materials:
        return
    specified_total = 0
    all_face_counts_specified = True
    has_invalid_face_count = False
    for material_index, material in enumerate(materials):
        material_path = _path_for_index("materials", material_index)
        if not isinstance(material, Mapping):
            _issue(issues, "INPUT_INVALID", material_path, "material must be a mapping")
            all_face_counts_specified = False
            continue
        semantic_missing = material.get("semantic_missing")
        if semantic_missing:
            if is_sequence(semantic_missing):
                missing_fields = ", ".join(str(value) for value in semantic_missing)
            else:
                missing_fields = str(semantic_missing)
            _issue(
                issues,
                "COLLECTION_FAILED",
                _path_for_key(material_path, "semantic_missing"),
                f"material semantic data is missing: {missing_fields}",
            )
        _validate_text_fields(material, ("name", "name_english", "memo"), material_path, issues)
        _validate_vector_field(material, "diffuse", 4, material_path, issues)
        _validate_vector_field(material, "specular", 3, material_path, issues)
        _validate_vector_field(material, "ambient", 3, material_path, issues)
        _validate_vector_field(material, "edge_color", 4, material_path, issues)
        numeric_fields = ["specular_power", "specular_coefficient", "edge_size", "edge_flag"]
        integer_fields = ["edge_flag"]
        _validate_numeric_fields(
            material,
            numeric_fields,
            material_path,
            issues,
            integer_fields=integer_fields,
        )
        _validate_integer_range_field(
            material,
            "face_count",
            material_path,
            0,
            UINT32_MAX,
            issues,
            allow_none=True,
        )
        face_count = material.get("face_count")
        if "face_count" not in material or face_count is None:
            all_face_counts_specified = False
        elif not _is_integer(face_count) or not 0 <= face_count <= UINT32_MAX:
            has_invalid_face_count = True
        else:
            specified_total += face_count

        _validate_optional_reference(
            material,
            "texture_index",
            material_path,
            texture_count,
            issues,
            label="material texture index",
        )
        _validate_optional_reference(
            material,
            "sphere_texture_index",
            material_path,
            texture_count,
            issues,
            label="material sphere texture index",
        )
        _validate_integer_range_field(
            material,
            "sphere_mode",
            material_path,
            0,
            3,
            issues,
        )
        _validate_integer_range_field(
            material,
            "shared_toon_flag",
            material_path,
            0,
            1,
            issues,
        )
        _validate_integer_range_field(
            material,
            "draw_flag",
            material_path,
            0,
            0xFF,
            issues,
        )

        shared_toon_flag = material.get("shared_toon_flag", 0)
        if _is_integer(shared_toon_flag) and shared_toon_flag in (0, 1):
            if shared_toon_flag == 0:
                _validate_optional_reference(
                    material,
                    "toon_texture_index",
                    material_path,
                    texture_count,
                    issues,
                    label="material toon texture index",
                )
            else:
                if "toon_texture_index" not in material:
                    _issue(
                        issues,
                        "INPUT_INVALID",
                        _path_for_key(material_path, "toon_texture_index"),
                        "shared toon materials require toon_texture_index",
                    )
                else:
                    _validate_integer_range_field(
                        material,
                        "toon_texture_index",
                        material_path,
                        0,
                        9,
                        issues,
                    )

    if expected_index_count is None or has_invalid_face_count:
        return

    if specified_total > expected_index_count:
        _issue(
            issues,
            "REFERENCE_INVALID",
            "materials",
            "specified material face_count total "
            f"{specified_total} exceeds triangulated geometry index count "
            f"{expected_index_count}",
        )
        return

    if all_face_counts_specified and specified_total != expected_index_count:
        _issue(
            issues,
            "REFERENCE_INVALID",
            "materials",
            "material face_count total "
            f"{specified_total} does not match triangulated geometry index count "
            f"{expected_index_count}",
        )


def _effective_material_count(materials: Any) -> int:
    """Return the material count used for morph references by the writers."""
    if is_sequence(materials) and materials:
        return len(materials)
    return 1


def validate_model_data(
    model_data: Any,
    export_format: Optional[str] = None,
) -> ExportValidationReport:
    """Validate collector-shaped PMX model data.

    Args:
        model_data: Mapping containing ``vertices`` and ``faces``.
        export_format: Optional ``"pmx"`` format selector.

    Returns:
        A deterministic report.  A report with blocking issues must not be
        passed to a PMX writer.
    """
    normalized_format = export_format.lower().lstrip(".") if isinstance(export_format, str) else None
    if normalized_format not in (None, "pmx"):
        return ExportValidationReport(
            normalized_format,
            (
                ExportValidationIssue(
                    "EXPORT_OPTIONS_INVALID",
                    "fatal",
                    True,
                    "export_format",
                    f"model export format {normalized_format or 'empty'} is not supported",
                    details={"format": normalized_format or "empty"},
                ),
            ),
        )
    issues: List[ExportValidationIssue] = []

    if not isinstance(model_data, Mapping):
        _issue(issues, "INPUT_INVALID", "model_data", "model data must be a mapping")
        return ExportValidationReport(normalized_format, tuple(issues))

    _scan_non_finite_numbers(model_data, "", issues, set())
    _validate_text_fields(
        model_data,
        ("model_name", "model_name_english", "comment", "comment_english"),
        "",
        issues,
    )

    vertices = model_data.get("vertices")
    if not is_sequence(vertices):
        _issue(issues, "INPUT_INVALID", "vertices", "vertices must be a non-empty sequence")
        vertices = None
    elif not vertices:
        _issue(issues, "INPUT_INVALID", "vertices", "vertices must not be empty")

    faces = model_data.get("faces")
    if not is_sequence(faces):
        _issue(issues, "INPUT_INVALID", "faces", "faces must be a non-empty sequence")
        faces = None
    elif not faces:
        _issue(issues, "INPUT_INVALID", "faces", "faces must not be empty")

    bones_value = model_data.get("bones")
    bone_count = 1
    bones = None
    if bones_value is not None:
        if not is_sequence(bones_value):
            _issue(issues, "INPUT_INVALID", "bones", "explicit bones must be a non-empty sequence")
            bone_count = 0
        else:
            bones = bones_value
            bone_count = len(bones)
            if not bones:
                _issue(issues, "INPUT_INVALID", "bones", "explicit bones must not be empty")

    if vertices is not None:
        _validate_vertices(vertices, bone_count, normalized_format, issues)
    if faces is not None and vertices is not None:
        _validate_faces(faces, len(vertices), issues)
    if bones is not None:
        _validate_bones(bones, bone_count, issues)
    textures = _validate_textures(model_data.get("textures"), issues)
    texture_count = len(textures) if textures is not None else 0
    materials = model_data.get("materials")
    _validate_materials(
        materials,
        texture_count,
        issues,
        _expected_index_count(faces),
    )
    raw_rigid_bodies = model_data.get("rigid_bodies")
    morph_rigid_body_count = len(raw_rigid_bodies) if is_sequence(raw_rigid_bodies) else 0
    _validate_morphs(
        model_data.get("morphs"),
        len(vertices) if vertices is not None else 0,
        bone_count,
        _effective_material_count(materials),
        morph_rigid_body_count,
        issues,
    )
    _validate_unsupported_top_level_payloads(model_data, issues)

    display_frames = _optional_sequence(model_data.get("display_frames"), "display_frames", issues)
    rigid_bodies = _optional_sequence(model_data.get("rigid_bodies"), "rigid_bodies", issues)
    joints = _optional_sequence(model_data.get("joints"), "joints", issues)
    rigid_body_count = len(rigid_bodies) if rigid_bodies is not None else 0
    morphs = model_data.get("morphs")
    morph_count = len(morphs) if is_sequence(morphs) else 0
    if display_frames:
        _validate_display_frames(display_frames, bone_count, morph_count, issues)
    if rigid_bodies:
        _validate_rigid_bodies(rigid_bodies, bone_count, issues)
    if joints:
        if rigid_body_count == 0:
            _issue(
                issues,
                "INPUT_INVALID",
                "joints",
                "joints require at least one rigid body",
            )
        _validate_joints(joints, rigid_body_count, issues)

    return ExportValidationReport(normalized_format, tuple(issues))


# Explicit aliases keep the small module easy to discover for callers that
# use either the model-data or export-validation vocabulary.
validate_export_model = validate_model_data
ModelValidationIssue = ExportValidationIssue
ModelValidationReport = ExportValidationReport


__all__ = [
    "blocking_issue",
    "is_sequence",
    "AGGREGATION_DISCRIMINATORS",
    "EXPORT_VALIDATION_SCHEMA_VERSION",
    "ExportValidationAcknowledgementRequired",
    "ExportValidationError",
    "ExportValidationIssue",
    "ExportValidationIssueAggregation",
    "ExportValidationIssueGroup",
    "ExportValidationReport",
    "DEFAULT_MAX_DISPLAY_ISSUES",
    "ModelValidationIssue",
    "ModelValidationReport",
    "ensure_writer_safe_materials",
    "validate_export_model",
    "validate_model_data",
]
