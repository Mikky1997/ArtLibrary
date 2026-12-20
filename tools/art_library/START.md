# Art Library in your browser

Save `ArtLibrary.exe` outside your game, for example in `C:\Tools\Art Library`. Double-click it to start the gallery in your browser.

## Reopen or quit

Click the Art Library tray icon to reopen the gallery. Right-click to see the running version, check for updates or quit.

A Windows taskbar pin can keep an old label such as **Art Library 1.0**. Check the running version under **Art Library** at the top left or in the tray menu by the clock. To refresh an old pin after updating to 1.0.8 or later, unpin that shortcut and pin the updated EXE. Updates keep the launcher path intact. Older installations can keep their original versioned filename.

**Quit Art Library** stops the service without confirmation and can interrupt unfinished work. You can quit while an update is downloading. During the final launcher check and replacement, wait for installation to finish. Open tabs show **Art Library has stopped**. You can close them or leave them open to reconnect automatically when you run the same installation again at the same address.

The service normally stops 15 seconds after you close the last gallery tab. Reopening cancels shutdown. Active server requests can finish, but the browser renders shared thumbnails and queues imports. Leave the tab open until those jobs finish.

## Update Art Library

The Windows launcher checks this app's public GitHub release when the gallery opens. The gallery works offline. No account is needed for this check. Your art folders and repository list stay on this PC.

- Choose **Update now** to download the Windows EXE. Leave the prompt open to install after verification. The launcher checks the file against GitHub’s SHA-256 digest and tests the new EXE before replacing the old one. Finish file operations first.
- From version 1.0.6 onward, the progress bar shows how much has arrived. **Keep browsing** or Escape lets you work while the file downloads. Click **Art Library** at the top left to see progress, **Cancel download** or choose **Install update** when ready. A background download waits for you to install it.
- Art Library reconnects on a slow or interrupted download. If it times out, choose **Retry** to resume available partial data for the same update while the app is running. Cancelling or quitting clears the partial download. The browser reconnects after installation. Reopen the optional desktop window after updating.
- **Keep this version** skips that release. A newer release will prompt again. Press Escape to dismiss the prompt just for now.
- Click **Art Library** at the top left to check again or change **Check for updates on startup**. The launcher also accepts `--no-updates` for a single offline session.

Your saved tabs follow the installation folder. The previous executable is retained in a folder beginning with `.art-library-update-` beside the launcher.

## Open your first tab

- **Open local folder** works offline. Choose a game project or any art folder. The app finds `assets` or `Assets` inside a project. Clear the checkbox to use the selected folder itself.
- **Add GitHub repository** opens a repository you can access. You can start here even if you have no local folders.
- Use **+ Add library** to add another tab of either kind. Select a tab to switch. Drag tabs to reorder or use **Library settings** to change the name, position, or close the tab. Closing a tab leaves its files alone. The down arrow shows every tab when space is tight.
- Names and order stay on this PC. The last available local folder opens offline. Select a saved GitHub tab to reconnect.
- **Copy to library** copies a file and its required textures or effect files. Pick a writable folder or linked checkout, check the path, and click **Copy**. Inspecting a part still copies the entire model. Existing files are never overwritten.

## Work locally

- Each local tab follows the actual folders. Create a folder in Explorer, or use the folder button in the app. Use **Import** or drop files and folders into the window. Imported files are copied. Editing a model during import saves only the edited GLB and leaves the original download alone.
- For models with external textures or a matching `.studio.json` file, import the folder that contains the model and all its textures. Choose **Original** to preserve the settings. If a texture lives in a sibling folder, select the parent folder that includes both.
- Some textures depend on the model's filename. Art Library blocks renaming an FBX with a matching `.fbm` folder or a GLB with Godot-extracted textures. When approving a conflicting model, **Keep Both** puts an incoming model with separate textures in its own numbered folder.
- The gallery recognizes `Approved` and `Not Approved` wherever you already use them. Other folders work too. Changes from Manage file affect the files on disk. Trash has Undo. Explorer edits bypass the app's checks.
- Drag to rotate a model and scroll to zoom. Double-click or press Space to expand. Escape returns to the gallery. Animation controls appear for embedded clips. A reusable visual effect can have its own folder under `Visual Effects` with `Preview.webm` or `Preview.mp4` and its supporting files.
- **Where Used** appears in a Godot project. It checks saved references in the background. Save your scenes and resolve references before removing an asset. The index cannot see unsaved work or every runtime lookup.

## Compare models

1. Check the corner of one to three GLB or FBX cards. Click a checkmark again or remove a name from the selection strip to change your picks. Clicking the thumbnail still opens the regular preview.
2. Browse other folders if you like. Each local or GitHub tab keeps its own selection while this page stays open. Returning to a tab restores its picks. A changed or removed model may need to be selected again.
3. Press **Compare** to open the large window. Press Escape or the close button to return to your folder with the same picks.

**Linked views** starts with each model fitted to its own pane. Drag to rotate, right-drag to pan and scroll to zoom all panes together. Choose **Unlink** to adjust one model, then **Link** to keep the alignment as you move them together.

