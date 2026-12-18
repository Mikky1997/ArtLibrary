# Art Library in your browser

Extract the ZIP to a folder outside your game, such as `C:\Tools\Art Library`. Double-click **Open Studio.exe**. It starts a local service and opens your browser, usually at [Art Library](http://127.0.0.1:8767/). The service stops after 30 minutes without requests. After a restart or a long break, run the launcher again.

## Open your first tab

- **Open local folder** works offline. Choose a game project or any art folder. The app finds `assets` or `Assets` inside a project. Clear the checkbox to use the selected folder itself.
- **Add GitHub repository** opens a repository you can access. You can start here even if you have no local folders.
- Use **+ Add library** to add another tab of either kind. Select a tab to switch. Drag tabs to reorder or use **Library settings** to change the name, position, or close the tab. Closing a tab leaves its files alone. The down arrow shows every tab when space is tight.
- Names and order stay on this PC. The last available local folder opens offline. Select a saved GitHub tab to reconnect.
- **Copy to library** copies a file and its required textures or effect files. Pick a writable folder or linked checkout, check the path, and click **Copy**. Inspecting a part still copies the entire model. Existing files are never overwritten.

## Work locally

- Each local tab follows the actual folders. Create a folder in Explorer, or use the folder button in the app. Use **Import** or drop files and folders into the window. Imported files are copied. Editing a model during import saves only the edited GLB and leaves the original download alone.
- The gallery recognizes `Approved` and `Not Approved` wherever you already use them. Other folders work too. Changes from Manage file affect the files on disk. Trash has Undo. Explorer edits bypass the app's checks.
- Drag to rotate a model and scroll to zoom. Double-click or press Space to expand. Escape returns to the gallery. The parts selector isolates meshes. Animation controls appear for embedded clips. A reusable visual effect can have its own folder under `Visual Effects` with `Preview.webm` or `Preview.mp4` and its supporting files.
- **Where Used** appears in a Godot project. It checks saved references in the background. Save your scenes and resolve references before removing an asset. The index cannot see unsaved work or every runtime lookup.

## Add GitHub only if you want it

1. Choose **+ Add library → Add GitHub repository** and paste an HTTPS repository address. Git for Windows with Git Credential Manager handles sign-in. It may open a browser for authentication.
2. Confirm the suggested folder, enter a path like `Game/Art`, or clear it to show the root. The selection filters your gallery. GitHub grants access to the repository as a whole. Anyone seeing private code needs your trust.
3. Select a card to download its preview into memory. Use **Copy to library** to keep an independent copy.
4. With Write access, choose **Link checkout** and select the matching Git project's root to edit on disk. Use your regular Git workflow for pulls, commits and pushes. Refresh a tab to pick up updates. Close a tab through the sliders button.

Remote previews support regular Git blobs up to 100 MiB each. For Git LFS, open a local checkout with the actual files downloaded. Recent preview downloads use up to 256 MiB of memory per window, plus memory for playback and rendering.

## Requirements

64-bit Windows with a modern browser. Enable WebGL 2 for 3D. The optional `--desktop` window also needs WebView2 Runtime and .NET Framework 4.6.2 or newer. The app bundles Python and the viewer. This build is unsigned. Only run a copy you trust. Keep executable files and the local `.art-cache` folder out of your game repository.
