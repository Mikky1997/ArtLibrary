# Art Library · 19 December 2026

Open this repository's root as a standalone Codex project. Read [AGENTS.md](../AGENTS.md) and the [launcher guide](../tools/art_library/START.md) first. The browser UI lives in [web](../tools/art_library/web/), and [server.py](../tools/art_library/server.py) serves it locally, usually on port 8767. Build a candidate with [build.ps1](../tools/art_library/build.ps1) before testing changes to the bundled JavaScript.

## Current behavior

- At `d4f7bf2`, dragging a thumbnail or URL onto a folder leaves Import closed. Dropping a real file still selects that destination. The regression case lives in [test_team_browser.py](../tools/art_library/test_team_browser.py).
- **Share thumbnails** generates an index and WebPs in `.artlibrary/previews/` under the selected local folder. [publish.js](../tools/art_library/web/publish.js) renders the cards. [previews.py](../tools/art_library/previews.py) checks source and dependency versions. [sharing.py](../tools/art_library/sharing.py) reads the selected GitHub folder at a pinned revision.
- Publishing belongs to the source repository's Git workflow. Some projects automate this separately. Keep the gallery's GitHub access read-only and leave creator profiles, art and generated previews out of the app distribution.

## Verification and next check

All five [shared preview tests](../tools/art_library/test_shared_previews.py) passed, along with the [download cache checks](../tools/art_library/test_downloads.mjs). The browser drag test was not rerun for this handoff.

The remaining check needs a collaborator's private repository tab. Select the same folder used for generation, refresh, open a model and copy it with its textures into a disposable local folder. If cards are blank, first confirm the default branch contains both the index and WebPs under that folder. A changed model or texture invalidates its old preview.
