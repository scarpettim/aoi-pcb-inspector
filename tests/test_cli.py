"""Smoke and branching tests for the ``aoi-pcb`` command-line interface."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from aoi_pcb import __version__
from aoi_pcb.cli import main


def test_cli_help_exits_zero(capsys: pytest.CaptureFixture[str]) -> None:
    """``aoi-pcb --help`` prints usage and exits with code 0."""
    with pytest.raises(SystemExit) as exc:
        main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    assert "aoi-pcb" in out
    for sub in ("run", "eval", "rig", "circuit", "drc"):
        assert sub in out


def test_cli_version_matches_package(capsys: pytest.CaptureFixture[str]) -> None:
    """``aoi-pcb --version`` reports the exact package version string."""
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert __version__ in capsys.readouterr().out


def test_cli_no_subcommand_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    """Invoking ``aoi-pcb`` with no arguments prints help and returns 0."""
    assert main([]) == 0
    assert "usage:" in capsys.readouterr().out.lower()


@pytest.mark.parametrize(
    "bad_argv",
    [
        ["run", "--target-px", "0", "--no-imagej"],
        ["run", "--stride", "0", "--no-imagej"],
        ["run", "--low-th", "0.95", "--high-th", "0.80", "--no-imagej"],
    ],
)
def test_cli_run_argument_validation_errors(bad_argv: list[str]) -> None:
    """Invalid numeric parameters for ``aoi-pcb run`` return non-zero exit code 1."""
    assert main(bad_argv) == 1


def test_cli_drc_text_and_json(capsys: pytest.CaptureFixture[str]) -> None:
    """``aoi-pcb drc`` and ``aoi-pcb drc --json`` succeed with 19/19 connected nets."""
    assert main(["drc"]) == 0
    capsys.readouterr()

    assert main(["drc", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["drc_passed"] is True
    assert payload["pin_count"] == 60
    assert payload["connected_nets"] == 19
    assert payload["short_circuits"] == 0
    assert payload["body_overlaps"] == 0


def test_cli_run_offline_image_smoke(tmp_path: Path) -> None:
    """``aoi-pcb run --image ... --no-imagej`` runs offline end-to-end and saves annotated.png."""
    img_path = tmp_path / "sample.png"
    arr = np.full((160, 160), 240, dtype=np.uint8)
    arr[:, 40:48] = 20
    arr[:, 100:108] = 20
    Image.fromarray(arr, mode="L").save(img_path)

    out_dir = tmp_path / "out"
    rc = main(
        [
            "run",
            "--image",
            str(img_path),
            "--output-dir",
            str(out_dir),
            "--stride",
            "8",
            "--no-imagej",
        ]
    )
    assert rc == 0
    assert (out_dir / "annotated.png").is_file()


def test_cli_circuit_and_rig_generation_smoke(tmp_path: Path) -> None:
    """Smoke tests ``aoi-pcb circuit --no-browser`` and ``aoi-pcb rig --no-browser``."""
    viewer_html = tmp_path / "viewer.html"
    assert main(["circuit", "--out", str(viewer_html), "--no-browser"]) == 0
    assert viewer_html.is_file()
    assert "PP-UM2" in viewer_html.read_text(encoding="utf-8")

    rig_dir = tmp_path / "rig_out"
    assert main(["rig", "--out-dir", str(rig_dir), "--no-browser"]) == 0
    assert (rig_dir / "01_base_L_compact.stl").is_file()
    assert (rig_dir / "05_piedini_pioli_e_aletta.stl").is_file()
    assert (rig_dir / "preview_rig_3d_v11.html").is_file()
