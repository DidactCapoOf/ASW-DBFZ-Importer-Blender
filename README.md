# ASW Character Importer

Import **Dragon Ball FighterZ** characters into **Blender** in one click. Every character arrives with
Arc System Works cel shading, an outline and a clean, animator-friendly rig: shaped controls, IK/FK,
a facial expression panel and per-axis stretch.

The project has two parts:

| Part | What it is |
|---|---|
| **ASW Character Importer** | Desktop app for **Windows, macOS and Linux**. Shows your character library, lets you pick a colour and options, and installs or updates the add-on in Blender from its own window. |
| **ASW Auto Rig** (Blender add-on) | Does the work inside Blender: imports the model, applies textures and shader, cleans up leftover pieces and builds the rig. |

> Current version: **1.0**. Guilty Gear is listed as *Coming soon*.

> [!IMPORTANT]
> ## 🎨 You also need the Arc System Works shader by Aerthas
>
> The cel shading comes from **Aerthas' free shader**, which is **not included** in this download.
> Get it here (it only takes a minute):
>
> ### 👉 [github.com/Aerthas/BLENDER-Arc-System-Works-Shader](https://github.com/Aerthas/BLENDER-Arc-System-Works-Shader)
>
> 1. Open the link above.
> 2. In the file list, click **`Arc System Works Blender Shader.blend`**.
> 3. On the file page, click the **Download raw file** button (the ⬇ arrow at the top right of the file box).
>    *Alternative:* green **Code** button › **Download ZIP**, then extract the ZIP.
> 4. Save the `.blend` anywhere you like, for example in `Documents`.
> 5. Open **ASW Character Importer** and click **Choose shader file** in the yellow bar, then pick that `.blend`.
>
> You only do this once: the app keeps your copy and puts it into the add-on on every install and update.
> The shader is © Aerthas and released under its own licence (GPL-3.0); please star and support the original project.

---

## Contents

