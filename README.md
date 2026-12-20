<h1 align="center">Art Library</h1>

<p align="center">
  <strong>A Windows asset browser for local projects and GitHub repositories.</strong><br>
  Compare 3D models, review animations and copy selected assets with their textures.
</p>

<p align="center">
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/latest/download/ArtLibrary.exe"><strong>Download for Windows x64</strong></a>
  &nbsp; · &nbsp;
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip">Starport demo project</a>
  &nbsp; · &nbsp;
  <a href="tools/art_library/START.md">User guide</a>
  &nbsp; · &nbsp;
  <a href="https://github.com/Mikky1997/ArtLibrary/releases/latest">Release notes</a>
</p>

[![Art Library displaying six Starport models and a 3D preview of Comet](docs/screenshots/gallery.png)](docs/screenshots/gallery.png)

## Browse across projects

Open local folders and GitHub repositories in separate tabs. Search each library for models, textures, concept art, audio and video. Local libraries work offline.

<p align="center">
  <img src="docs/screenshots/tabs.png" alt="Two local projects and two GitHub repositories open in Art Library">
</p>

**Preview GitHub assets without cloning the repository.** Art Library loads the folder tree and available thumbnails first, then fetches models and textures on demand. Teams can [share thumbnails](tools/art_library/START.md#share-thumbnails) through the repository.

**Copy to library** transfers a model and its required textures to another project. Art Library checks for filename conflicts before copying and leaves the source files untouched.

## Compare up to three models

Compare GLB and FBX models across folders in the same library. Each tab keeps its own selection during the session.

| Linked views | Shared scene |
| :---: | :---: |
| [![Three synchronized views with a wireframe overlay on Echo](docs/screenshots/compare-linked.png)](docs/screenshots/compare-linked.png) | [![Comet, Echo and Dewdrop shown at relative scale in one scene](docs/screenshots/compare-shared.png)](docs/screenshots/compare-shared.png) |
| Rotate, pan and zoom in sync, or unlink cameras to adjust a single view. | View the models side by side on a common baseline through one camera. |

Both layouts support **Fit each** for comparing details and **Relative size** for checking scale. Use solid or textured surfaces with an optional wireframe overlay. Choose original, flat or smooth shading for one model or the group.

Play and scrub clips individually or together. **Sync progress** keeps animations at the same point in their cycle, even when their durations differ.

## Inspect model parts

Isolate a mesh or group while keeping the full model intact. The [Starport demo](https://github.com/Mikky1997/ArtLibrary/releases/download/v1.0.0/Starport-Demo.zip) shows how Comet’s 45 parts fit together.

| Complete model · 7 groups | Helmet · 12 parts |
| :---: | :---: |
| [![Comet with the model's seven mesh groups](docs/screenshots/parts.png)](docs/screenshots/parts.png) | [![Isolated helmet with individual visor, shell and light meshes](docs/screenshots/helmet.png)](docs/screenshots/helmet.png) |

## Open in Blender

Open a complete model or a comparison set in a fresh Blender scene. Each model gets its own collection. Rigged GLBs retain their skeletons and skin weights.

For [GitHub imports](tools/art_library/START.md#open-in-blender), open a temporary copy or keep the source files and textures locally.

## Trace Godot references

**Where Used** lists saved scenes and resources that reference an asset, including indirect references. Art Library blocks moves and deletions of referenced assets within the app. Unsaved edits and paths generated at runtime may be missing from the results.

<p align="center">
  <img src="docs/screenshots/usage.png" alt="Three Godot scenes reference Comet, with the matching line in Hangar.tscn expanded" width="520">
</p>

## Windows and updates

Run `ArtLibrary.exe` from a writable folder outside your project. The portable app opens in your default browser. It requires 64-bit Windows and WebGL 2 for 3D previews. The executable is unsigned.

Art Library checks for updates at startup by default. [In-place updates](tools/art_library/START.md#update-art-library) preserve the executable path and saved library tabs.

[GitHub access and file limits](tools/art_library/START.md#add-github-only-if-you-want-it) · [System requirements](tools/art_library/START.md#requirements) · [Build and test from source](docs/DEVELOPMENT.md)
