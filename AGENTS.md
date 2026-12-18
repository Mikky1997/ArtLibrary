# Maintaining Art Library

Art Library is a local Windows app. Its own window hosts the gallery in WebView2. The Python service listens on loopback and stops with the window. Read START HERE.md in the ZIP or tools/art_library/START.md in a source checkout. Keep the separate game design and balance tools out of this app.

## Files and safeguards

- Open the last selected folder offline. Detect assets or Assets in a selected project, and support any existing folder or the root. Preserve paths and empty folders. Never create creator folders, approval states or a second game copy on discovery. Approval follows the nearest existing Approved or Not Approved folder. Keep Godot draft exclusions in place.
- Models own their declared textures and optional settings. Group external maps with the model. Check shared dependencies, including sibling folders and Windows filename case, before moving anything. Preserve original downloads on edited GLB imports. Keep whole-model copies, individual part inspection and embedded clips. Play recorded effect previews and treat reusable sources as data. Never execute remote scripts.
- In a Godot project, use the rebuildable local .art-cache/usage.sqlite index. Reconcile saved references before sensitive edits. Keep indirect, test and UID references. Block uncertain or in-use changes until resolved. Explorer can bypass those checks.
- Keep profiles outside the project. Exclude generated files, credentials, private notes, feedback and local caches from Git. Never put game files or user libraries in the app distribution.

## Optional repository tabs

Use the signed-in account's effective GitHub access. There is no artist roster or publication protocol. Art Library only reads GitHub. A remote tab shows a selected folder on the default branch. Require an explicit matching checkout, fresh Write permission, current scope and unchanged branch and commit for local edits through that tab. Never run Git mutations in the app. Keep ordinary My Library independent of GitHub.

List folders and existing thumbnails first. Load individual previews and dependencies from a pinned tree on demand. Use a 256 MiB memory cache per window. Install an independent copy only on explicit request. Validate every path, dependency and destination before publishing the staged files. Never overwrite a collision.

## Checks

Build from PowerShell 7 with uv, Node and the .NET Framework compiler using `pwsh -File tools/art_library/build.ps1`. Use `-OutputDirectory` for a candidate build. Package with `.art-cache/gallery/venv/Scripts/python.exe tools/art_library/portable.py`. Use disposable roots and headless tests. Keep the owner's desktop and real GitHub accounts out of automated tests.

- Run `.art-cache/gallery/venv/Scripts/python.exe -B -m unittest discover -s tools/art_library -p 'test_[cws]*.py'` and `node tools/art_library/test_downloads.mjs`.
- Use a Python environment with Playwright and Pillow for test_team_browser.py and test_release.py. The optional test_gallery.py integration uses the game checkout's existing models. Captures and binaries belong in ignored folders.