1. [Legal notice](#legal-notice)
2. [Requirements](#requirements)
3. [Quick install](#quick-install)
4. [Preparing your character library](#preparing-your-character-library)
5. [Using the app](#using-the-app)
6. [What the importer does](#what-the-importer-does)
7. [The rig](#the-rig)
8. [Character codes](#character-codes)
9. [Troubleshooting](#troubleshooting)
10. [Known issues](#known-issues)
11. [Building from source](#building-from-source)
12. [How it works](#how-it-works)
13. [Repository layout](#repository-layout)

---

## Legal notice

- This project **does not include or download** any game files: models, textures, images or portraits.
  It does not decrypt or extract the game's `.pak` files either. It only works with folders you exported
  from **your own copy** of the game with tools such as umodel or FModel.
- *Dragon Ball FighterZ* belongs to Bandai Namco and Arc System Works. Dragon Ball belongs to Bird Studio/Shueisha
  and Toei Animation. This project is not affiliated with any of them.
- The **Arc System Works Blender Shader** is the work of **Aerthas** and **is not redistributed in this
  repository**. Get it from [its repository](https://github.com/Aerthas/BLENDER-Arc-System-Works-Shader)
  (see the box above for a step-by-step guide).
- Respect the game's terms and use the models for personal and fan purposes.

## Requirements

- **Windows 10/11**, **macOS 11+** (Apple Silicon or Intel) or **Linux** (x64).
- For the app window: Microsoft Edge on Windows (built in). On macOS and Linux, Google Chrome, Chromium, Edge or Brave
  gives it its own window; without them it opens as a tab in your default browser (Safari, Firefox…) and works the same.
- **Blender 4.2 or newer** (tested with Blender 5.1.2).
- DBFZ characters exported as **glTF** (`.gltf` + `.bin`) with their textures (`.dds`, `.png` or `.tga`)
  and the materials' `*.props.txt` files.
- Aerthas' [Arc System Works Blender Shader](https://github.com/Aerthas/BLENDER-Arc-System-Works-Shader) `.blend` file
  (free; see the box at the top).

## Quick install

1. Download the file for your system from the **Releases** page (or build it, see below):

   | System | File | How to open it |
   |---|---|---|
   | Windows | `ASW Character Importer.exe` | Double-click. If SmartScreen warns you, click *More info › Run anyway*. |
   | macOS (M1/M2/M3/M4) | `ASW-Character-Importer-macOS-Apple-Silicon.zip` | Unzip, move the app to *Applications*, then **right-click › Open** the first time (the app isn't signed by Apple). |
   | macOS (Intel) | `ASW-Character-Importer-macOS-Intel.zip` | Same as above. |
   | Linux | `ASW-Character-Importer-Linux-x64.tar.gz` | `tar -xzf ASW-Character-Importer-Linux-x64.tar.gz && ./asw-character-importer` |

2. Open it. No installation needed.
3. In the yellow bar, click **Install add-on**. The app:
   - finds your Blender versions (Windows: `%APPDATA%\Blender Foundation\Blender\<version>`,
     macOS: `~/Library/Application Support/Blender/<version>`, Linux: `~/.config/blender/<version>`),
   - copies the add-on to `scripts\addons\asw_autorig`,
   - adds `scripts\startup\asw_autorig_autoenable.py`, which switches the add-on on every time Blender starts.
4. If Blender is already open with an add-on version that can reload itself (1.0 or newer), the new add-on
   loads right away. Otherwise **close Blender and open it again**.
5. **Add Aerthas' shader** (the public release doesn't include it): download
   `Arc System Works Blender Shader.blend` from [Aerthas' repository](https://github.com/Aerthas/BLENDER-Arc-System-Works-Shader)
   (step-by-step guide in the box at the top), then click **Choose shader file** in the app's bar and pick it. You only do this once:
   the app keeps your copy and puts it into the add-on on every install or update.
   (Alternative: in Blender, *Edit › Preferences › Add-ons › ASW Auto Rig › Arc System Works shader (.blend)*.)

To remove it, use **Uninstall add-on** in the same bar. Characters already in your scenes stay as they are.

> You can also install `asw_autorig.zip` by hand: *Edit › Preferences › Add-ons › Install from Disk*.
> It works the same way, but won't reload itself when you update.

## Preparing your character library

Put all exported characters in one folder, **one subfolder per character named with its three-letter code**.
This is the layout the exporter produces:

```
DBFZ Characters\
├─ AEN\
│  └─ Costume01\
│     ├─ Mesh\AEN_body.gltf, AEN_body.bin
│     └─ Material\
│        ├─ Base\      AEN_ilm.dds, AEN_detail.dds, AEN_decal.dds, MI_BaseBody.props.txt, MI_DecalBody.props.txt
│        ├─ Color01\   AEN_base.dds, AEN_Sss.dds, MI_BaseBody.props.txt
│        ├─ Color02\   …
│        └─ …
├─ GKN\
├─ MTF\        ← has no textures of its own: uses the folder its materials point to (MTN)
└─ CMN\        ← shared game data: the app ignores it
```

- Each `ColorNN` folder is a colour palette and shows up in the app as **Colour N**.
- Texture names are read from the `*.props.txt` files, so nothing needs renaming.
- Each tile's picture is saved as `portrait.png` inside the character's folder.

## Using the app

1. Open **ASW Character Importer**.
2. In **Exported characters**, type your library folder and click **Rescan**. The app remembers it.
3. Pick a character. Use the search box to filter by name.
4. In the right-hand panel:
   - **Add picture**: choose one of your own images (PNG, JPG or WebP) and frame it (drag to move, mouse wheel
     or slider to zoom). If your image shows several characters, frame the one you want. You can also drop an
     image onto a tile.
   - **Name**: change the displayed name.
   - **Colour**: the palette.
   - **Look**: Arc System Works shader, outline and *Fix scene colours* (switches the scene to *Standard* so
     colours don't look washed out under AgX).
   - **Rig**: animation rig, arms and legs starting in IK, and *Ready to Append* (one clean collection with the
     control shapes hidden, ready to Append from other projects).
5. Click **Send … to Blender**. A few seconds later the character is in your scene. *What Blender did* shows the report.

You can browse the library without Blender open; to send characters, Blender has to be open with the add-on.
If Blender is installed but closed, the bar offers **Open Blender**.

You can also open the app from Blender: sidebar (**N**) › **ASW Rig** tab › **Open Character Importer**.

## What the importer does

Every DBFZ character carries different pieces, so the importer recognises them by their shape rather than by
material slot number:

| Piece | What it is | What happens |
|---|---|---|
| Body | The main mesh | *FighterZ* material with base, shadow (SSS), ILM and detail |
| Alternate layer | Low-poly copy of the body just above its surface | Moved to `XXX_AltBody` (hidden); otherwise it covers the body |
| Face decal | Lines and marks on the skin | *Decal/Damage* material; red damage marks are neutralised |
| Damage layer | Decal covering the whole body (torn clothes, bruises) | Moved to `XXX_Damage` (hidden); turn it on for the damaged look |
| Effects | Shells much larger than the body (auras) | Moved to `XXX_Effects` (hidden) |
| Own pieces | Hair, armour, accessories | Stay visible |
| Junk cubes | 8-vertex meshes from the exporter | Hidden |

Also:

- **Textures**: read from the game's `*.props.txt` files (name/value order doesn't matter), preferring textures
  named after the character (for example `GBR_base` over `GLR_base`). All are loaded with *Channel Packed* alpha,
  because the game stores masks in the alpha channel.
- **Outline**: Solidify modifier with the *Outline - FighterZ* material; its thickness follows the vertex-colour alpha.
- **Hair under a helmet**: if the costume has helmet bones and hair weighted to its hair bones, a Mask modifier hides it.

## The rig

- Shaped controls on every bone and tidy bone collections.
- **IK/FK** for arms and legs, with switches on `CTL-root` (`IK_arm_L/R`, `IK_leg_L/R`).
- **Per-axis stretch** inside each control, without passing on to children. Scale the whole character with the
  object scale.
- Independent waist, hips, head and neck; half-follow shoulders and forearm twist.
- **FACE panel** with sliders for brows, eyelids, mouth, jaw and lips.
- **Ready to Append**: everything goes into the `XXX_Character` collection with the control shapes hidden.
- Works with every DBFZ skeleton tested (from 251 to 581 bones).

**ASW Rig › Rig Tools** tab: **Auto Rig / Rebuild Rig** on any selected DBFZ armature, and **Prepare for Append**.

## Character codes

Names are built into the app (`app/library.go`) and the add-on (`bridge.py`). Codes not on the list show as
*Unnamed XXX* and can be renamed in the app.

| Code | Character | Code | Character |
|---|---|---|---|
| AEN | Android 18 | GSN | Great Saiyaman (Gohan) |
| AEP | Android 18 (Casual) | GTL | Gotenks |
| ASN | Android 16 | HTN | Hit |
| AVN | Android 17 (Ranger) | JCN | Jeice |
| AVP | Android 17 | JND | Giant Janemba |
| BDN | Bardock | JNN | Janemba |
| BLN | Bulma | JRN | Jiren |
| BRS | Broly (DBZ) | KAN | Kefla |
| BSN | Beerus | KEN | Caulifla |
| BTN | Burter | KFS | Kefla |
| BUK | Kid Buu | KRN | Krillin |
| BUN | Majin Buu | KSN | Supreme Kai |
| CEN | Cell | KSO | Elder Kai |
| CHN | Cheelai | MGK / MGS | Goku (Ultra Instinct) |
| CLF | Cooler | MTF / MTN | Master Roshi |
| CZN | Chiaotzu | NHY | Gogeta (SSGSS) |
| ESF / EST | Broly (DBS) | NPN | Nappa |
| FRN | Frieza | OSM | Super Baby 2 |
| GBR | Goku Black | PCN | Piccolo |
| GDN | Guldo | SGN | Goku (GT) |
| GFF | Gogeta (Super Saiyan 4) | TNN | Tien |
| GGL | Gotenks ghost | TON / TOA / TOZ / TOP | Android 21 (normal / Evil / Good / Lab coat) |
| GHT | Teen Gohan | TRS | Future Trunks |
| GHU | Adult Gohan | VDN / VDL | Videl / Videl (Pigtails) |
| GKB | Goku (SSGSS) | VGN / VGS / VGB | Vegeta / Super Saiyan / SSGSS |
| GKN | Goku | VTB | Vegito (SSGSS) |
| GKS | Goku (Super Saiyan) | YMN | Yamcha |
| GNN | Ginyu | ZMB | Fused Zamasu |
| GON | Goten | DGF | Goku (Daima) |

## Troubleshooting

**The window says "Blender not connected" while Blender is open.**
The add-on isn't loaded. Click **Install add-on** or **Update add-on** and restart Blender. With several Blender
windows open, the app connects to the one with the newest add-on.

**"A different add-on version is installed".**
Click **Update add-on**. With add-on 1.0 or newer open it reloads by itself; older versions need a Blender restart.

**Colours look washed out.**
Turn on *Fix scene colours*, or in Blender set *Render Properties › Color Management › View Transform: Standard*.
There's also a button in the **ASW Rig** tab.

**"Shader file missing" when importing.**
The add-on doesn't have Aerthas' `.blend` yet: click **Choose shader file** in the app (see Quick install, step 5).

**I want to see the damage layer or the alternate body.**
In the Outliner, inside `XXX_Character`, turn on `XXX_Damage` or `XXX_AltBody`.

**Where are the logs?**
App: `%LOCALAPPDATA%\ASW Character Importer\app.log` (Windows), `~/Library/Application Support/ASW Character Importer/app.log`
(macOS), `~/.local/share/asw-character-importer/app.log` (Linux). Add-on: *Window › Toggle System Console* in Blender.

## Known issues

- **Goten (GON)** has two hairstyles mixed together (base and Super Saiyan), weighted to the same bones. They still
  need separating, plus a Base / Super Saiyan option.
- **Great Saiyaman (GSN)**: strands of hair poke through the helmet.
- **Broly (DBZ)**: the hair can look lighter than in the game.
- Only some characters have been checked by eye. If one looks wrong, open an *issue* with a screenshot.

## Building from source

You need **Go 1.24+**. Optional: copy Aerthas' `.blend` to `addon/asw_autorig/assets/asw_shader.blend` to bundle
it in **your own** build (don't commit it to the repository).

```bash
# Linux / macOS / WSL (builds the Windows, macOS and Linux apps)
./scripts/build.sh
```

```powershell
# Windows
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

Output in `dist/`:

- `ASW Character Importer.exe`, `ASW-Character-Importer-macOS-*.zip`, `ASW-Character-Importer-Linux-x64.tar.gz`:
  the app for each system, with the add-on and the interface built in.
- `asw_autorig.zip`: the add-on on its own.

The `.github/workflows/build.yml` workflow builds on every push and publishes a Release when you push a `v*` tag
(for example `git tag v1.0.0 && git push --tags`).

To try the app on Linux during development:

```bash
cd app && go build -o /tmp/asw-app . && ASW_NO_WINDOW=1 /tmp/asw-app   # opens http://127.0.0.1:47820/
```

## How it works

```
┌───────────────────────────┐   local HTTP (127.0.0.1:47820)  ┌──────────────────────────┐
│ Window (browser app mode) │ ──────────────────────────────▶ │ ASW Character Importer   │
│ interface: web/index.html │                                 │ .exe (Go)                │
└───────────────────────────┘                                 │ · reads the library      │
                                                              │ · DDS → PNG thumbnails   │
                                                              │ · installs the add-on    │
                                                              └────────────┬─────────────┘
                                                                           │ local HTTP (47811–47813)
                                                              ┌────────────▼─────────────┐
                                                              │ Blender + add-on         │
                                                              │ bridge.py → core_import  │
                                                              │ → core_rig → core_prepare│
                                                              └──────────────────────────┘
```

- The app serves the interface and opens it in its own browser window (`--app` mode of Edge/Chrome/Chromium/Brave,
  with a private profile in the app's data folder), or in a tab of the default browser. It quits when you close it.
- The add-on opens an HTTP bridge on the first free port between 47811 and 47813. All `bpy` work runs on Blender's
  main thread through `bpy.app.timers`.
- **Security**: both servers listen on `127.0.0.1` only, check the `Host` header (against DNS rebinding), refuse CORS
  pre-flights and require the `X-ASW: 1` header and a JSON body on every request that changes something, so other
  websites open in your browser can't drive Blender. Images are only served from inside the library folder.
- **Hot reload**: `POST /api/reload` on the bridge disables the add-on, clears its modules and enables it again from disk.

## Repository layout

```
addon/asw_autorig/
  __init__.py       registration, panels, operators and preferences (shader path)
  bridge.py         local server inside Blender, names, reload
  core_import.py    import, textures, piece detection, shader, outline
  core_rig.py       rig (controls, IK/FK, face panel, stretch)
  core_prepare.py   clean collection for Append
  ddsthumb.py       pure-Python DDS thumbnails
  app/index.html    interface (the same in the app and in the add-on's fallback mode)
  assets/           (empty in the repository: Aerthas' .blend goes here in your build)
app/                desktop app in Go for Windows, macOS and Linux (server, library, DDS, installer)
scripts/            build.sh and build.ps1
.github/workflows/  automatic builds and Releases
```

---

Made by diegolit9 with help from Claude.
