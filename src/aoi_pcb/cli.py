"""Command-line interface (``aoi-pcb``) for the AOI PCB Inspector toolkit.

Provides subcommands for every subsystem in the repository:

- ``aoi-pcb run``     : Execute the live or offline AOI inspection pipeline.
- ``aoi-pcb eval``    : Benchmark the INT8 model on DeepPCB unseen groups.
- ``aoi-pcb rig``     : Generate the 5 parametric 3D-printable STL meshes + preview.
- ``aoi-pcb circuit`` : Generate the interactive PP-UM2 analog circuit viewer HTML.
- ``aoi-pcb drc``     : Run the PP-UM2 v4 Design Rule Check and analytical verification.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import logging
import sys
from collections.abc import Sequence
from pathlib import Path

from aoi_pcb import __version__
from aoi_pcb.pipeline import InspectionConfig, configure_logging, run_inspection

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)


def _repo_root() -> Path:
    """Return the repository root inferred from the installed package location."""
    return Path(__file__).resolve().parents[2]


def _load_script_module(script_path: Path, module_name: str):
    """Dynamically load a standalone repository script module from its file path."""
    if not script_path.is_file():
        raise FileNotFoundError(f"Required script not found: {script_path}")
    spec = importlib.util.spec_from_file_location(module_name, script_path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Unable to load module spec from {script_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def build_parser() -> argparse.ArgumentParser:
    """Build and return the top-level ``aoi-pcb`` argument parser.

    Returns
    -------
    argparse.ArgumentParser
        Configured CLI parser with subcommands ``run``, ``eval``, ``rig``,
        ``circuit``, and ``drc``.
    """
    parser = argparse.ArgumentParser(
        prog="aoi-pcb",
        description=(
            "AOI PCB Inspector: template-free bare-PCB optical inspection "
            "(OV7675 + ImageJ Otsu + INT8 Micro-CNN + 3D Rig + IR Front-End)."
        ),
    )
    parser.add_argument(
        "--version",
        "-V",
        action="version",
        version=f"%(prog)s {__version__}",
        help="Show the installed package version and exit.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Enable verbose DEBUG logging.",
    )

    subparsers = parser.add_subparsers(dest="command", metavar="{run,eval,rig,circuit,drc}")

    # --- Subcommand: run ---
    p_run = subparsers.add_parser(
        "run",
        help="Run the AOI inspection pipeline (Arduino OV7675 or offline --image).",
    )
    p_run.add_argument("--port", default=None, help="Arduino serial port path (auto-detected if omitted).")
    p_run.add_argument("--ij-jar", default=None, help="Explicit path to ImageJ ij.jar.")
    p_run.add_argument("--model", default=None, help="Path to pcb_micro_cnn_large_int8.tflite.")
    p_run.add_argument("--image", default=None, help="Analyze a local image offline without Arduino.")
    p_run.add_argument("--output-dir", default="output", help="Output directory for PNG artifacts.")
    p_run.add_argument(
        "--polarity",
        choices=["dark_tracks", "light_tracks"],
        default="dark_tracks",
        help="Track contrast polarity (default: dark_tracks).",
    )
    p_run.add_argument(
        "--target-px",
        type=int,
        default=100,
        help="Normalized square PCB target resolution in pixels (default: 100).",
    )
    p_run.add_argument(
        "--guard",
        type=float,
        default=0.02,
        help="Fractional guard border cropped per side (default: 0.02).",
    )
    p_run.add_argument("--stride", type=int, default=4, help="Sliding-window stride in pixels (default: 4).")
    p_run.add_argument("--high-th", type=float, default=0.92, help="Direct acceptance confidence threshold.")
    p_run.add_argument("--low-th", type=float, default=0.75, help="Spatial consensus confidence threshold.")
    p_run.add_argument("--nms", type=float, default=18.0, help="Euclidean NMS suppression radius in pixels.")
    p_run.add_argument(
        "--no-imagej",
        action="store_true",
        help="Use the pure-Python Otsu fallback instead of invoking ImageJ headless.",
    )
    p_run.add_argument("--open", action="store_true", help="Open annotated.png after completion.")

    # --- Subcommand: eval ---
    p_eval = subparsers.add_parser(
        "eval",
        help="Evaluate the INT8 model on DeepPCB unseen_test (shared vs novel families).",
    )
    p_eval.add_argument("--split-dir", required=True, help="Path to split_pcb/ directory.")
    p_eval.add_argument("--model", default=None, help="Path to pcb_micro_cnn_large_int8.tflite.")
    p_eval.add_argument("--stride", type=int, default=8, help="Sliding-window stride (default: 8).")
    p_eval.add_argument("--limit", type=int, default=0, help="Optional max boards to evaluate (0 = all 500).")

    # --- Subcommand: rig ---
    p_rig = subparsers.add_parser(
        "rig",
        help="Generate the 5 parametric 3D-printable STL meshes and interactive preview (v11).",
    )
    p_rig.add_argument("--out-dir", default=None, help="Destination directory for STL and HTML files.")
    p_rig.add_argument("--no-browser", action="store_true", help="Do not launch a web browser.")

    # --- Subcommand: circuit ---
    p_circ = subparsers.add_parser(
        "circuit",
        help="Generate the interactive 3D PP-UM2 analog IR circuit viewer HTML (v4).",
    )
    p_circ.add_argument("--out", default=None, help="Output HTML file path.")
    p_circ.add_argument("--no-browser", action="store_true", help="Do not launch a web browser.")

    # --- Subcommand: drc ---
    p_drc = subparsers.add_parser(
        "drc",
        help="Run the PP-UM2 v4 Design Rule Check and print analog front-end equations.",
    )
    p_drc.add_argument("--json", action="store_true", dest="as_json", help="Emit machine-readable JSON output.")

    return parser


def _cmd_run(args: argparse.Namespace) -> int:
    """Dispatch handler for ``aoi-pcb run``."""
    if args.target_px <= 0:
        raise ValueError("--target-px must be a positive integer.")
    if args.stride <= 0:
        raise ValueError("--stride must be a positive integer.")
    if not (0.0 <= args.low_th <= args.high_th <= 1.0):
        raise ValueError("Thresholds must satisfy 0.0 <= --low-th <= --high-th <= 1.0.")

    cfg = InspectionConfig(
        output_dir=Path(args.output_dir),
        port=args.port,
        ij_jar=Path(args.ij_jar) if args.ij_jar else None,
        model_path=Path(args.model) if args.model else None,
        image_path=Path(args.image) if args.image else None,
        polarity=args.polarity,
        target_px=args.target_px,
        guard_ratio=args.guard,
        stride=args.stride,
        high_th=args.high_th,
        low_th=args.low_th,
        nms_dist=args.nms,
        use_imagej=not args.no_imagej,
        open_report=args.open,
    )
    result = run_inspection(cfg)
    verdict = "PASS" if result.is_pass else f"SCARTO ({len(result.detections)} defects)"
    logger.info("Inspection verdict: %s | Report: %s", verdict, result.report_path)
    return 0


def _cmd_eval(args: argparse.Namespace) -> int:
    """Dispatch handler for ``aoi-pcb eval``."""
    script_path = _repo_root() / "scripts" / "eval_unseen_groups.py"
    mod = _load_script_module(script_path, "aoi_pcb_eval_script")
    eval_argv = ["--split-dir", args.split_dir, "--stride", str(args.stride), "--limit", str(args.limit)]
    if args.model:
        eval_argv.extend(["--model", args.model])
    return int(mod.main(eval_argv))


def _cmd_rig(args: argparse.Namespace) -> int:
    """Dispatch handler for ``aoi-pcb rig``."""
    script_path = _repo_root() / "hardware" / "rig_3d" / "generate_rig_3d_v11.py"
    mod = _load_script_module(script_path, "aoi_pcb_rig_script")
    out_dir = Path(args.out_dir) if args.out_dir else None
    mod.generate_rig(out_dir=out_dir, open_browser=not args.no_browser)
    return 0


def _cmd_circuit(args: argparse.Namespace) -> int:
    """Dispatch handler for ``aoi-pcb circuit``."""
    script_path = _repo_root() / "hardware" / "circuit_ir" / "view_circuit_3d_v4.py"
    mod = _load_script_module(script_path, "aoi_pcb_circuit_script")
    out_html = Path(args.out) if args.out else None
    mod.generate_viewer(out_html=out_html, open_browser=not args.no_browser)
    return 0


def _cmd_drc(args: argparse.Namespace) -> int:
    """Dispatch handler for ``aoi-pcb drc``."""
    script_path = _repo_root() / "hardware" / "circuit_ir" / "drc.py"
    mod = _load_script_module(script_path, "aoi_pcb_drc_script")
    report = mod.run_drc()
    electrical = mod.compute_nominal_electrical_summary()
    payload = {
        "drc_passed": report.passed,
        "pin_count": report.pin_count,
        "net_count": report.net_count,
        "connected_nets": report.connected_nets,
        "pin_collisions": len(report.pin_collisions),
        "body_overlaps": len(report.body_overlaps),
        "short_circuits": len(report.short_circuits),
        "disconnected_nets": report.disconnected_nets,
        "electrical": electrical,
    }
    if args.as_json:
        print(json.dumps(payload, indent=2))
    else:
        status = "PASS" if report.passed else "FAIL"
        logger.info(
            "PP-UM2 v4 DRC [%s] | pins=%d | nets=%d/%d | pin_collisions=%d | "
            "body_overlaps=%d | shorts=%d",
            status,
            report.pin_count,
            report.connected_nets,
            report.net_count,
            len(report.pin_collisions),
            len(report.body_overlaps),
            len(report.short_circuits),
        )
        logger.info(
            "Analog front-end nominal | I_F=%.2f mA | V_bias=%.3f V | f_c=%.2f Hz "
            "(%.1f dB @ 100 Hz) | V_TL=%.3f V | V_TH=%.3f V | dV_H=%.1f mV",
            electrical["i_f_ma"],
            electrical["v_bias_v"],
            electrical["fc_hz"],
            electrical["attenuation_100hz_db"],
            electrical["v_tl_v"],
            electrical["v_th_v"],
            electrical["delta_vh_mv"],
        )
    return 0 if report.passed else 2


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for ``aoi-pcb``.

    Parameters
    ----------
    argv : sequence of str or None, optional
        Command-line arguments (defaults to ``sys.argv[1:]``).

    Returns
    -------
    int
        Process exit status code (``0`` on success, non-zero on error).
    """
    parser = build_parser()
    args = parser.parse_args(argv)
    configure_logging(verbose=args.verbose)

    if args.command is None:
        parser.print_help()
        return 0

    handlers = {
        "run": _cmd_run,
        "eval": _cmd_eval,
        "rig": _cmd_rig,
        "circuit": _cmd_circuit,
        "drc": _cmd_drc,
    }
    try:
        return handlers[args.command](args)
    except Exception as exc:
        logger.error("Command '%s' failed: %s", args.command, exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
