# Art Library

**Keep multiple local projects and GitHub repositories open in tabs.** Browse a teammate’s 3D models alongside your own game, play an animation and copy the model you want with its textures. You can preview individual assets without cloning the repository.

**[Download for Windows x64](https://github.com/Mikky1997/ArtLibrary/releases/latest/download/ArtLibrary-Windows-x64.zip)**  ·  [Try the six demo robots](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip)  ·  [User guide](tools/art_library/START.md)  ·  [Release notes](https://github.com/Mikky1997/ArtLibrary/releases/latest)

![Art Library with two local project tabs, two GitHub tabs and an interactive preview of Comet](docs/screenshots/gallery.png)

## Switch between projects with one click

![Starport and Orbit are local. CrewArt and Props are on GitHub. The lock shows CrewArt is read-only.](docs/screenshots/tabs.png)

In this demo, **Starport** and **Orbit** are local projects. **CrewArt** and **Props** are example GitHub repositories. The lock on **CrewArt** means you can preview and copy its art while the originals stay read-only.

1. Select **+ Add library** for each project. Choose **Open local folder** or **Add GitHub repository**. Mix both kinds in the same window.
2. Switch to a teammate’s tab and click a model to load its interactive preview on demand.
3. Choose **Copy to library**, pick a writable destination such as **Orbit**, and select a folder. You now have an independent copy.

![Add library offers Open local folder and Add GitHub repository](docs/screenshots/add-library.png)

Drag tabs to reorder them. Use **Library settings** to rename or close a tab. Art Library remembers your tabs on this PC. Closing one leaves the files in place.

## Get started on Windows

1. Extract the Windows ZIP anywhere convenient, such as `C:\Tools\Art Library`. Keep it outside your game project.
2. Double-click **Open Studio.exe**. The app runs on your PC and opens in your browser.
3. Choose **Open local folder** and select an art folder or project. Art Library detects `assets` or `Assets`. Clear the checkbox to browse the selected folder itself.

Local browsing works offline without an account, game engine, Python or Node.js. Use a modern browser with WebGL 2 for 3D. The Windows build is unsigned. Run the launcher again after restarting your PC or after the local service shuts down.

**Want to try it first?** Extract the [Starport demo](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip) separately. Open the **Starport** folder, select **Companions → Comet**, then play **Hover**. The demo includes six animated GLBs and three sample Godot scenes.

## Look inside a model

Does the helmet come off? Expand a GLB or FBX, open **Parts → Groups**, and select the helmet. Comet has 45 parts, including 12 in the helmet alone. Search for a mesh or use the arrow keys to step through the results. The original file stays intact.

| Explore the seven groups | Inspect the helmet |
| --- | --- |
| [![Comet and seven groups of parts](docs/screenshots/parts.png)](docs/screenshots/parts.png) | [![The isolated helmet and its twelve meshes](docs/screenshots/helmet.png)](docs/screenshots/helmet.png) |

The viewer uses the objects and groups in the file. A merged mesh stays together.

## Keep the folders you already use

- **Find a version.** Compare thumbnails, check triangle counts and materials, inspect textures, or play embedded animation clips. Browse concept art, listen to sound effects and music, and watch recorded effect previews in the same gallery.
- **Organize your artwork.** Drop files into a folder or create one in File Explorer. The gallery follows changes on disk. Moving a file to Trash in the app offers Undo.
- **Choose what to display.** Open a repository you can access and point the gallery at its art folder. A teammate can share thumbnails so you can browse before opening a model.

GitHub tabs use Git for Windows with Git Credential Manager for sign-in. The folder selection filters the view. GitHub permissions apply to the whole repository. Art Library leaves commits and pushes to you. See the [GitHub guide](tools/art_library/START.md#add-github-only-if-you-want-it) for shared thumbnails, file limits and Git LFS.

## Check before you move a Godot asset

Click **In Game · 3** on Comet to see the three scenes that use it. Expand a scene to trace the reference. Art Library blocks moves and deletions of referenced assets inside the app and updates the index as you save.

![Where Used shows the exact reference in Hangar and links to Launch Pad and Workshop](docs/screenshots/usage.png)

The check covers saved references. Unsaved work and some paths built at runtime can escape detection. Changes made in File Explorer bypass the checks.

---

<details>
<summary><strong>Build from source and run the tests</strong></summary>

[Development notes](AGENTS.md)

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

</details>
