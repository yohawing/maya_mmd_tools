"""One-operation export orchestration for UI and headless callers."""

from collections.abc import Mapping
from dataclasses import dataclass, field
import os
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple, Union

from ..actions.bake_timeline_vmd_export_action import ExportVmdRequest
from ..actions.export_model_action import ExportModelAction, ExportModelRequest
from ..actions.export_vpd_action import ExportVpdAction, ExportVpdRequest
from ..adapters.maya_vmd_prepare_backend import create_maya_bake_timeline_vmd_action
from ..core.exceptions import MMDExportException
from ..validation.export_validator import (
    ExportValidationAcknowledgementRequired,
    ExportValidationIssue,
    ExportValidationReport,
    structured_export_failure_report,
)
from ..validation.scene_preflight import ScenePreflight
from ..validation.report_artifacts import (
    ValidationReportArtifactPaths,
    write_validation_report_artifacts,
)
from ..validation.vmd_validator import VMD_EXPORT_BAKE_TIMELINE


STATE_EDITING = "Editing"
STATE_VALIDATING = "Validating"
STATE_BLOCKED = "Blocked"
STATE_READY = "Ready"
STATE_EXPORTING = "Exporting"
STATE_SUCCEEDED = "Succeeded"
STATE_FAILED = "Failed"
STATE_CANCELLED = "Cancelled"


@dataclass
class ExportRequest:
    """What to export. The extension of `file_path` picks the format: PMX, VMD or VPD.

    VPD holds the bone pose of the current frame. Morphs are exported only to PMX and VMD.

    Options:
        file_path (all): Output file. An existing one is replaced.
        model_root (all): Model root. Only camera exports can leave it out.
        export_format (all): pmx, vmd or vpd. Must match the extension; can be left out.
        require_model (all): Set False to export cameras without a model.
        source_path (all): Input file that must not be overwritten.
        validation_report_dir (PMX, VMD): Folder for the check report.
        validation_report_evidence (PMX, VMD): Extra facts to record in that report.
        authoring_semantics (PMX): auto uses the edited attributes; legacy does not.
        export_target (VMD): character, camera or camera+light. Default: character.
        export_strategy (VMD): bake_timeline (default) or, for cameras, preserve_keys.
        frame_range (VMD): First and last frame, inclusive. Not with preserve_keys.
        motion_scale (VMD): Movement is divided by this. Default: the scale the model was imported at.
        model_name (VMD): Model name in the header. Default: from the model.
        cameras (VMD): Nodes to export. Default: the tagged ones.
        lights (VMD): Nodes to export. Default: the tagged ones.
        reduce_constant_keys (VMD): Drop keys inside runs of equal values.
        model_file (VPD): Model file name in the header.
    """

    file_path: str
    model_root: Optional[str] = None
    export_format: Optional[str] = None
    require_model: bool = True
    source_path: Optional[str] = None
    validation_report_dir: Optional[str] = None
    validation_report_evidence: Optional[Mapping[str, Any]] = None
    authoring_semantics: str = "auto"
    export_target: Optional[str] = None
    export_strategy: Optional[str] = None
    frame_range: Optional[Tuple[int, int]] = None
    motion_scale: Optional[float] = None
    model_name: Optional[str] = None
    cameras: Optional[Sequence[str]] = None
    lights: Optional[Sequence[str]] = None
    reduce_constant_keys: bool = True
    model_file: Optional[str] = None


@dataclass
class ExportResult:
    """Outcome of a check or an export. `state` is Ready, Blocked, Succeeded, Failed or Cancelled."""

    state: str
    report: ExportValidationReport
    metadata: Dict[str, Any]
    payload: Any = None
    action_result: Any = None
    error: Optional[Exception] = None
    phase_timings: Dict[str, float] = field(default_factory=dict)
    active_phase: Optional[str] = None
    completed_phases: List[str] = field(default_factory=list)
    validation_report_artifacts: Optional[ValidationReportArtifactPaths] = None

    @property
    def succeeded(self) -> bool:
        """Return whether the file was written, verified and put in place. False after `Exporter.validate`."""

        return self.state == STATE_SUCCEEDED

    @property
    def issues(self) -> List[ExportValidationIssue]:
        """Return every reported issue as a list, blocking ones included."""

        return list(self.report.issues)


