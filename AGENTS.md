# Maintaining Art Library

Art Library opens the local web app in the default browser. The Python service listens on loopback, reuses a matching installation and normally stops 15 seconds after the last browser tab closes. Keep the 30-minute idle fallback and allow active requests to finish. Keep the WebView2 window optional. Read tools/art_library/START.md. Keep the separate game design and balance tools out of this app.

## Files and safeguards

- Treat local folders and GitHub repositories as equal tabs. Save identity, alias and order in the per-installation tabs.json profile. Import older libraries.json settings on first use. Open the last available local folder offline and connect to GitHub only on demand. Detect assets or Assets in a selected project, and support any existing folder or the root. Preserve paths and empty folders. Never create creator folders, approval states or a second game copy on discovery. Approval follows the nearest existing Approved or Not Approved folder. Keep Godot draft exclusions in place.
- Models own their declared textures and optional settings. Group external maps with the model. Check shared dependencies, including sibling folders and Windows filename case, before moving anything. Preserve original downloads on edited GLB imports. Keep whole-model copies, individual part inspection and embedded clips. Play recorded effect previews and treat reusable sources as data. Never execute remote scripts.
- In a Godot project, use the rebuildable local .art-cache/usage.sqlite index. Reconcile saved references before sensitive edits. Keep indirect, test and UID references. Block uncertain or in-use changes until resolved. Explorer can bypass those checks.
- Keep profiles outside the project. Exclude generated files, credentials, private notes, feedback and local caches from Git. Never put game files or user libraries in the app distribution.

## Optional repository tabs

Use the signed-in account's effective GitHub access. There is no artist roster or publication protocol. Art Library only reads GitHub. A remote tab shows a selected folder on the default branch. Require an explicit matching checkout, fresh Write permission, current scope and unchanged branch and commit for local edits through that tab. Never run Git mutations in the app. Keep local folders independent of GitHub. Bind cross-library operations to both tab IDs and scopes. Never use the visible name or position to choose a destination.

List folders and existing thumbnails first. Load individual previews and dependencies from a pinned tree on demand. Default to a 256 MiB memory cache per window with 512 MiB and 1 GiB options. Only opted-in local folders may generate .artlibrary/previews for sharing. Exclude Git-ignored originals and dependencies. Leave manual thumbnails intact. Never include a creator’s preview files in the app distribution. Install an independent copy only on explicit request. Validate every path, dependency and destination before publishing the staged files. Never overwrite a collision.

## Checks

Build from PowerShell 7 with uv, Node and the .NET Framework compiler using `pwsh -File tools/art_library/build.ps1`. Use `-OutputDirectory` for a candidate build. Verify the standalone EXE with `.art-cache/gallery/venv/Scripts/python.exe tools/art_library/portable.py`. Use disposable roots and headless tests. Keep the owner's desktop and real GitHub accounts out of automated tests.

- Run `.art-cache/gallery/venv/Scripts/python.exe -B -m unittest discover -s tools/art_library -p 'test_[cws]*.py'` and `node tools/art_library/test_downloads.mjs`.
- Use a Python environment with Playwright and Pillow for test_team_browser.py, test_preview_browser.py and test_release.py. The optional test_gallery.py integration uses the game checkout's existing models. Captures and binaries belong in ignored folders.
