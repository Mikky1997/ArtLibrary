# Art Library for Windows

Extract the ZIP to a folder outside your game, such as `C:\Tools\Art Library`. Double-click **Open Studio.exe**. Art Library opens in its own window. Closing the window stops its local service. Start it again whenever you want to browse. No login, Godot project or startup task is required for local work.

Use **Browse** to choose your game project or any art folder. Leave the checkbox selected to open a project's `assets` or `Assets` folder. Clear it to open the selected folder itself. The app remembers your choice on this PC. Use the sliders button to change it.

## Work locally

- **My Library** follows the actual folders. Create a folder in Explorer, or use the folder button in the app. Use **Import** or drop files and folders into the window. Imported files are copied. Editing a model during import saves only the edited GLB and leaves the original download alone.
- The gallery recognizes `Approved` and `Not Approved` wherever you already use them. Other folders work too. Changes from Manage file affect the files on disk. Trash has Undo. Explorer edits bypass the app's checks.
- Drag to rotate a model and scroll to zoom. Double-click or press Space to expand. Escape returns to the gallery. The parts selector isolates meshes. Animation controls appear for embedded clips. A reusable visual effect can have its own folder under `Visual Effects` with `Preview.webm` or `Preview.mp4` and its supporting files.
- **Where Used** appears in a Godot project. It checks saved references in the background. Save your scenes and resolve references before removing an asset. The index cannot see unsaved work or every runtime lookup.

## Add GitHub only if you want it

1. Choose **+ Add repository** and paste an HTTPS repository address. Git for Windows with Git Credential Manager handles sign-in. It may open a browser for authentication.
2. Confirm the suggested folder, enter a path like `Game/Art`, or clear it to show the root. The selection filters your gallery. GitHub grants access to the repository as a whole. Anyone seeing private code needs your trust.
3. Select a card to download its preview into memory. Choose **Copy to My Library** to keep an independent copy and its dependencies in a local destination. A part preview copies the whole model. A conflict leaves existing files alone.
4. With Write access, choose **Link checkout** and select the matching Git project's root to edit on disk. Use your regular Git workflow for pulls, commits and pushes. Refresh a tab to pick up updates. Remove a tab through the sliders button. Local files stay put.

Remote previews support regular Git blobs up to 100 MiB each. For Git LFS, open a local checkout with the actual files downloaded. Recent preview downloads use up to 256 MiB of memory per window, plus memory for playback and rendering.

## Requirements

64-bit Windows with Microsoft Edge WebView2 Runtime and .NET Framework 4.6.2 or newer. The app bundles Python and the viewer. This build is unsigned. Only run a copy you trust. Keep executable files and the local `.art-cache` folder out of your game repository.
