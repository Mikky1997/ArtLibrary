# Art Library

A local browser app for Windows. Open folders and GitHub repositories as tabs, rename or rearrange them, and copy artwork with its dependencies to a writable destination. Open a local folder, preview a model and its individual meshes, inspect textures, play embedded animations, or browse images, sound and recorded effects. Godot projects also get a background index of saved references.

**[Using the app](tools/art_library/START.md)** · [Development notes](AGENTS.md)

## Build a portable copy

Use 64-bit Windows, PowerShell 7, Node.js with npm, uv and the .NET Framework 4.x compiler. The build uses Python 3.13, packages the viewer and downloads the pinned WebView2 SDK with a SHA-256 check. The target PC needs a browser. Only the optional desktop window requires the WebView2 Runtime. Git for Windows with Git Credential Manager is optional for GitHub tabs.

From the repository root run

```powershell
pwsh -File tools/art_library/build.ps1
.art-cache/gallery/venv/Scripts/python.exe -B tools/art_library/portable.py
```

Double-click `.art-cache\gallery\release\Open Studio.exe`. The launcher opens the local web app. The adjacent `Art Library.zip` contains the executable and instructions. Keep builds, personal settings, artist files and game projects outside this source history. The build needs no game checkout or sample library.

## Development

- [server.py](tools/art_library/server.py) launches the browser and serves the app on loopback. [Desktop.cs](tools/art_library/Desktop.cs) hosts the optional `--desktop` window.
- [web](tools/art_library/web/) contains the interface, Three.js viewer and bounded preview cache. After editing the viewer, run `npm --prefix tools/art_library run build`.
- [catalog.py](tools/art_library/catalog.py), [changes.py](tools/art_library/changes.py) and [reference_index.py](tools/art_library/reference_index.py) handle discovery, safe file changes and Godot references.
- [libraries.py](tools/art_library/libraries.py) separates local and GitHub tabs. [github.py](tools/art_library/github.py) reads GitHub. [sharing.py](tools/art_library/sharing.py) lists a selected folder and installs independent local copies.

For an optional development server run `.art-cache/gallery/venv/Scripts/python.exe -B tools/art_library/server.py --no-open --root C:\Path\To\Project`. The server prints its local address. Use a disposable project for edits.

## Verify

After building and packaging, run these checks with Microsoft Edge installed. They use temporary files and simulated GitHub accounts.

```powershell
.art-cache/gallery/venv/Scripts/python.exe -B -m unittest discover -s tools/art_library -p 'test_[cws]*.py'
node tools/art_library/test_downloads.mjs
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_team_browser.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_release.py
```

The packaged release check also launches the Windows window offscreen and verifies shutdown. The separate game integration check requires its original artwork. Neither credentials nor game assets are bundled here.
