#!/usr/bin/env python3
"""Extract only the Silkroad client files needed by the asset generators using pk2-cli."""

import argparse
import json
import os
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

DEFAULT_GAME_DIR = r"C:\Program Files (x86)\Silkroad"
TEXTDATA_PATTERNS = [
    re.compile(r"^characterdata_.*\.txt$", re.IGNORECASE),
    re.compile(r"^textdata_object_.*\.txt$", re.IGNORECASE),
    re.compile(r"^textzonename_.*\.txt$", re.IGNORECASE),
]
TEXTDATA_EXACT = {
    "teleportbuilding.txt",
    "teleportdata.txt",
    "teleportlink.txt",
    "npcpos.txt",
}
EXTRACT_BATCH_CHARS = 18000
OBJECT_EXTENSIONS = {".bsr", ".bms", ".cpd"}


def run_pk2_glob(pk2_cli: str, archive: Path, patterns: list[str]) -> list[str]:
    cmd = [pk2_cli, str(archive), "glob", "--jsonl", *patterns]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True, encoding="utf-8", errors="replace")
    paths: list[str] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        record = json.loads(line)
        if record.get("type") == "file" and record.get("path"):
            paths.append(record["path"])
    return paths


def run_pk2_extract(
    pk2_cli: str,
    archive: Path,
    destination: Path,
    archive_paths: list[str],
    verbose: bool,
) -> None:
    unique = list(dict.fromkeys(archive_paths))
    batches: list[list[str]] = []
    current: list[str] = []
    current_chars = 0
    for archive_path in unique:
        path_chars = len(archive_path) + 1
        if current and (current_chars + path_chars > EXTRACT_BATCH_CHARS or len(current) >= 300):
            batches.append(current)
            current = []
            current_chars = 0
        current.append(archive_path)
        current_chars += path_chars
    if current:
        batches.append(current)

    for batch in batches:
        if len(batch) == 1:
            archive_path = batch[0]
            relative = archive_path.lstrip("/")
            relative_dir = os.path.dirname(relative)
            target = destination / relative_dir if relative_dir else destination
            target.mkdir(parents=True, exist_ok=True)
            cmd = [pk2_cli, str(archive), "extract", "--to", str(target), archive_path]
        else:
            destination.mkdir(parents=True, exist_ok=True)
            cmd = [pk2_cli, str(archive), "extract", "--to", str(destination), *batch]
        subprocess.run(
            cmd,
            check=True,
            stdout=None if verbose else subprocess.DEVNULL,
        )


def find_file(directory: Path, name: str) -> Path | None:
    lower_name = name.lower()
    for path in directory.rglob("*"):
        if path.is_file() and path.name.lower() == lower_name:
            return path
    return None


def normalize_archive_path(path: str) -> str:
    return "/" + path.replace("\\", "/").lstrip("/").lower()


def read_int32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<i", data, offset)[0]


def read_string(data: bytes, offset: int) -> str:
    length = read_int32(data, offset)
    offset += 4
    if length <= 0:
        return ""
    return data[offset : offset + length].split(b"\x00", 1)[0].decode("ascii", errors="replace")


def parse_navmesh_obj_bsr(data: bytes) -> str | None:
    if data[:12] != b"JMXVRES 0109":
        return None
    navmesh_obj_offset = read_int32(data, 12 + 7 * 4)
    if navmesh_obj_offset <= 0 or navmesh_obj_offset >= len(data):
        return None
    return read_string(data, navmesh_obj_offset) or None


def parse_navmesh_obj_cpd(data: bytes) -> str | None:
    if data[:12] != b"JMXVCPD 0101":
        return None
    navmesh_obj_offset = read_int32(data, 12)
    if navmesh_obj_offset <= 0 or navmesh_obj_offset >= len(data):
        return None
    return read_string(data, navmesh_obj_offset) or None


