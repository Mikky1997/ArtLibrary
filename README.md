<h1 align="center">Art Library</h1>

<p align="center">
  <strong>Browse game assets across local projects and GitHub.</strong><br>
  Preview models without downloading the whole repository.<br>
  Download only the assets you want to keep, textures included.
</p>

<p align="center">
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.4/ArtLibrary-1.0.4.exe"><strong>Download Art Library 1.0.4 for Windows x64</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip">Try&nbsp;the&nbsp;demo</a>
  &nbsp; · &nbsp;
  <a href="tools/art_library/START.md">User&nbsp;guide</a>
  &nbsp; · &nbsp;
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/latest">Release&nbsp;notes</a>
</p>

[![Starport’s six companion robots in the gallery, with Comet selected in the 3D viewer and four project tabs open](docs/screenshots/gallery.png)](docs/screenshots/gallery.png)

<p align="center">
  <a href="#open-a-project">Local&nbsp;folders</a> &nbsp; · &nbsp;
  <a href="#browse-github-without-cloning">GitHub&nbsp;previews</a> &nbsp; · &nbsp;
  <a href="#copy-an-asset-between-projects">Copy&nbsp;assets</a> &nbsp; · &nbsp;
  <a href="#see-which-godot-scenes-use-a-model">Godot&nbsp;scenes</a> &nbsp; · &nbsp;
  <a href="#inspect-a-model-piece-by-piece">Model&nbsp;parts</a>
</p>

## Open a project

1. Save [ArtLibrary-1.0.4.exe](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.4/ArtLibrary-1.0.4.exe) in a permanent folder outside your game. Double-click the EXE to launch Art Library in your browser.
2. Choose **Open local folder** and select a project. Art Library looks for `assets` or `Assets`, scans its subfolders and displays supported files in a searchable gallery.
3. To use a different root, select any folder and clear **Use the assets folder inside this project if present**. You can browse a whole project or just one folder, such as `Art/Characters`.

Art Library follows changes on disk. Drop new artwork into an existing folder and it appears in the gallery. If you send a file to Trash in the app, you can choose **Undo**.

Use **+ Add library** to open more projects. Drag tabs to reorder them or use **Library settings** to rename or close a tab. Art Library remembers your tabs on this PC. Closing a tab leaves its files in place.

<p align="center">
  <img src="docs/screenshots/add-library.png" alt="Add library offers Open local folder and Add GitHub repository" width="440">
</p>

> **Try it with six animated robots.** Extract the [Starport demo](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip) separately, open the **Starport** folder, then select **Companions → Comet**. Play **Hover**, drag to rotate and scroll to zoom.

## Windows tray and updates

Click the Art Library tray icon to reopen the gallery. Right-click to see the running version, check for updates or quit. Closing the last gallery tab normally stops the service after 15 seconds. Reopen it during that time to keep the session running.

**In v1.0.4**, the tray has one **Quit Art Library** command. It stops the service without confirmation, so let imports and thumbnail generation finish first. Open tabs show **Art Library has stopped** and reconnect automatically when you reopen the same installation at the same address.

When a new release is available, choose **Update now** or **Keep this version**. Click **Art Library** in the gallery to check manually or turn off startup checks.

## Browse GitHub without cloning

Imagine your team’s artist shares a repository with 200 characters. **Preview three, play their animations and save just one to your game.** You can do the same with a friend’s shared collection or one of your older projects.

<p align="center">
  <img src="docs/screenshots/tabs.png" alt="Starport and Orbit are local folders. CrewArt and Props are GitHub repositories. CrewArt has a read-only lock.">
</p>

1. Select **+ Add library → Add GitHub repository** and paste the repository URL. Sign in with an account that can read it.
2. Choose a folder on the default branch, such as `Game/Art`, or leave the path blank to browse the whole repository.
3. Browse folders and shared thumbnails. Click a model to load its interactive preview and required files into memory. Only **Copy to library** saves a copy in your project.

The lock on **CrewArt** means you have read access. You can still preview a model and copy it into **Orbit** without changing the artist’s original.

## Copy an asset between projects

Select **Copy to library**, choose a destination and folder, then check the path and click **Copy**. Art Library copies the whole model with its required textures, or a supported effect with its companion files. The copy is independent. Existing files are never overwritten.

| Where you want the asset | How to put it there |
| --- | --- |
| **A local project** | Open a writable folder in another tab and select it as the destination. |
| **Another GitHub repository** | With Write access, use **Link checkout** to connect its matching local Git folder. Copy there, then commit and push with your usual Git tools. |