def _combine_reports(
    first: ExportValidationReport,
    second: Optional[ExportValidationReport],
    *,
    export_format: Optional[str],
    export_strategy: str,
) -> ExportValidationReport:
    """Merge scene and action findings without changing their order."""

    if second is None or not second.issues:
        return first
    return first.merged_with(
        second,
        export_format=export_format,
        mode=export_strategy,
    )


def _collect_failure_report(
    export_format: Optional[str], export_strategy: str, error: Exception
) -> ExportValidationReport:
    """Keep a collector failure diagnosable without losing its lower report."""

    wrapper = ExportValidationIssue(
        "COLLECTION_FAILED",
        "fatal",
        True,
        "collector",
        f"scene collector failed: {type(error).__name__}: {error}",
        details={
            "phase": "collection",
            "exception_type": type(error).__name__,
            "aggregation_discriminator": "collection",
        },
    )
    lower = structured_export_failure_report(error, export_format, mode=export_strategy)
    if lower is not None and any(issue.code == wrapper.code for issue in lower.issues):
        return lower
    wrapper_report = ExportValidationReport(
        export_format, (wrapper,), mode=export_strategy
    )
    if lower is None:
        return wrapper_report
    return wrapper_report.merged_with(
        lower,
        export_format=export_format,
        mode=export_strategy,
    )


def _report_output_failure(
    report: ExportValidationReport,
    error: Exception,
    *,
    export_format: Optional[str],
    export_strategy: str,
) -> ExportValidationReport:
    """Expose an unreported output failure in the validation console."""

    if report.is_blocking or any(issue.code == "OUTPUT_WRITE_FAILED" for issue in report.issues):
        return report
    failure = ExportValidationReport(
        export_format,
        (
            ExportValidationIssue(
                "OUTPUT_WRITE_FAILED",
                "fatal",
                True,
                "file_path",
                "export output could not be written: "
                f"{type(error).__name__}: {error}. "
                "Choose a writable output path and verify its permissions and length.",
                details={
                    "phase": "write",
                    "exception_type": type(error).__name__,
                    "aggregation_discriminator": "write",
                },
            ),
        ),
        mode=export_strategy,
    )
    return _combine_reports(
        report, failure, export_format=export_format, export_strategy=export_strategy
    )


def _scene_report_for_control_rig(
    report: ExportValidationReport, options: Mapping[str, Any], action: Any
) -> ExportValidationReport:
    """Allow ownership paths the one-shot action can collect safely."""

    export_format = str(options.get("export_format") or "").lower()
    if export_format not in {"vmd", "vpd"}:
        return report
    strategy = str(options.get("export_strategy") or "").lower()
    if (
        export_format == "vmd"
        and strategy != VMD_EXPORT_BAKE_TIMELINE
    ) or (export_format == "vpd" and strategy != "current_pose"):
        return report
    can_collect = getattr(action, "can_prepare_for_collection", None)
    if not callable(can_collect):
        return report
    try:
        if not bool(can_collect(options)):
            return report
    except Exception:
        return report
    return report.filtered(
        lambda issue: not (
                issue.code == "OWNERSHIP_CONFLICT"
                and issue.details.get("owner") == "control_rig"
            ),
    )


class _PhaseTracker:
    """Record only phases that actually crossed an export boundary."""

    def __init__(self) -> None:
        self._started = time.perf_counter()
        self._phase_started: Optional[float] = None
        self.active_phase: Optional[str] = None
        self.timings: Dict[str, float] = {}
        self.completed: List[str] = []

    def transition(self, phase: str, started: bool) -> None:
        if started:
            if self.active_phase is not None:
                # A failed boundary deliberately has no completion marker.
                # Cleanup is still a real later boundary and must never be
                # prevented from removing the private sibling.
                self.active_phase = None
                self._phase_started = None
            self.active_phase = phase
            self._phase_started = time.perf_counter()
            return
        if self.active_phase != phase or self._phase_started is None:
            return
        self.timings[phase] = round(time.perf_counter() - self._phase_started, 6)
        self.completed.append(phase)
        self.active_phase = None
        self._phase_started = None

    def attach(self, result: ExportResult) -> ExportResult:
        result.phase_timings = dict(
            self.timings, total=round(time.perf_counter() - self._started, 6)
        )
        result.active_phase = self.active_phase
        result.completed_phases = list(self.completed)
        return result