def load_enabled_regions(mapinfo_path: Path) -> set[int]:
    data = mapinfo_path.read_bytes()
    if data[:12] != b"JMXVMFO 1000":
        raise RuntimeError(f"Invalid MapInfo.mfo signature in {mapinfo_path}")
    map_width, map_length, _, _, _, _ = struct.unpack_from("<6h", data, 12)
    bitmap = data[24:]
    enabled: set[int] = set()
    for z in range(map_length):
        for x in range(map_width):
            rid = (x & 0xFF) | ((z & 0x7F) << 8)
            byte_idx = rid >> 3
            bit_mask = 128 >> (rid % 8)
            if byte_idx < len(bitmap) and (bitmap[byte_idx] & bit_mask):
                enabled.add(rid)
    return enabled


def load_object_index_paths(objectinfo_path: Path) -> list[str]:
    pattern = re.compile(r'(\d{5})\s+0x([0-9a-fA-F]{8})\s+"(.+?)"')
    paths: list[str] = []
    with objectinfo_path.open(encoding="ascii", errors="replace") as handle:
        if handle.readline().strip() != "JMXVOBJI1000":
            raise RuntimeError(f"Invalid Object.ifo signature in {objectinfo_path}")
        handle.readline()
        for line in handle:
            match = pattern.match(line.strip())
            if match:
                paths.append(match.group(3))
    return paths


def load_dungeon_dof_paths(dungeoninfo_path: Path) -> list[str]:
    pattern = re.compile(r'^(?:(\d)\t)?(\d+)\t"(.+)"$')
    paths: list[str] = []
    with dungeoninfo_path.open(encoding="ascii", errors="replace") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("//"):
                continue
            match = pattern.match(line)
            if not match:
                continue
            service = match.group(1)
            if service is not None and service == "0":
                continue
            paths.append(match.group(3))
    return paths


def extract_media(pk2_cli: str, archive: Path, destination: Path, verbose: bool) -> None:
    print(f"Extracting Media data from {archive}")
    minimap_paths = run_pk2_glob(pk2_cli, archive, ["/minimap/*.ddj", "/minimap_d/**/*.ddj"])
    if minimap_paths:
        print(f"  minimap tiles: {len(minimap_paths)}")
        run_pk2_extract(pk2_cli, archive, destination, minimap_paths, verbose)

    textdata_paths = run_pk2_glob(pk2_cli, archive, ["/server_dep/silkroad/textdata/*"])
    selected_textdata = []
    for archive_path in textdata_paths:
        name = os.path.basename(archive_path)
        lower_name = name.lower()
        if lower_name in TEXTDATA_EXACT or any(pattern.match(name) for pattern in TEXTDATA_PATTERNS):
            selected_textdata.append(archive_path)
    if selected_textdata:
        print(f"  textdata files: {len(selected_textdata)}")
        run_pk2_extract(pk2_cli, archive, destination, selected_textdata, verbose)


