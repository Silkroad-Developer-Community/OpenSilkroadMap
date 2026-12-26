#!/usr/bin/env python3
"""Run the full client-to-map asset pipeline and remove game_source afterwards."""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_GAME_DIR = r"C:\Program Files (x86)\Silkroad"


def run(command: list[str]) -> None:
    subprocess.run(command, check=True, cwd=ROOT_DIR)


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract client data, generate map assets, and clean up game_source")
    parser.add_argument(
        "--game-dir",
        default=os.environ.get("SRO_GAME_DIR", DEFAULT_GAME_DIR),
        help=f"Directory containing Media.pk2 and Data.pk2 (default: {DEFAULT_GAME_DIR})",
    )
    parser.add_argument("--game-source", default="game_source", help="Temporary extraction directory")
    parser.add_argument("--assets", default=os.path.join("map", "public", "assets"), help="Output asset directory")
    parser.add_argument("--keep-game-source", action="store_true", help="Keep extracted files after generation")
    parser.add_argument("--verbose", action="store_true", help="Print every extracted file from pk2-cli")
    args = parser.parse_args()

    game_source = Path(args.game_source)
    if not game_source.is_absolute():
        game_source = ROOT_DIR / game_source
    assets = Path(args.assets)
    if not assets.is_absolute():
        assets = ROOT_DIR / assets

    scripts_dir = ROOT_DIR / "scripts"
    try:
        run(
            [
                sys.executable,
                str(scripts_dir / "extract_game_source.py"),
                "--game-dir",
                args.game_dir,
                "--out",
                str(game_source),
                "--clean",
                *(["--verbose"] if args.verbose else []),
            ]
        )
        media_dir = game_source / "Media"
        data_dir = game_source / "Data"
        map_dir = game_source / "Map"
        uv = shutil.which("uv")
        if not uv:
            raise RuntimeError("uv was not found on PATH")
        run(
            [
                uv,
                "run",
                str(scripts_dir / "generate_pmtiles.py"),
                "--media",
                str(media_dir),
                "--data",
                str(data_dir),
                "--assets",
                str(assets),
            ]
        )
        run(
            [
                sys.executable,
                str(scripts_dir / "generate_game_data.py"),
                "--media",
                str(media_dir),
                "--data",
                str(data_dir),
                "--map",
                str(map_dir),
                "--assets",
                str(assets),
            ]
        )
    finally:
        if not args.keep_game_source and game_source.exists():
            print(f"Removing temporary extraction directory: {game_source}")
            shutil.rmtree(game_source, ignore_errors=True)

    print("Asset generation completed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
