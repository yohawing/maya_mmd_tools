"""Verify set_render_shader in a real Maya GUI: swap, reload, a broken file, and back to the default."""

import argparse
import json
from pathlib import Path
import sys
import time
import traceback

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tests.viewport.maya_e2e_harness import run_maya_e2e  # noqa: E402
from tools.render_override.common import capture_view, require_requested_plugin  # noqa: E402

MARKER = "MMD CUSTOM SHADER FINISHED"
LOOK = """#define MMD_CUSTOM_LOOK
#include "MMDNativeShader.fx"

float3 CustomLook(VS_OUTPUT input, float3 mmdColor)
{
    return %s;
}
"""


def run_probe(output, plugin, model, look):
    """Capture one image after each shader change."""
    from maya import cmds

    from mmd_tools.io import import_model
    from mmd_tools.render import set_render_shader

    out = Path(output)
    report = {"status": "fail", "seconds": {}, "errors": {}}
    try:
        cmds.file(new=True, force=True)
        require_requested_plugin(cmds, Path(plugin), print)
        cmds.loadPlugin(str(ROOT / "plug-ins/mmd_tools_plugin.py"), quiet=True)
        for panel in cmds.getPanel(type="modelPanel"):
            cmds.deleteUI(panel, panel=True)
        cmds.window(widthHeight=(660, 820))
        panel = cmds.modelPanel(parent=cmds.paneLayout())
        cmds.showWindow()
        root = import_model(model, scale=0.1).model_root
        cmds.modelEditor(panel, edit=True, rendererName="vp2Renderer", camera="persp", displayAppearance="smoothShaded",
                         displayTextures=True, grid=False, allObjects=False, polymeshes=True,
                         rendererOverrideName="mmdOrdered")
        cmds.setAttr("persp.rotate", -5, 25, 0)
        cmds.select(cmds.listRelatives(root, allDescendents=True, fullPath=True, type="mesh", noIntermediate=True))
        cmds.viewFit("persp", fitFactor=0.95, animate=False)
        cmds.select(clear=True)

        def capture(name):
            for _ in range(3):
                cmds.refresh(force=True)
            witness = json.loads(cmds.mmdOrderedRenderWitness())
            assert witness["state"] == "active" and witness["drawCount"] > 0, (name, witness)
            return capture_view(cmds, out / f"{name}.png", panel, 640, 800).read_bytes()

        def use(name, path):
            started = time.perf_counter()
            set_render_shader(path)
            report["seconds"][name] = round(time.perf_counter() - started, 2)
            return capture(name)

        # A non-ASCII folder outside the package, as a user would have.
        folder = out / "シェーダー"
        folder.mkdir(exist_ok=True)
        shader = folder / "look.fx"
        gray = LOOK % "dot(mmdColor, float3(0.299, 0.587, 0.114)).xxx"

        default = capture("default")
        assert capture("default_again") == default, "captures are not repeatable"
        shader.write_text(gray, encoding="utf-8")
        first = use("gray", shader)
        assert first != default, "the custom shader changed nothing"
        shader.write_text(LOOK % "1.0 - mmdColor", encoding="utf-8")
        second = use("edited", shader)
        assert second != first, "the edited file was not read again"

        broken = folder / "broken.fx"
        broken.write_text(LOOK % "notDefined", encoding="utf-8")
        shader.write_text(LOOK % "alsoNotDefined", encoding="utf-8")
        for name, path in (("broken", broken), ("broken_reload", shader), ("missing", folder / "missing.fx")):
            try:
                set_render_shader(path)
            except ValueError as error:
                report["errors"][name] = str(error)
            else:
                raise AssertionError(f"{name} did not fail")
            assert capture(name) == second, f"{name} changed the picture"
        assert "notDefined" in report["errors"]["broken"], report["errors"]

        if look:
            use("look", look)
        assert use("restored", None) == default, "the default did not come back"
        report["status"] = "pass"
    except Exception:
        report["error"] = traceback.format_exc()
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "probe.log").write_text(MARKER + "\n", encoding="utf-8")
    cmds.quit(force=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--maya", choices=("2024", "2026"), default="2024")
    parser.add_argument("--port", type=int, default=7786)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--model", type=Path, default=ROOT / "tests/data/mmt_test_model.pmx")
    parser.add_argument("--look", type=Path, help="One more .fx file to capture")
    args = parser.parse_args()
    out = args.out_dir.resolve()
    if not out.is_relative_to(ROOT / "build"):
        parser.error("output must be inside build")
    out.mkdir(parents=True, exist_ok=True)
    plugin = ROOT / f"plug-ins/{args.maya}/Release/mmd_tools_cpp.mll"
    values = (str(out), str(plugin), str(args.model.resolve()), str(args.look.resolve()) if args.look else "")
    report = run_maya_e2e(
        project_root=ROOT, version=args.maya, out_dir=out, port=args.port, timeout=180,
        log_path=out / "probe.log", report_path=out / "report.json",
        command=("from maya import cmds\nfrom tools.render_override.custom_shader_e2e import run_probe\n"
                 f"cmds.evalDeferred(lambda: run_probe(*{values!r}), lowestPriority=True)"),
        marker=MARKER, send_label="mmd-custom-shader", stale_paths=(out / "probe.log", out / "report.json"),
        env_overrides={"MAYA_VP2_DEVICE_OVERRIDE": "VirtualDeviceDx11", "MAYA_SKIP_USERSETUP_PY": "1",
                       "MAYA_DISABLE_OPENCL": "1", "MMD_TOOLS_CPP_PLUGIN": str(plugin)})
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get("status") == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