def extract_data(pk2_cli: str, archive: Path, destination: Path, verbose: bool) -> None:
    print(f"Extracting Data data from {archive}")

    metadata_paths = run_pk2_glob(pk2_cli, archive, ["/navmesh/*.mfo", "/navmesh/*.ifo", "/dungeon/*info*"])
    if metadata_paths:
        print(f"  navmesh/dungeon metadata: {len(metadata_paths)}")
        run_pk2_extract(pk2_cli, archive, destination, metadata_paths, verbose)

    mapinfo_path = find_file(destination, "mapinfo.mfo")
    if not mapinfo_path:
        raise RuntimeError("MapInfo.mfo was not extracted")
    enabled_regions = load_enabled_regions(mapinfo_path)
    nvm_paths = run_pk2_glob(pk2_cli, archive, ["/navmesh/*.nvm"])
    selected_nvm = []
    for archive_path in nvm_paths:
        name = os.path.basename(archive_path).lower()
        if name.startswith("nv_") and name.endswith(".nvm"):
            try:
                rid = int(name[3:7], 16)
            except ValueError:
                continue
            if rid in enabled_regions:
                selected_nvm.append(archive_path)
    if selected_nvm:
        print(f"  enabled terrain navmeshes: {len(selected_nvm)}")
        run_pk2_extract(pk2_cli, archive, destination, selected_nvm, verbose)

    dungeoninfo_path = find_file(destination, "dungeoninfo.txt")
    if dungeoninfo_path:
        wanted_dof = {normalize_archive_path(path) for path in load_dungeon_dof_paths(dungeoninfo_path)}
        dof_paths = run_pk2_glob(pk2_cli, archive, ["/dungeon/**/*.dof"])
        selected_dof = [path for path in dof_paths if normalize_archive_path(path) in wanted_dof]
        if selected_dof:
            print(f"  dungeon DOF files: {len(selected_dof)}")
            run_pk2_extract(pk2_cli, archive, destination, selected_dof, verbose)

    objectinfo_path = find_file(destination, "object.ifo")
    if not objectinfo_path:
        raise RuntimeError("Object.ifo was not extracted")

    object_archive_paths = run_pk2_glob(
        pk2_cli,
        archive,
        ["/res/**", "/compound/**", "/prim/**"],
    )
    archive_by_lower: dict[str, str] = {}
    for archive_path in object_archive_paths:
        if os.path.splitext(archive_path)[1].lower() in OBJECT_EXTENSIONS:
            archive_by_lower[normalize_archive_path(archive_path)] = archive_path

    wanted_objects = {normalize_archive_path(path) for path in load_object_index_paths(objectinfo_path)}
    extracted_objects: set[str] = set()
    while True:
        to_extract = [
            archive_by_lower[path]
            for path in sorted(wanted_objects)
            if path in archive_by_lower and path not in extracted_objects
        ]
        if not to_extract:
            break
        print(f"  navmesh objects: {len(to_extract)}")
        run_pk2_extract(pk2_cli, archive, destination, to_extract, verbose)
        extracted_objects.update(normalize_archive_path(path) for path in to_extract)
        for archive_path in to_extract:
            local_path = destination / archive_path.lstrip("/")
            if not local_path.is_file():
                local_path = find_file(destination, local_path.name) or local_path
            if not local_path.is_file():
                continue
            raw = local_path.read_bytes()
            extension = local_path.suffix.lower()
            discovered: str | None = None
            if extension == ".bsr":
                discovered = parse_navmesh_obj_bsr(raw)
            elif extension == ".cpd":
                discovered = parse_navmesh_obj_cpd(raw)
            if discovered:
                wanted_objects.add(normalize_archive_path(discovered))


def extract_map(pk2_cli: str, archive: Path, destination: Path, verbose: bool) -> None:
    print(f"Extracting Map metadata from {archive}")
    paths = run_pk2_glob(pk2_cli, archive, ["/objectstring.ifo"])
    if paths:
        print(f"  map object strings: {len(paths)}")
        run_pk2_extract(pk2_cli, archive, destination, paths, verbose)


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract only the Silkroad files needed to generate map assets")
    parser.add_argument(
        "--game-dir",
        default=os.environ.get("SRO_GAME_DIR", DEFAULT_GAME_DIR),
        help=f"Directory containing Media.pk2, Data.pk2, and Map.pk2 (default: {DEFAULT_GAME_DIR})",
    )
    parser.add_argument(
        "--out",
        default="game_source",
        help="Output directory for extracted archives",
    )
    parser.add_argument("--clean", action="store_true", help="Delete existing extracted Media/Data/Map directories first")
    parser.add_argument("--verbose", action="store_true", help="Print every extracted file from pk2-cli")
    args = parser.parse_args()

    pk2_cli = shutil.which("pk2-cli")
    if not pk2_cli:
        print("Error: pk2-cli was not found on PATH.", file=sys.stderr)
        return 1

    game_dir = Path(args.game_dir)
    out_dir = Path(args.out)
    media_archive = game_dir / "Media.pk2"
    data_archive = game_dir / "Data.pk2"
    map_archive = game_dir / "Map.pk2"
    for archive_path in (media_archive, data_archive, map_archive):
        if not archive_path.is_file():
            print(f"Error: archive not found: {archive_path}", file=sys.stderr)
            return 1

    media_destination = out_dir / "Media"
    data_destination = out_dir / "Data"
    map_destination = out_dir / "Map"
    if args.clean:
        for destination in (media_destination, data_destination, map_destination):
            if destination.exists():
                shutil.rmtree(destination)

    extract_media(pk2_cli, media_archive, media_destination, args.verbose)
    extract_data(pk2_cli, data_archive, data_destination, args.verbose)
    extract_map(pk2_cli, map_archive, map_destination, args.verbose)
    print(f"Done. Selective extraction written to {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