<details>
<summary><strong>GitHub access, shared thumbnails and file limits</strong></summary>

GitHub sign-in uses Git for Windows with Git Credential Manager. Choosing a folder filters the gallery. GitHub permissions still apply to the whole repository.

Artists can enable [Share thumbnails](tools/art_library/START.md#share-thumbnails) and commit the generated previews. Teammates can then browse the collection before opening any models.

Remote previews support regular Git files up to 100 MiB each. A copy including dependencies can be up to 256 MiB. For Git LFS, fetch the files with Git LFS and open the local checkout. See the [GitHub guide](tools/art_library/START.md#add-github-only-if-you-want-it).

</details>

## See which Godot scenes use a model

Before replacing Comet, open the local **Starport** project and click **In Game · 3**. The **Where Used** panel lists **Hangar**, **Launch Pad** and **Workshop**. Expand Hangar to see the reference to Comet on line 5.

<p align="center">
  <img src="docs/screenshots/usage.png" alt="Where Used shows Comet in three saved scenes, with scenes/Hangar.tscn expanded to line 5">
</p>

Art Library scans saved Godot scenes and resources in the background, follows indirect references and updates the results as you save. It blocks moves and deletions of referenced assets inside the app.

**Save before checking.** Unsaved changes and some paths built at runtime can escape detection. File Explorer bypasses these safeguards.

## Inspect a model piece by piece

Expand Comet and choose **Parts → Groups → Helmet**. You can inspect the helmet’s 12 pieces, right down to the visor and individual lights, then switch back to the full robot.

| Comet · 45 parts in 7 groups | Helmet · 12 individual parts |
| :---: | :---: |
| [![Comet beside a list of seven groups including the helmet, antenna kit and power pack](docs/screenshots/parts.png)](docs/screenshots/parts.png) | [![Comet’s isolated helmet with thumbnails of the shell, visor, lights and other pieces](docs/screenshots/helmet.png)](docs/screenshots/helmet.png) |

Search for a mesh or use the arrow keys to step through parts. The viewer uses the objects and groups stored in a GLB or FBX. A merged mesh stays together.

## How teams use Art Library

| Who | What they can do |
| --- | --- |
| **Solo developers** | Find a prop from an older game and copy it into a new project with its textures. |
| **Artists** | Share a collection through GitHub so teammates can review models and animations as they work. |
| **Level designers** | Trace a prop back to the saved Godot scenes that use it before changing the level. |
| **Technical artists** | Compare triangle counts and materials, inspect textures and isolate individual meshes. |
| **Audio and effects designers** | Listen to music and sound effects or watch recorded effect previews alongside concept art and models. |

**Windows requirements** · 64-bit Windows and a modern browser with WebGL 2 for 3D. Local browsing works offline without an account, game engine, Python or Node.js. The launcher is unsigned. Run it again after a restart or when the local service shuts down.

---

<details>
<summary><strong>Build from source and run the tests</strong></summary>

[Development notes](AGENTS.md)

## Build a portable copy

Use 64-bit Windows, PowerShell 7, Node.js with npm, uv and the .NET Framework 4.x compiler. The build uses Python 3.13, packages the viewer and downloads the pinned WebView2 SDK with a SHA-256 check. The target PC needs a browser and .NET Framework 4.6.2 or newer for the tray icon. Only the optional desktop window requires the WebView2 Runtime. Git for Windows with Git Credential Manager is optional for GitHub tabs.

From the repository root run

```powershell
pwsh -File tools/art_library/build.ps1
.art-cache/gallery/venv/Scripts/python.exe -B tools/art_library/portable.py
```

Double-click `.art-cache\gallery\release\ArtLibrary-1.0.4.exe`. This file runs on its own. The packaging step checks that the standalone EXE starts and reports the expected version. Keep builds, personal settings, artist files and game projects outside this source history. The build needs no game checkout or sample library.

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
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_update_browser.py ".art-cache/gallery/release/ArtLibrary-1.0.4.exe"
```

The packaged release check also launches the Windows window offscreen and verifies shutdown. The updater test builds a disposable older launcher and upgrades it using your locally built EXE. The separate game integration check requires its original artwork. Neither credentials nor game assets are bundled here.

### Publishing updates

Set `VERSION` in `tools/art_library/updates.py` before building and update the versioned links above. Publish only `ArtLibrary-MAJOR.MINOR.PATCH.exe` on a stable GitHub release tagged `vMAJOR.MINOR.PATCH`. The updater checks the EXE against GitHub's SHA-256 digest and tests the new launcher before replacement. This trusts the project's GitHub release permissions. The launcher is unsigned.

</details>