**Shared scene** places the models side by side on a common baseline. It starts in **Relative size**, which uses the units recorded in each file. Both layouts offer **Fit each** and **Relative size**. If a model has unknown units, the viewer fits each one and shows a warning.

In either the regular viewer or Compare, choose **Textured** or **Solid**. Toggle **Wireframe** over either surface. It shows the triangles used for rendering, including diagonals across quads. **Original** preserves the source shading. **Flat** shows faces and **Smooth** averages normals at shared positions. In Compare, change **All models** to a model name to adjust just that one.

Choose an embedded clip above each animated model. Use its own play button and slider or play and scrub the group together. **Sync progress** matches the fraction of each clip so that clips of different lengths reach their midpoints together. Moving an individual slider or playing one model independently turns sync off.

GitHub Compare loads the selected previews and supported textures on demand. No checkout or permanent download is needed. Uncached files require an internet connection. A missing texture is listed above the model, which can still be inspected in Solid when its geometry is available. Use **Retry** to reload a failed model on its own.

## Open in Blender

Select **Open in Blender** in the viewer or Compare. In Compare, click a model name to make it active, then choose that model or all compared models. The app opens complete models in a fresh Blender scene, even from a part preview. A group appears side by side in separate collections. The source files, existing Blender sessions and preview settings stay separate.

Art Library looks for Blender under Program Files. Use **Locate Blender** to choose an installed `blender.exe` if needed. The importer supports GLB and binary FBX. Materials and animation clips depend on what Blender can import. Review any missing textures before opening.

Rigged GLBs keep their skeletons and skin weights. Blender packs declared texture files with the model. Custom maps without a matching shader input are available in Blender’s Image Editor for manual assignment.

For a GitHub tab, choose one of the following options.

- **Open temporary copy** downloads the selected files for import and packs the imported images into the scene. Save a Blender project to keep your work.
- **Download and open** keeps the source files and textures in a writable destination. Choose an existing library and folder or **Add local folder**. Check the displayed path before starting. Groups get one numbered folder per model. If a filename conflicts, choose another folder. Art Library never overwrites the existing file.

## Inspect model parts

For a GLB or FBX with separate objects, click **Parts** below the preview. Scroll through thumbnails or search for a part or group. Choose **Groups** when available to see assemblies and open one to browse its pieces. Click a thumbnail to inspect it. Use the arrow buttons or the left and right keys to step through the results. Scroll over the 3D view to zoom.

Expand the preview for a larger view with the same controls. Choose **Full model** to restore the original. **Base model** appears for supported variants. A merged mesh stays together. Browsing uses the loaded model and leaves the file unchanged.

## Add GitHub only if you want it

1. Choose **+ Add library → Add GitHub repository** and paste an HTTPS repository address. Git for Windows with Git Credential Manager handles sign-in. It may open a browser for authentication.
2. Confirm the suggested folder, enter a path like `Game/Art`, or clear it to show the root. The selection filters your gallery. GitHub grants access to the repository as a whole. Anyone seeing private code needs your trust.
3. The gallery fetches the thumbnail index and visible thumbnail images when available. Click a card to download the interactive preview into memory. Use **Cancel download** or **Retry** if necessary. **Copy to library** downloads and checks the selected files again before saving a separate copy.
4. With Write access, choose **Link checkout** and select the matching Git project's root to edit on disk. Use your regular Git workflow for pulls, commits and pushes. Refresh a tab to pick up updates. Close a tab through the sliders button.

Remote previews support regular Git files up to 100 MiB each. For Git LFS, download the files using Git LFS and open the local checkout. A copy with its dependencies must fit within 256 MiB.

## Share thumbnails

1. Open your local art folder. Select the sliders beside Refresh, enable **Share thumbnails** and save. Repeat on each creator’s PC for their own folder. This setting starts off.
2. Keep the app open while it generates WebP thumbnails. Reopen Library settings to see progress. The app includes draft images and models and skips ignored sources and dependencies in Git projects.
3. Review the generated files and include the **.artlibrary** folder in your normal commit and push. It belongs under the selected art folder. Other people should select that same folder on the default branch and refresh. A model without a thumbnail still opens on click.

The app checks for changes in the background while open. Turning sharing off stops generation. Already shared previews remain in the repository. The app never commits or pushes for you.

## Preview cache

Library settings shows memory used for recent GitHub downloads in this window. Choose **256 MB** (default), **512 MB** or **1 GB**. The app evicts older downloads first. **Clear cache** releases cached downloads without removing copied files. Rendering and playback use additional memory. Closing the browser page clears its cache.

## Requirements

64-bit Windows with a modern browser. Enable WebGL 2 for 3D. The tray icon needs .NET Framework 4.6.2 or newer. The optional `--desktop` window also needs WebView2 Runtime. The app bundles Python and the viewer. This build is unsigned. Only run a copy you trust. Keep executable files and the local `.art-cache` folder out of your game repository.
