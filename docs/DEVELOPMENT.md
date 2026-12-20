# Art Library development

Run commands from the repository root. See the [project guidelines](../AGENTS.md) for file handling and testing requirements.

## Build a portable copy

Use 64-bit Windows, PowerShell 7, Node.js with npm, uv and the .NET Framework 4.x compiler. The build uses Python 3.13, bundles the viewer and verifies the pinned WebView2 SDK download against its SHA-256 digest. See [Windows requirements](../tools/art_library/START.md#requirements) for runtime dependencies.

```powershell
pwsh -File tools/art_library/build.ps1
.art-cache/gallery/venv/Scripts/python.exe -B tools/art_library/portable.py
```

The standalone build is `.art-cache\gallery\release\ArtLibrary.exe`. Packaging verifies that the executable starts and reports the expected version. The build requires no game checkout or sample assets.

## Source layout

- [server.py](../tools/art_library/server.py) launches the browser and serves the app on loopback. [Desktop.cs](../tools/art_library/Desktop.cs) hosts the optional `--desktop` window.
- [web](../tools/art_library/web/) contains the interface, Three.js viewer and bounded preview cache. After editing the viewer, run `npm --prefix tools/art_library run build`.
- [catalog.py](../tools/art_library/catalog.py), [changes.py](../tools/art_library/changes.py) and [reference_index.py](../tools/art_library/reference_index.py) handle discovery, safe file changes and Godot references.
- [libraries.py](../tools/art_library/libraries.py) separates local and GitHub tabs. [github.py](../tools/art_library/github.py) reads GitHub. [sharing.py](../tools/art_library/sharing.py) lists a selected folder and installs independent local copies.

For an optional development server run `.art-cache/gallery/venv/Scripts/python.exe -B tools/art_library/server.py --no-open --root C:\Path\To\Project`. The server prints its local address. Use a disposable project for edits.

## Verify

Install Microsoft Edge for the browser checks. Tests use temporary files and simulated GitHub accounts.

```powershell
.art-cache/gallery/venv/Scripts/python.exe -B -m unittest discover -s tools/art_library -p 'test_[cws]*.py'
node tools/art_library/test_downloads.mjs
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_team_browser.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_viewer_compare.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_release.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_update_browser.py ".art-cache/gallery/release/ArtLibrary.exe"
```

Use the same Playwright and Pillow environment for `test_preview_browser.py` and `test_parts_browser.py`. The optional `test_viewer_performance.py` measures the comparison viewer on a software renderer. Add `--gpu` to measure both layouts at 1920 × 1080 using browser hardware acceleration.

With Blender installed, run the windowed rig test on a private Windows desktop and verify a background import and offline reopen. Omit `--windowed` and `--with pywin32` for the background checks alone.

```powershell
uv run --isolated --python 3.13 --with playwright --with pillow --with pywin32 python -B tools/art_library/test_compare_blender.py --windowed
```

The release test launches the optional desktop window offscreen and verifies shutdown. Set `STUDIO_TEST_EXE` to test a candidate from another directory. The updater test builds a disposable older launcher and upgrades it using your locally built EXE. The separate game integration check requires its original artwork. Neither credentials nor game assets are bundled here.

## Publishing updates

Set `VERSION` in `tools/art_library/updates.py` before building. Tag the GitHub release `vMAJOR.MINOR.PATCH` and attach only `ArtLibrary.exe`. Verify its SHA-256 digest before publishing the stable release. The updater checks the EXE against GitHub's SHA-256 digest and tests the new launcher before replacement. The launcher is unsigned. Restrict release permissions to trusted maintainers.