class Exporter:
    """Check the scene, then export it. Problems found are reported in the result; errors while reading the scene can be raised."""

    def __init__(
        self,
        *,
        scene_preflight: Optional[ScenePreflight] = None,
        scene_service: Any = None,
        model_action: Optional[ExportModelAction] = None,
        vmd_action: Any = None,
        vpd_action: Any = None,
    ):
        self.model_action = model_action or ExportModelAction()
        self.vmd_action = (
            create_maya_bake_timeline_vmd_action() if vmd_action is None else vmd_action
        )
        self.vpd_action = vpd_action or ExportVpdAction()
        self.scene_preflight = scene_preflight or ScenePreflight(scene_service=scene_service)

    @staticmethod
    def _options(request: ExportRequest) -> Dict[str, Any]:
        """Return the settings passed to preflight and the actions, without the unset ones."""

        options = {name: value for name, value in vars(request).items() if value is not None}
        if "model_root" in options:
            options["current_model_root"] = options.pop("model_root")
        export_format = str(
            options.get("export_format") or Path(request.file_path).suffix.lstrip(".")
        ).lower().lstrip(".")
        if export_format == "vmd":
            options["export_format"] = "vmd"
            export_target = str(options.get("export_target") or "character").lower()
            if export_target in {"camera", "camera+light"}:
                options.setdefault("export_strategy", VMD_EXPORT_BAKE_TIMELINE)
            else:
                options["export_strategy"] = VMD_EXPORT_BAKE_TIMELINE
        elif export_format == "vpd":
            options["export_format"] = "vpd"
            options["export_strategy"] = "current_pose"
        return options

    @staticmethod
    def _target_options(options: Mapping[str, Any], metadata: Mapping[str, Any]) -> Dict[str, Any]:
        enriched = dict(options)
        if enriched.get("current_model_root"):
            enriched["target_model"] = str(enriched["current_model_root"])
        for name in ("target_identity", "scene_revision"):
            if metadata.get(name) is not None:
                enriched[name] = metadata[name]
        return enriched

    @staticmethod
    def _emit_stage(stage_callback: Optional[Callable[[str], None]], stage: str) -> None:
        if not callable(stage_callback):
            return
        try:
            stage_callback(stage)
        except Exception:
            return

    @staticmethod
    def _write_vmd_report(
        request: ExportRequest,
        options: Mapping[str, Any],
        metadata: Mapping[str, Any],
        report: ExportValidationReport,
    ) -> Optional[ValidationReportArtifactPaths]:
        """Persist the terminal one-shot VMD report when evidence was requested."""

        report_directory = options.get("validation_report_dir")
        if report_directory in (None, ""):
            return None
        configured_evidence = options.get("validation_report_evidence") or {}
        if not isinstance(configured_evidence, Mapping):
            raise TypeError("validation_report_evidence must be a mapping")
        evidence = dict(configured_evidence)
        evidence.setdefault("target_path", str(Path(request.file_path).resolve(strict=False)))
        return write_validation_report_artifacts(
            report,
            report_directory,
            target_identity=options.get("target_identity", metadata.get("target_identity")),
            provenance=options.get(
                "validation_report_provenance", "Exporter one-shot VMD"
            ),
            evidence=evidence,
        )

    def _scene_preflight(self, request: ExportRequest):
        options = self._options(request)
        scene = self.scene_preflight.run(options)
        metadata = dict(scene.metadata)
        # The options name the model only as ``current_model_root``.  The
        # production VMD backend requires the equivalent ``target_model`` at
        # every action boundary, including this read-only Control Rig
        # capability check.  Use the same enriched options that collection
        # receives so EDIT / CONTROL_OWNED does not remain falsely blocked.
        action_options = self._target_options(options, metadata)
        action = self.vpd_action if metadata.get("format") == "vpd" else self.vmd_action
        report = _scene_report_for_control_rig(scene.report, action_options, action)
        return options, metadata, report

    def _collect_model(self, options: Mapping[str, Any]) -> Any:
        collector = getattr(self.model_action, "_collector", None)
        if collector is None:
            raise ValueError("model export requires a collector")
        return collector(dict(options))

    def validate(
        self,
        request: ExportRequest,
        *,
        stage_callback: Optional[Callable[[str], None]] = None,
    ) -> ExportResult:
        """Check the scene without writing anything. The state is Ready or Blocked.

        VMD and VPD motion is read only by `export`, which can still find problems in it.
        """

        self._emit_stage(stage_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or "model"
        if report.is_blocking:
            self._emit_stage(stage_callback, "report_ready")
            return ExportResult(STATE_BLOCKED, report, metadata)
        if export_format != "pmx":
            self._emit_stage(stage_callback, "report_ready")
            return ExportResult(STATE_READY, report, metadata)
        try:
            self._emit_stage(stage_callback, "payload_collection")
            payload = self._collect_model(self._target_options(options, metadata))
            validator = getattr(self.model_action, "_validator", None)
            if not callable(validator):
                raise ValueError("model action does not expose a validator")
            payload_report = validator(payload, export_format)
        except Exception as exc:
            report = _combine_reports(
                report,
                _collect_failure_report(export_format, strategy, exc),
                export_format=export_format,
                export_strategy=strategy,
            )
            self._emit_stage(stage_callback, "report_ready")
            return ExportResult(STATE_BLOCKED, report, metadata, error=exc)
        report = _combine_reports(
            report, payload_report, export_format=export_format, export_strategy=strategy
        )
        self._emit_stage(stage_callback, "report_ready")
        return ExportResult(
            STATE_BLOCKED if report.is_blocking else STATE_READY,
            report,
            metadata,
            payload=payload,
        )

    def prepare_vmd(
        self,
        request: ExportRequest,
        *,
        acknowledge_warnings: bool = False,
        warning_callback: Optional[Callable[[ExportValidationReport], bool]] = None,
        stage_callback: Optional[Callable[[str], None]] = None,
    ) -> ExportResult:
        """Synchronously complete one VMD export and return its terminal result.

        This retained headless seam deliberately prepares no reusable payload,
        token, watch, or temporary file.  It is the VMD half of ``export()``
        and returns only after the one-shot action has published or cleaned up.
        """

        tracker = _PhaseTracker()
        self._emit_stage(stage_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or VMD_EXPORT_BAKE_TIMELINE

        def finish(result: ExportResult) -> ExportResult:
            result = tracker.attach(result)
            if result.action_result is not None:
                artifacts = getattr(
                    result.action_result, "validation_report_artifacts", None
                )
                result.validation_report_artifacts = artifacts
                return result
            try:
                artifacts = self._write_vmd_report(request, options, metadata, result.report)
            except Exception as exc:
                result.state = STATE_FAILED
                result.error = exc
                result.report = _report_output_failure(
                    result.report,
                    exc,
                    export_format=export_format,
                    export_strategy=strategy,
                )
                artifacts = None
            result.validation_report_artifacts = artifacts
            return result

        if export_format != "vmd":
            raise ValueError("prepare_vmd requires a VMD export request")
        if report.is_blocking:
            self._emit_stage(stage_callback, "report_ready")
            return finish(ExportResult(STATE_BLOCKED, report, metadata))

        try:
            execute_one_shot = getattr(self.vmd_action, "execute_one_shot", None)
            if not callable(execute_one_shot):
                raise ValueError("VMD export requires a one-shot Bake Timeline action")
            self._emit_stage(stage_callback, "payload_collection")
            action_options = self._target_options(options, metadata)

            def phase_callback(name: str, started: bool) -> None:
                tracker.transition(name, started)
                if not started:
                    return
                if name in {"encode", "flush"}:
                    self._emit_stage(stage_callback, "writer")
                elif name in {"output_verify", "warning_decision", "replace", "cleanup"}:
                    self._emit_stage(stage_callback, "report_ready")

            action_result = execute_one_shot(
                ExportVmdRequest(request.file_path, action_options),
                acknowledge_warnings=acknowledge_warnings,
                warning_callback=warning_callback,
                phase_callback=phase_callback,
                initial_report=report,
            )
        except Exception as exc:
            report = _report_output_failure(
                report, exc, export_format=export_format, export_strategy=strategy
            )
            return finish(
                ExportResult(STATE_FAILED, report, metadata, error=exc)
            )

        action_report = getattr(action_result, "validation_report", None)
        if isinstance(action_report, ExportValidationReport):
            report = action_report
        action_error = getattr(action_result, "error", None)
        succeeded = bool(getattr(action_result, "succeeded", False)) and action_error is None
        warning_declined = isinstance(action_error, ExportValidationAcknowledgementRequired)
        if not succeeded and action_error is not None and not warning_declined:
            report = _report_output_failure(
                report, action_error, export_format=export_format, export_strategy=strategy
            )
        self._emit_stage(stage_callback, "report_ready")
        return finish(
            ExportResult(
                STATE_SUCCEEDED
                if succeeded
                else (STATE_BLOCKED if warning_declined else STATE_FAILED),
                report,
                metadata,
                action_result=action_result,
                error=action_error,
            )
        )

    def export(
        self,
        request: ExportRequest,
        *,
        acknowledge_warnings: bool = False,
        warning_callback: Optional[Callable[[ExportValidationReport], bool]] = None,
        stage_callback: Optional[Callable[[str], None]] = None,
        cancel_requested: Optional[Callable[[], bool]] = None,
    ) -> ExportResult:
        """Write the file, replacing an existing one. Set `acknowledge_warnings` to continue past warnings.

        Only VPD exports check `cancel_requested`.
        """

        if self._options(request).get("export_format") == "vmd":
            return self.prepare_vmd(
                request,
                acknowledge_warnings=acknowledge_warnings,
                warning_callback=warning_callback,
                stage_callback=stage_callback,
            )

        tracker = _PhaseTracker()
        self._emit_stage(stage_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or "model"
        if report.is_blocking:
            self._emit_stage(stage_callback, "report_ready")
            return tracker.attach(ExportResult(STATE_BLOCKED, report, metadata))

        action_result = None
        try:
            action_options = self._target_options(options, metadata)
            if acknowledge_warnings:
                action_options["ack_warnings"] = True
            action_options["_warning_callback"] = warning_callback
            if export_format == "pmx":
                action_options["_phase_callback"] = tracker.transition
                self._emit_stage(stage_callback, "payload_collection")
                tracker.transition("collect", True)
                try:
                    action_options["model_data"] = self._collect_model(action_options)
                except Exception:
                    raise
                else:
                    tracker.transition("collect", False)
                self._emit_stage(stage_callback, "writer")
                action_result = self.model_action.execute(
                    ExportModelRequest(request.file_path, action_options)
                )
            elif export_format == "vpd":
                self._emit_stage(stage_callback, "payload_collection")

                def phase_callback(name: str, started: bool) -> None:
                    tracker.transition(name, started)
                    if not started:
                        return
                    if name in {"encode", "flush"}:
                        self._emit_stage(stage_callback, "writer")
                    elif name in {"output_verify", "replace", "cleanup"}:
                        self._emit_stage(stage_callback, "report_ready")

                action_options["_phase_callback"] = phase_callback
                action_options["_cancel_requested"] = cancel_requested
                action_result = self.vpd_action.execute(
                    ExportVpdRequest(request.file_path, action_options)
                )
            else:
                return tracker.attach(ExportResult(STATE_BLOCKED, report, metadata))
        except Exception as exc:
            report = _report_output_failure(
                report, exc, export_format=export_format, export_strategy=strategy
            )
            return tracker.attach(
                ExportResult(STATE_FAILED, report, metadata, error=exc)
            )

        report = _combine_reports(
            report,
            getattr(action_result, "validation_report", None),
            export_format=export_format,
            export_strategy=strategy,
        )
        action_error = getattr(action_result, "error", None)
        cancelled = bool(getattr(action_result, "cancelled", False))
        succeeded = bool(getattr(action_result, "succeeded", False)) and action_error is None
        if not succeeded and action_error is not None and not cancelled:
            report = _report_output_failure(
                report, action_error, export_format=export_format, export_strategy=strategy
            )
        self._emit_stage(stage_callback, "report_ready")
        return tracker.attach(
            ExportResult(
                STATE_SUCCEEDED if succeeded else (STATE_CANCELLED if cancelled else STATE_FAILED),
                report,
                metadata,
                action_result=action_result,
                error=action_error,
            )
        )


_MAX_REASONS = 5


def _export(request: ExportRequest, suffix: str, acknowledge_warnings: bool = False) -> ExportResult:
    """Run one export and raise when no file was written."""

    path = request.file_path
    if Path(path).suffix.lower() != suffix:
        raise MMDExportException(f"Not a {suffix} file name: {path}")
    try:
        result = Exporter().export(request, acknowledge_warnings=acknowledge_warnings)
    except Exception as exc:
        raise MMDExportException(f"Failed to export {path}: {exc}") from exc
    if result.succeeded:
        return result
    only_warnings = isinstance(result.error, ExportValidationAcknowledgementRequired)
    issues = result.error.report.warning_issues if only_warnings else [item for item in result.issues if item.blocking]
    reasons = list(dict.fromkeys(issue.reason for issue in issues)) or [str(result.error or result.state)]
    message = f"Failed to export {path}: " + "; ".join(reasons[:_MAX_REASONS])
    if len(reasons) > _MAX_REASONS:
        message += f"; and {len(reasons) - _MAX_REASONS} more"
    if only_warnings:
        message += ". These are only warnings: pass acknowledge_warnings=True to write the file anyway"
    raise MMDExportException(message, result) from result.error


def export_model(
    path: Union[str, "os.PathLike[str]"],
    model_root: str,
    *,
    acknowledge_warnings: bool = False,
    report_dir: Optional[str] = None,
) -> ExportResult:
    """Write a model to a PMX file, replacing an existing one.

    Set ``acknowledge_warnings`` to write the file despite warnings. ``report_dir`` is a folder for the check report.

    Raises:
        MMDExportException: The file was not written. ``result`` holds the details.
    """
    request = ExportRequest(os.fspath(path), model_root, validation_report_dir=report_dir)
    return _export(request, ".pmx", acknowledge_warnings)


def export_vmd(
    path: Union[str, "os.PathLike[str]"],
    model_root: Optional[str] = None,
    *,
    export_target: Optional[str] = None,
    export_strategy: Optional[str] = None,
    frame_range: Optional[Tuple[int, int]] = None,
    motion_scale: Optional[float] = None,
    model_name: Optional[str] = None,
    cameras: Optional[Sequence[str]] = None,
    lights: Optional[Sequence[str]] = None,
    reduce_constant_keys: bool = True,
    acknowledge_warnings: bool = False,
    report_dir: Optional[str] = None,
) -> ExportResult:
    """Write the motion of a model, or of the camera and light, to a VMD file, replacing an existing one.

    ``export_target`` is ``character``, ``camera`` or ``camera+light``. The default is ``character`` with ``model_root`` and
    ``camera`` without it. ``frame_range`` is the first and last frame, inclusive; None writes from the first to the last key.
    Movement is divided by ``motion_scale``; None uses the scale the model was imported at. An imported MMD camera
    always uses its own import scale.
    ``cameras`` and ``lights`` default to the MMD ones. ``export_strategy`` is ``bake_timeline``, which samples every
    frame, or ``preserve_keys``, which writes the keys of an MMD camera as they are and cannot be used with a character
    or ``frame_range``.
    Set ``acknowledge_warnings`` to write the file despite warnings. ``report_dir`` is a folder for the check report.

    Raises:
        MMDExportException: The file was not written. ``result`` holds the details.
    """
    export_target = export_target or ("character" if model_root else "camera")
    request = ExportRequest(
        os.fspath(path),
        model_root,
        require_model=export_target == "character",
        validation_report_dir=report_dir,
        export_target=export_target,
        export_strategy=export_strategy,
        frame_range=frame_range,
        motion_scale=motion_scale,
        model_name=model_name,
        cameras=cameras,
        lights=lights,
        reduce_constant_keys=reduce_constant_keys,
    )
    return _export(request, ".vmd", acknowledge_warnings)


def export_vpd(
    path: Union[str, "os.PathLike[str]"],
    model_root: str,
    *,
    model_file: Optional[str] = None,
) -> ExportResult:
    """Write the bone pose of the current frame to a VPD file, replacing an existing one.

    ``model_file`` is the model file name stored in the header.

    Raises:
        MMDExportException: The file was not written. ``result`` holds the details.
    """
    return _export(ExportRequest(os.fspath(path), model_root, model_file=model_file), ".vpd")


__all__ = [
    "ExportRequest",
    "ExportResult",
    "Exporter",
    "export_model",
    "export_vmd",
    "export_vpd",
    "STATE_BLOCKED",
    "STATE_CANCELLED",
    "STATE_EDITING",
    "STATE_EXPORTING",
    "STATE_FAILED",
    "STATE_READY",
    "STATE_SUCCEEDED",
    "STATE_VALIDATING",
]
