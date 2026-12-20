<h1 align="center">Art Library</h1>

<p align="center">
  <strong>Browse game assets across local projects and GitHub.</strong><br>
  Compare up to three 3D models, inspect their meshes and play their animations together.<br>
  Open them in Blender or download just the assets you want to keep, textures included.
</p>

<p align="center">
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/latest/download/ArtLibrary.exe"><strong>Download Art Library for Windows x64</strong></a>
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
  <a href="#compare-up-to-three-models">Compare&nbsp;models</a> &nbsp; · &nbsp;
  <a href="#open-in-blender">Blender</a> &nbsp; · &nbsp;
  <a href="#browse-github-without-cloning">GitHub&nbsp;previews</a> &nbsp; · &nbsp;
  <a href="#copy-an-asset-between-projects">Copy&nbsp;assets</a> &nbsp; · &nbsp;
  <a href="#see-which-godot-scenes-use-a-model">Godot&nbsp;scenes</a> &nbsp; · &nbsp;
  <a href="#inspect-a-model-piece-by-piece">Model&nbsp;parts</a>
</p>

## Open a project

1. Save [ArtLibrary.exe](https://github.com/Mikky1997/ArtLibrary/releases/latest/download/ArtLibrary.exe) in a permanent folder outside your game. Double-click the EXE to launch Art Library in your browser.
2. Choose **Open local folder** and select a project. Art Library looks for `assets` or `Assets`, scans its subfolders and displays supported files in a searchable gallery.
3. To use a different root, select any folder and clear **Use the assets folder inside this project if present**. You can browse a whole project or just one folder, such as `Art/Characters`.

Art Library follows changes on disk. Drop new artwork into an existing folder and it appears in the gallery. If you send a file to Trash in the app, you can choose **Undo**.

Use **+ Add library** to open more projects. Drag tabs to reorder them or use **Library settings** to rename or close a tab. Art Library remembers your tabs on this PC. Closing a tab leaves its files in place.

<p align="center">
  <img src="docs/screenshots/add-library.png" alt="Add library offers Open local folder and Add GitHub repository" width="440">
</p>

> **Try it with the Starport robots.** Extract the [Starport demo](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip), open **Starport → Companions** and check **Comet**, **Echo** and **Dewdrop**. Press **Compare**, then **Play all** to watch the three robots hover.

## Compare up to three models

Check the corner of one to three GLB or FBX cards. Keep browsing folders, uncheck a card or remove a name from the selection strip. The large viewer opens only when you press **Compare**. Press Escape to return to the gallery with your picks intact.

Each library tab remembers its own selection while the page stays open. Switch from a local folder to a GitHub tab and back to resume where you left off. A comparison always uses models from the current tab.

### Linked views

Each model starts in its own pane with **Fit each**. Drag to rotate, right-drag to pan and scroll to zoom all three together. Choose **Unlink** to line up one model, then **Link** to keep that adjustment.

In this Starport example, select **Echo** from the **All models** menu and turn on **Solid** and **Wireframe**. Comet and Dewdrop keep their original materials.

[![Art Library showing Comet, Echo and Dewdrop in linked panes, with a wireframe over Echo and synchronized Hover clips](docs/screenshots/compare-linked.png)](docs/screenshots/compare-linked.png)

### Shared scene

Switch to **Shared scene** to see the same robots side by side through one camera. This layout starts with **Relative size**. You can switch between **Fit each** and **Relative size** in either layout. If the file units are unknown, the viewer uses **Fit each**.

[![Art Library showing the three Starport robots together with Textured and Relative size selected](docs/screenshots/compare-shared.png)](docs/screenshots/compare-shared.png)

| What you want to check | Controls |
| --- | --- |
| Inspect the mesh | Switch between **Solid** and **Textured**. Toggle **Wireframe** over either surface to see the triangles. Choose **Original**, **Flat** or **Smooth** shading. These controls also work in the regular preview. |
| Compare animations | Pick a clip for each model. Play or scrub individually or together. **Sync progress** keeps clips of different lengths at the same percentage of their cycle. |

GitHub comparisons fetch the selected previews and supported textures on demand. You can compare without a checkout or a permanent copy. If a texture is missing, inspect the geometry in **Solid**. Use **Retry** on a failed model while the others stay open.

## Open in Blender

Choose **Open in Blender** from a preview to import the complete model, even when you're looking at a single part. In Compare, click a model's name and open it individually, or choose **All compared models**. The group opens side by side in a fresh Blender scene with one collection per model.

Version 1.0.7 fixes a windowed Blender 5.3 import failure with rigged GLBs. The character keeps its skeleton and skin weights. Blender also packs custom texture maps for later use in the Image Editor.

For GitHub models, choose **Open temporary copy** to inspect the models and save your own Blender project, or **Download and open** to keep the source files and textures in a folder you choose. Existing files stay untouched.

Blender is optional. The [Blender guide](tools/art_library/START.md#open-in-blender) covers locating the executable, GLB and binary FBX support, and texture handling.

## Windows tray and updates

Click the Art Library tray icon to reopen the gallery. Right-click to see the running version, check for updates or quit. Closing the last gallery tab normally stops the service after 15 seconds. Reopen it during that time to keep the session running.

Pin `ArtLibrary.exe` to the taskbar as **Art Library**. The running version appears below **Art Library** in the web app. During an update, this space shows download progress.

Updates keep the EXE filename so shortcuts keep working. If a taskbar pin still shows **Art Library 1.0**, unpin that shortcut and pin the updated EXE once.

The tray has one **Quit Art Library** command. It stops the service without confirmation, so let imports and thumbnail generation finish first. Open tabs show **Art Library has stopped** and reconnect automatically when you reopen the same installation at the same address.

Click **Art Library** at the top left or choose **Check for updates** from the tray. Select **Update now** to download and verify the new launcher. Art Library keeps your saved library tabs and a backup of the previous EXE.

**Starting with 1.0.6**, you can see progress, cancel a download or press **Keep browsing**. The tray stays available during downloads. Art Library reconnects automatically on slow transfers and can resume after a timeout with **Retry**. When a background download is ready, click **Art Library → Install update**.

Launchers older than 1.0.6 still use their original update dialog during this upgrade. See the [update guide](tools/art_library/START.md#update-art-library) for details.

## Browse GitHub without cloning

Imagine your team’s artist shares a repository with 200 characters. **Preview three, play their animations and save just one to your game.** You can do the same with a friend’s shared collection or one of your older projects.

<p align="center">
  <img src="docs/screenshots/tabs.png" alt="Starport and Orbit are local folders. CrewArt and Props are GitHub repositories. CrewArt has a read-only lock.">
</p>

1. Select **+ Add library → Add GitHub repository** and paste the repository URL. Sign in with an account that can read it.
2. Choose a folder on the default branch, such as `Game/Art`, or leave the path blank to browse the whole repository.
3. Browse folders and shared thumbnails. Click a model to preview it or check several and press **Compare**. To save files in your project, use **Copy to library** or Blender’s **Download and open** option.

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

Double-click `.art-cache\gallery\release\ArtLibrary.exe`. This file runs on its own. The packaging step checks that the standalone EXE starts and reports the expected version. Keep builds, personal settings, artist files and game projects outside this source history. The build needs no game checkout or sample library.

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
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_viewer_compare.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_release.py
uv run --isolated --python 3.13 --with playwright==1.66.0 --with pillow==12.2.0 python -B tools/art_library/test_update_browser.py ".art-cache/gallery/release/ArtLibrary.exe"
```

Use the same Playwright and Pillow environment for `test_preview_browser.py` and `test_parts_browser.py`. The optional `test_viewer_performance.py` measures the comparison viewer on a software renderer. Add `--gpu` to measure both layouts at 1920 × 1080 using browser hardware acceleration.

With Blender installed, run the windowed rig test on a private Windows desktop and verify a background import and offline reopen. Omit `--windowed` and `--with pywin32` for the background checks alone.

```powershell
uv run --isolated --python 3.13 --with playwright --with pillow --with pywin32 python -B tools/art_library/test_compare_blender.py --windowed
```

The packaged release check also launches the Windows window offscreen and verifies shutdown. Set `STUDIO_TEST_EXE` to test a candidate from another directory. The updater test builds a disposable older launcher and upgrades it using your locally built EXE. The separate game integration check requires its original artwork. Neither credentials nor game assets are bundled here.

### Publishing updates

Set `VERSION` in `tools/art_library/updates.py` before building. Publish `ArtLibrary.exe` on a stable GitHub release tagged `vMAJOR.MINOR.PATCH`. For updaters through 1.0.7, attach the identical file as `ArtLibrary-MAJOR.MINOR.PATCH.exe` and verify both digests before publishing. The updater checks the EXE against GitHub's SHA-256 digest and tests the new launcher before replacement. This trusts the project's GitHub release permissions. The launcher is unsigned.

</details>
