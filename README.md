# OpenSilkroadMap

The hackable [**Silkroad Online**](http://www.joymax.com/silkroad/) world map.

![map](map.png)

## Features

- Explore the world map, dungeons and navmeshes
- Search objects (NPCs, teleporters)
- [NavLink](https://github.com/Silkroad-Developer-Community/Silkroad-NavLink) integration
- Teleport actions, displays
- Show coordinates, region on hover
- Cachable zoom levels
- Generate maps for any Silkroad Online version with only a few scripts

## Getting Started

### Prerequisites

- [Node.js](https://deno.com/) (v18+)
- [Python 3.10+](https://www.python.org/) with [uv](https://github.com/astral-sh/uv) (recommended) or standard pip for asset processing.

### 1. Install Dependencies

```shell
deno install
```

### 2. Extracting Client Files (.pk2)

Extract the PK2 archives into the `game_source` folder using [`pk2-cli`](https://github.com/Veykril/pk2/releases):

```shell
uv run scripts/extract_game_source.py
```

The default game directory is `C:\Program Files (x86)\Silkroad`. Override it with `--game-dir` or `SRO_GAME_DIR`:

```shell
uv run scripts/extract_game_source.py --game-dir "C:\Users\devbox\Games\Silkroad"
```

Or invoke `pk2-cli` directly:

```shell
mkdir game_source
pk2-cli "C:\Program Files (x86)\Silkroad\Media.pk2" extract --to game_source/Media /
pk2-cli "C:\Program Files (x86)\Silkroad\Data.pk2" extract --to game_source/Data /
pk2-cli "C:\Program Files (x86)\Silkroad\Map.pk2" extract --to game_source/Map /objectstring.ifo
```

The script extracts only the assets required by the generators: world/dungeon minimap tiles, selected textdata files, enabled navmesh regions, dungeon DOF files, navmesh object chains, and `objectstring.ifo` from both Data and Map for ground teleport locations. Existing extracted files are not replaced unless `--clean` is passed.

### 3. Processing Silkroad Assets

Run the complete pipeline against the default game directory (`C:\Program Files (x86)\Silkroad`):

```shell
uv run scripts/build_assets.py
```

The pipeline design:

1. Extracts only required client files from `Media.pk2`, `Data.pk2`, and `Map.pk2` into `game_source/` using `pk2-cli`.
2. Generates PMTiles archives and `navmesh_dungeons.json`.
3. Generates `npcs.json` and `teleports.json`.
4. Deletes `game_source/` after the pipeline finishes, including on failure.

Override the game directory with `--game-dir` or `SRO_GAME_DIR`, and use `--keep-game-source` to keep the extracted files:

```shell
uv run scripts/build_assets.py --game-dir "C:\Users\devbox\Games\Silkroad"
```

Generated assets are written to `map/public/assets/`.

### 4. Run the Development Server

```shell
deno task dev
```

Open [http://localhost:3000](http://localhost:3000) in your browser.

## Credits

- Initial work done by [Jellybitz](https://github.com/JellyBitz) on [xSROMap](https://github.com/JellyBitz/xSROMap)
- Integrated changes made on [kis1yi](https://github.com/kis1yi)'s [fork](https://github.com/kis1yi/xSROMap)
- Adjustments, cleanup, integrations to OasisBot and scripts to further improve reproducibility by [Egezenn](https://github.com/Egezenn)

## TODO

- Opacity sliders for layers
- OasisBot connection
  - Dungeon integration (on NavLink display, need to quantize heights on dungeon regions so that they don't render on top of each other)
