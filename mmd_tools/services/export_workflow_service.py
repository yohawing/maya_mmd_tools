"""One-operation export orchestration for UI and headless callers."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
import time
from typing import Any, Callable, Dict, List, Optional

from ..validation.option_keys import unknown_option_error
from ..actions.export_model_action import ExportModelAction, ExportModelRequest
from ..actions.export_vpd_action import ExportVpdAction, ExportVpdRequest
from ..adapters.maya_vmd_prepare_backend import create_maya_bake_timeline_vmd_action
from ..validation.export_validator import (
    ExportValidationAcknowledgementRequired,
    ExportValidationIssue,
    ExportValidationReport,
    blocking_issue,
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


PUBLIC_OPTIONS = frozenset({
    "export_format", "current_model_root", "require_target", "export_target", "export_strategy",
    "frame_range", "start_frame", "end_frame", "motion_scale", "model_name", "cameras", "lights",
    "bake_timeline_exact_run_reduction", "authoring_semantics", "model_file",
    "validation_report_dir", "source_path",
})
INTERNAL_OPTIONS = frozenset({
    "file_path", "require_current_model", "target_model", "model_root", "target_mesh",
    "export_mesh", "mesh", "target", "_selected_target", "frame_start", "frame_end", "frame_step",
    "joints", "blend_shapes", "bone_bind_poses", "model_data", "maya_data", "vpd_data",
    "scene_revision", "source_scene", "target_identity", "scene_session_id", "session_id",
    "target_uuid", "target_id", "uuid", "canonical_identity", "identity",
    "dependency_closure_fingerprint", "closure_fingerprint", "vmd_model_name",
    "validation_snapshot", "expected_payload_fingerprint", "validation_report_evidence",
    "validation_report_provenance", "verify_mmd_anim", "mmd_anim_cli", "mmd_anim_timeout",
    "verify_mmd_anim_binding", "mmd_anim_binding_expected_counts", "mmd_anim_binding_motion_path",
    "mmd_anim_binding_root", "mmd_anim_binding_library", "mmd_anim_binding_frame", "ack_warnings",
    "_warning_callback", "_phase_callback", "_cancel_requested",
})


@dataclass
class ExportWorkflowRequest:
    """書き出し要求。末尾2引数は内部データ用なので省略する。

    Args:
        file_path: ファイル名を含むパス。
        options: 操作ごとに用意する辞書。既定値を使う場合も`{}`を渡します。
        model_data: 内部用。省略してください。
        animation_data: 内部用。省略してください。

    Options:
        export_format (str, 拡張子): pmx、vmd、vpd。出力先と一致させる
        current_model_root (str, 未指定): モデルルートのフルパス。キャラクターVMDには必須。PMX・VPDでも対象を明示できる
        require_target (bool, True): 事前検査で対象を必須にする。モデルなしのカメラ出力ではFalseにする
        export_target (str, character): VMDの対象。character、camera、camera+light。省略時はタグ付きトラックも探索するため、モデルだけならcharacterを明示する
        export_strategy (str, 形式に依存): VMDはbake_timeline。カメラ系ではpreserve_keysも選べる。VPDはcurrent_pose固定。PMXでは指定不要
        frame_range (tuple[int, int], 自動): VMDのベイク範囲（両端を含み、0≦開始≦終了）。preserve_keysでは指定不可
        start_frame (int, 未指定): frame_rangeを省略した場合の開始。end_frameと対で指定する
        end_frame (int, 未指定): 同じ範囲の終了
        motion_scale (float, 1.0): VMDの移動量の換算倍率。0は1.0として扱う
        model_name (str, 自動取得): VMDヘッダーのモデル名
        cameras (list[str], 自動検出): VMDのカメラ。カメラ出力ではタグ付き1台、なければ選択中の1台を使う
        lights (list[str], タグから検出): VMDの照明ノード
        bake_timeline_exact_run_reduction (bool, True): VMDベイクで同じ値が連続するキーを削減する
        authoring_semantics (str, auto): PMXで編集用の属性を反映するauto、従来の収集結果を使うlegacy
        model_file (str, 空文字列): VPDのモデルファイル名
        validation_report_dir (str, None): PMX・VMDの検査レポート保存先
        source_path (str, 未指定): 出力先との一致を検査する入力パス
    """

    file_path: str
    options: Dict[str, Any]
    model_data: Any = None
    animation_data: Any = None


@dataclass
class ExportWorkflowResult:
    """検査または書き出しの結果。

    Attributes:
        state: 検査通過はReady、検査で停止するとBlocked、実行成功はSucceeded、失敗はFailed、キャンセルはCancelled。
        succeeded: 書き込み、検証、ファイルの置換が成功したSucceededのときだけ真。
        report: 通常のワークフローではNoneになりません。`issues`はExportValidationIssueのタプルです。
        warnings: `report.issues`をリストにしたもの。阻止理由も含みます。
        metadata: 検査情報の辞書。
        error: 処理中の例外。なければNone。
    """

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
        """書き込み、検証、ファイルの置換がすべて成功したかどうかを返します。"""

        return self.state == STATE_SUCCEEDED

    @property
    def warnings(self):
        """阻止理由を含む指摘をリストで返します。"""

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

    def attach(self, result: ExportWorkflowResult) -> ExportWorkflowResult:
        result.phase_timings = dict(
            self.timings, total=round(time.perf_counter() - self._started, 6)
        )
        result.active_phase = self.active_phase
        result.completed_phases = list(self.completed)
        return result


class ExportWorkflowService:
    """シーンを事前検査し、形式ごとの書き出しを実行します。VMDでは既定でBake Timelineを使い、書き出し時にMaya側を初期化します。注入したアクションはそのまま使います。"""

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
    def _invalid_options(request: ExportWorkflowRequest) -> Optional[ExportWorkflowResult]:
        error = unknown_option_error(request.options, PUBLIC_OPTIONS, INTERNAL_OPTIONS)
        if error is None:
            return None
        issue = blocking_issue("EXPORT_OPTIONS_INVALID", "options", str(error))
        return ExportWorkflowResult(
            STATE_BLOCKED, ExportValidationReport(None, (issue,)), {}, error=error
        )

    @staticmethod
    def _options(request: ExportWorkflowRequest) -> Dict[str, Any]:
        options = dict(request.options or {})
        options.setdefault("file_path", request.file_path)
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
        if metadata.get("format") in {"pmx", "vmd", "vpd"} and enriched.get("current_model_root"):
            enriched["target_model"] = str(enriched["current_model_root"])
        if metadata.get("target_identity") is not None:
            enriched.setdefault("target_identity", metadata["target_identity"])
        if metadata.get("scene_revision") is not None:
            enriched.setdefault("scene_revision", metadata["scene_revision"])
        return enriched

    @staticmethod
    def _emit_progress(progress_callback: Optional[Callable[[str], None]], stage: str) -> None:
        if not callable(progress_callback):
            return
        try:
            progress_callback(stage)
        except Exception:
            return

    @staticmethod
    def _write_vmd_report(
        request: ExportWorkflowRequest,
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
                "validation_report_provenance", "ExportWorkflowService one-shot VMD"
            ),
            evidence=evidence,
        )

    def _scene_preflight(self, request: ExportWorkflowRequest):
        options = self._options(request)
        scene = self.scene_preflight.run(options)
        metadata = dict(scene.metadata)
        # GUI requests intentionally name only ``current_model_root``.  The
        # production VMD backend requires the equivalent ``target_model`` at
        # every action boundary, including this read-only Control Rig
        # capability check.  Use the same enriched options that collection
        # receives so EDIT / CONTROL_OWNED does not remain falsely blocked.
        action_options = self._target_options(options, metadata)
        action = self.vpd_action if metadata.get("format") == "vpd" else self.vmd_action
        report = _scene_report_for_control_rig(scene.report, action_options, action)
        return options, metadata, report

    def _collect_model(self, request: ExportWorkflowRequest, options: Mapping[str, Any]) -> Any:
        if request.model_data is not None:
            return request.model_data
        for option_name in ("model_data", "maya_data"):
            if options.get(option_name) is not None:
                return options[option_name]
        collector = getattr(self.model_action, "_collector", None)
        if collector is None:
            raise ValueError("model export requires model_data or a collector")
        return collector(dict(options))

    def validate(
        self,
        request: ExportWorkflowRequest,
        *,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> ExportWorkflowResult:
        """読み取り専用。シーンを検査し、PMXではモデルデータも収集・検査する。状態はReadyまたはBlocked。事前検査の例外は呼び出し側に伝わることがあります。

        Args:
            request: 書き出し要求。
            progress_callback: 工程名を文字列で受け取る関数。

        Returns:
            検査レポートと状態を含む結果。
        """

        invalid = self._invalid_options(request)
        if invalid is not None:
            return invalid
        self._emit_progress(progress_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or "model"
        if report.is_blocking:
            self._emit_progress(progress_callback, "report_ready")
            return ExportWorkflowResult(STATE_BLOCKED, report, metadata)
        if export_format != "pmx":
            self._emit_progress(progress_callback, "report_ready")
            return ExportWorkflowResult(STATE_READY, report, metadata)
        try:
            self._emit_progress(progress_callback, "payload_collection")
            payload = self._collect_model(request, self._target_options(options, metadata))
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
            self._emit_progress(progress_callback, "report_ready")
            return ExportWorkflowResult(STATE_BLOCKED, report, metadata, error=exc)
        report = _combine_reports(
            report, payload_report, export_format=export_format, export_strategy=strategy
        )
        self._emit_progress(progress_callback, "report_ready")
        return ExportWorkflowResult(
            STATE_BLOCKED if report.is_blocking else STATE_READY,
            report,
            metadata,
            payload=payload,
        )

    def prepare_vmd(
        self,
        request: ExportWorkflowRequest,
        *,
        acknowledge_warnings: bool = False,
        warning_callback: Optional[Callable[[ExportValidationReport], bool]] = None,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> ExportWorkflowResult:
        """Synchronously complete one VMD export and return its terminal result.

        This retained headless seam deliberately prepares no reusable payload,
        token, watch, or temporary file.  It is the VMD half of ``execute()``
        and returns only after the one-shot action has published or cleaned up.
        """

        invalid = self._invalid_options(request)
        if invalid is not None:
            return invalid
        tracker = _PhaseTracker()
        self._emit_progress(progress_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or VMD_EXPORT_BAKE_TIMELINE

        def finish(result: ExportWorkflowResult) -> ExportWorkflowResult:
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
            self._emit_progress(progress_callback, "report_ready")
            return finish(ExportWorkflowResult(STATE_BLOCKED, report, metadata))

        try:
            execute_one_shot = getattr(self.vmd_action, "execute_one_shot", None)
            if not callable(execute_one_shot):
                raise ValueError("VMD export requires a one-shot Bake Timeline action")
            self._emit_progress(progress_callback, "payload_collection")
            action_options = self._target_options(options, metadata)

            def phase_callback(name: str, started: bool) -> None:
                tracker.transition(name, started)
                if not started:
                    return
                if name in {"encode", "flush"}:
                    self._emit_progress(progress_callback, "writer")
                elif name in {"output_verify", "warning_decision", "replace", "cleanup"}:
                    self._emit_progress(progress_callback, "report_ready")

            action_result = execute_one_shot(
                ExportWorkflowRequest(
                    request.file_path,
                    action_options,
                    animation_data=request.animation_data,
                ),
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
                ExportWorkflowResult(STATE_FAILED, report, metadata, error=exc)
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
        self._emit_progress(progress_callback, "report_ready")
        return finish(
            ExportWorkflowResult(
                STATE_SUCCEEDED
                if succeeded
                else (STATE_BLOCKED if warning_declined else STATE_FAILED),
                report,
                metadata,
                action_result=action_result,
                error=action_error,
            )
        )

    def execute(
        self,
        request: ExportWorkflowRequest,
        *,
        acknowledge_warnings: bool = False,
        warning_callback: Optional[Callable[[ExportValidationReport], bool]] = None,
        progress_callback: Optional[Callable[[str], None]] = None,
    ) -> ExportWorkflowResult:
        """PMXモデル、VMDモーションまたは現在のVPDポーズをファイルに書く。VMDのサンプリングではシーンの時刻が一時的に変わり得る。事前検査の例外は呼び出し側に伝わることがあります。処理は同期的に完了し、一時データは持ち越しません。

        Args:
            request: 書き出し要求。
            acknowledge_warnings: Trueで警告を事前承認します。
            warning_callback: PMX・VMDの検査レポートを受け取り、承認する場合は真を返す関数。
            progress_callback: 工程名を文字列で受け取る関数。

        Returns:
            検査レポートと状態を含む結果。
        """

        if self._options(request).get("export_format") == "vmd":
            return self.prepare_vmd(
                request,
                acknowledge_warnings=acknowledge_warnings,
                warning_callback=warning_callback,
                progress_callback=progress_callback,
            )

        invalid = self._invalid_options(request)
        if invalid is not None:
            return invalid
        tracker = _PhaseTracker()
        self._emit_progress(progress_callback, "scene_preflight")
        options, metadata, report = self._scene_preflight(request)
        export_format = metadata.get("format")
        strategy = metadata.get("export_strategy") or "model"
        if report.is_blocking:
            self._emit_progress(progress_callback, "report_ready")
            return tracker.attach(ExportWorkflowResult(STATE_BLOCKED, report, metadata))

        action_result = None
        try:
            action_options = self._target_options(options, metadata)
            if acknowledge_warnings:
                action_options["ack_warnings"] = True
            action_options["_warning_callback"] = warning_callback
            if export_format == "pmx":
                action_options["_phase_callback"] = tracker.transition
                self._emit_progress(progress_callback, "payload_collection")
                tracker.transition("collect", True)
                try:
                    action_options["model_data"] = self._collect_model(request, action_options)
                except Exception:
                    raise
                else:
                    tracker.transition("collect", False)
                self._emit_progress(progress_callback, "writer")
                action_result = self.model_action.execute(
                    ExportModelRequest(request.file_path, action_options)
                )
            elif export_format == "vpd":
                self._emit_progress(progress_callback, "payload_collection")

                def phase_callback(name: str, started: bool) -> None:
                    tracker.transition(name, started)
                    if not started:
                        return
                    if name in {"encode", "flush"}:
                        self._emit_progress(progress_callback, "writer")
                    elif name in {"output_verify", "replace", "cleanup"}:
                        self._emit_progress(progress_callback, "report_ready")

                action_options["_phase_callback"] = phase_callback
                action_result = self.vpd_action.execute(
                    ExportVpdRequest(request.file_path, action_options)
                )
            else:
                return tracker.attach(ExportWorkflowResult(STATE_BLOCKED, report, metadata))
        except Exception as exc:
            report = _report_output_failure(
                report, exc, export_format=export_format, export_strategy=strategy
            )
            return tracker.attach(
                ExportWorkflowResult(STATE_FAILED, report, metadata, error=exc)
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
        self._emit_progress(progress_callback, "report_ready")
        return tracker.attach(
            ExportWorkflowResult(
                STATE_SUCCEEDED if succeeded else (STATE_CANCELLED if cancelled else STATE_FAILED),
                report,
                metadata,
                action_result=action_result,
                error=action_error,
            )
        )


__all__ = [
    "ExportWorkflowRequest",
    "ExportWorkflowResult",
    "ExportWorkflowService",
    "STATE_BLOCKED",
    "STATE_CANCELLED",
    "STATE_EDITING",
    "STATE_EXPORTING",
    "STATE_FAILED",
    "STATE_READY",
    "STATE_SUCCEEDED",
    "STATE_VALIDATING",
]
