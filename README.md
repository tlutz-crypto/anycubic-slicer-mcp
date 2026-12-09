<p align="center">
  <a href="#anycubic-slicer-mcp-windows-fork"><img src="docs/assets/hero.svg" alt="Anycubic Slicer MCP: your AI agent slices, checks and tunes your 3D prints in Anycubic Slicer Next" width="100%"></a>
</p>

<p align="center">
  <a href="https://github.com/pri-te-sh/anycubic-slicer-mcp"><img alt="Fork of pri-te-sh/anycubic-slicer-mcp" src="https://img.shields.io/badge/fork%20of-pri--te--sh%2Fanycubic--slicer--mcp-005aff"></a>
  <img alt="Version 1.6.1" src="https://img.shields.io/badge/version-1.6.1-005aff">
  <img alt="Windows and macOS" src="https://img.shields.io/badge/platform-Windows%20%7C%20macOS-005aff">
  <img alt="Python 3.10 or newer" src="https://img.shields.io/badge/python-3.10%2B-005aff">
  <a href="https://modelcontextprotocol.io"><img alt="MCP server" src="https://img.shields.io/badge/MCP-server-005aff"></a>
  <a href="LICENSE"><img alt="MIT licence" src="https://img.shields.io/badge/licence-MIT-005aff"></a>
  <a href="CONTRIBUTING.md"><img alt="PRs welcome" src="https://img.shields.io/badge/PRs-welcome-005aff"></a>
</p>

<p align="center">
  <a href="https://github.com/pri-te-sh/anycubic-slicer-mcp"><b>Original project</b></a> ·
  <a href="#whats-different-in-this-fork">What's new</a> ·
  <a href="#install">Install</a> ·
  <a href="docs/windows-setup.md">Windows setup</a> ·
  <a href="#tools">Tools</a> ·
  <a href="#faq">FAQ</a> ·
  <a href="CONTRIBUTING.md">Contribute</a>
</p>

# Anycubic Slicer MCP (Windows fork)

> **This is a fork of [pri-te-sh/anycubic-slicer-mcp](https://github.com/pri-te-sh/anycubic-slicer-mcp)** by pcb, MIT licence. All credit for the original server
> (slicing, previews, print doctor, project planning, LAN and cloud printing) goes to that project. This fork adds
> Windows support for the slicer-window tools, print watching, multi-material support settings and fixes found while
> using it daily on a **Kobra S1 with ACE Pro** under Windows 11. Changes are listed below and in
> [CHANGELOG.md](CHANGELOG.md). If you're on macOS, or don't need these additions, use the original.

## What's different in this fork

| Area | Change |
|---|---|
| Slicer window on **Windows** | `slicer_screenshot` / `slicer_click` / `restart_slicer` and the Anycubic Cloud tools now work on Windows (upstream: macOS only). Uses the Win32 API and the built-in Windows OCR, no extra permissions. Works on 4K/scaled displays and second monitors, restores a minimised window, keeps dropdown popups open. |
| Keyboard and text input | `slicer_click(key=...)` takes combinations (`ctrl+i`, arrows, `shift+tab`...) and `type_text=` types into a field. Keys that could press a button (Enter, Space, Delete, letters...) need your yes, like guarded buttons. |
| Sign-in prompts | An Anycubic cloud "Login Expired" prompt is detected and reported as `blocked_by`; all window input is refused until you deal with it. The server never signs in. |
| **`watch_print`** (new) | One call: live status, a camera photo, a checklist of what to look for at this stage (first layer / later) and the slice settings of the running file, for spotting problems and tuning the next print. |
| Multi-material supports | `slice_model` gets `support_filament`, `support_interface_filament` (e.g. a PLA release layer under PETG) and `prime_tower_position`, and reports which filament really printed base and interface. |
| Prime tower collisions | "G-code path conflict ... WipeTower" is turned into a clear error with what to change. |
| `open_in_slicer` with presets | With `process` / `filaments` / support settings / `prime_tower_position` / `object_position`, a model is opened as a project with exactly those settings (the window otherwise resets the process preset when it loads an STL). |
| Mixed nozzle temperatures | PETG + PLA is refused by the slicer's command line even when *Remove mixed temperature restriction* is on in Preferences; that preference only applies to the window. The server never bypasses the check. If your slicer build has the `allow_mix_temp` command-line option (newer OrcaSlicer/BambuStudio bases), it is passed on **only** when you enabled the preference. Anycubic Slicer Next 2.0.0.7 doesn't have it, so the error explains the window route. |
| `send_print` with plain `.gcode` | Accepts the `.gcode` that the window's export dialog writes (requires `slots=[...]`); reads model, filaments, time and weight from its header. Same preview and confirmation as before. |
| Material families | PLA, PLA+, PLA Galaxy... may share an ACE slot (noted in the preview); PETG into a PLA slot is still refused. |
| Exact model check | A file sliced for the Kobra S1 Max is no longer accepted by a Kobra S1 (the old check matched substrings). |
| Windows fixes | Reads the slicer's settings file with its MD5 checksum line (user presets, current selection and multi-filament selection were missing before) and writes the checksum back correctly; fixes a crash on German Windows (`'NoneType' object has no attribute 'lower'`); closes the slicer like clicking its X. |

Tested end to end on a **Kobra S1** (firmware 2.7.2.7, ACE Pro) with **Anycubic Slicer Next 2.0.0.7 on Windows 11**:
finding the printer, status, camera, `watch_print`, the `send_print` preview and a real LAN print start with ACE slot
mapping, slicing with support filaments, prime tower conflict detection, opening projects with presets, screenshots,
clicks and dropdowns in the window. Not tested on real hardware: printing a plain `.gcode` (preview only), the
"Login Expired" prompt (unit tests only).

---

**Anycubic Slicer MCP** is an open-source [Model Context Protocol](https://modelcontextprotocol.io) server for **Anycubic Slicer Next** on Windows and macOS. It lets Claude, Cursor, Codex, Antigravity, DeepSeek Harness or any other MCP client slice STL, 3MF, OBJ and STEP files, preview the G-code and plan a print before you commit filament to it.

You can ask for things like:

- "Slice gear.stl for my Kobra X with 20% gyroid and three walls, and show me layer 12."
- "Here's a photo of my new spool. Make a filament profile from the label."
- "This print came out stringy and the corners lifted. What should I change?"
- "This bracket gets bent from the side. Make it stronger and tell me what that costs in time."
- "How much filament does this two-colour print waste on colour changes?"
- "Here's a zip of the whole robot kit. Plan the plates, ask me what's unclear, then slice it."
- "My print just paused. What's wrong, and can it carry on?"
- "Send it to the printer. I've cleared the bed."

The server drives the slicer's own command line on your computer, so you check the preview before anything is printed. It can also send a print to your printer and watch it: directly over LAN mode, or through the slicer window when the printer stays on Anycubic Cloud. Anything that starts, pauses or stops a print waits for your yes in the chat.

## What it does

### Slice from a sentence

`slice_model` takes preset names (or the selection in the slicer window) and any setting override by name: infill, walls, supports, brim, layer height, temperatures. It handles rotation, scale, copies and multi-colour plates, and writes both a `.gcode` file and a printer-ready `.gcode.3mf`.

A real run on the example gear, with a Kobra X and 0.4 mm nozzle: **30m 48s, 9.66 g of PLA, 45 layers at 0.2 mm.**

### See the toolpaths before printing

| One layer, coloured by feature | Every layer, shaded by height | Shareable print card |
|---|---|---|
| <img src="docs/assets/preview-layer-12.png" alt="Layer 12 of the gear with outer walls, inner walls and gyroid infill" width="260"> | <img src="docs/assets/preview-all-layers.png" alt="All 45 layers of the gear shaded from dark blue at the bed to light blue at the top" width="260"> | <img src="docs/assets/print-card.png" alt="Print card showing print time, filament, layers, infill, walls and printer" width="260"> |

`preview_gcode` also draws a side view for checking overhangs and supports. `animate_layers` saves a GIF of the print building up.

### Filament profile from a photo of the label

Your agent reads the spool label (brand, material, colour, temperature ranges, weight) and `create_filament_profile` turns it into a preset that inherits from the closest one your printer already has. It shows a preview first and saves only when you confirm. Spools can go into a small local inventory, so the agent can tell you which one has enough left for the next print.

### Print doctor

Send photos of a failed print. The agent matches what it sees to one of 13 defects (stringing, warping, layer adhesion, first layer, under and over extrusion, elephant foot, ringing, overhangs, bridging, top surface, layer shift and seams). `diagnose_print` then suggests setting changes based on the presets you used. When two fixes would push the same setting in opposite directions, it reports the conflict and leaves that setting alone.

### Stronger parts

Tell it how the part is loaded (tension, compression, bending, impact or torsion) and in which direction. `analyze_strength` looks for thin waists in the shape and recommends an orientation and settings. `find_best_orientation` ranks ways to lay the model on the bed for least support, speed, strength, bed adhesion or a balance of them.

### Multi-colour waste

On a single-nozzle printer every colour change flushes filament. In a test on a Kobra X with two 15 mm cubes, one black and one white, 8.31 g of a 9.99 g print went to colour changes. `optimize_multicolor` measures that waste for your model, tests settings that might reduce it, and recommends one only if every colour is kept and it saves filament. It also suggests layout changes.

### Whole projects, with questions first

Point the agent at a folder or a .zip of parts. `plan_project` finds every model and reads counts from names like `clip_x4.stl` and from a README. It lays each part in its best orientation and packs the parts onto plates. You can group for the fewest plates or by colour, cap each plate at a number of hours, and keep parts that need supports together.

It doesn't guess when the files are unclear. It returns questions for the agent to put to you, and the blocking ones must be answered before `slice_project` will run:

- two versions of the same part (`lid_v1`, `lid_v2`): which to print?
- a part only a few millimetres across: exported in inches or cm?
- a part bigger than the bed: scale it or skip it?
- parts with no count anywhere: one of each?
- files that look like test pieces: leave them out?
- broken meshes, colour groups, and whether supported parts get their own plates

Each plate is sliced as its own `.gcode.3mf`. If the slicer can't fit everything on a plate, the extras move to the next one. In a test with an 11-file kit, three questions settled it and the result was one plate of 14 pieces: 2h 32m 23s and 71.62 g.

### Send and watch prints

A Kobra X runs either in LAN mode or on Anycubic Cloud, not both: with LAN mode on, the cloud and the phone app's remote control stop. The server works with either.

**LAN mode** (printer screen: Settings > Network > LAN Mode). The server talks to the printer directly over your network, using the protocol the community has documented for the Kobra X, S1 and Kobra 3 family. No Anycubic account is involved.

- `printer_status` reports the state, the job's progress and time left, nozzle and bed temperatures against their targets, the filament in each slot, how the last print ended, and any error code with Anycubic's meaning and a link to the fix.
- `printer_camera_snapshot` takes a photo with the built-in camera so the agent can look at the bed.
- `send_print` uploads a sliced `.gcode.3mf` and starts it. First it shows what will happen: the file's time and weight, which slot each filament comes from, and whether the printer is idle and is the model the file was sliced for. It refuses a filament that doesn't match the slot's material.
- `control_print` pauses, resumes or stops the current print.
- `watch_print` combines status, a camera photo, a stage-specific checklist and the running file's settings.

**Anycubic Cloud** (LAN mode off, so the phone app keeps working). Anycubic doesn't publish a cloud API, so the server goes through the slicer window, which is already signed in to your account. The server never sees your login.

- `cloud_printer_status` reads the window's Workbench screen: state, job, progress, layer, time left, temperatures, part fan, firmware and the loaded slots, plus a screenshot. With `camera=True` it also starts the Workbench camera and returns a picture of the bed, then stops the stream again.
- `print_from_slicer` opens the window's Start Print dialog for the plate you sliced there and reads it back: task, time, weight, filament, printer and whether it can take the job. It presses Start Print only after you confirm, and only if the dialog still shows the same plate.

Starting, pausing, resuming and stopping always go in two steps: the tool previews what it will do, the agent asks you, and it acts only after you say yes in the chat.

Tested on a Kobra X with firmware 2.0.2.8 and Anycubic Slicer Next 2.0.0.3 on macOS:

| | Tested on the real printer | Not yet tested on the real printer |
|---|---|---|
| LAN mode | finding it, status, camera, the `send_print` preview, refusing PETG into a PLA slot, refusing to pause an idle printer | the actual upload and start; pause, resume and stop (tested against a simulated printer) |
| Anycubic Cloud | reading a live print from the Workbench, the camera, reading the Start Print dialog, refusing to start while the printer is busy, starting a first-layer test and following it through download, levelling and printing to the end | pausing or ending from the Workbench |

### Drive the slicer window

Some things only the window does, so the agent can use it too (Windows and macOS):

- `restart_slicer` closes the window the normal way and reopens it with the presets you chose selected and a file open. The window only loads new presets when it starts. It never force-quits: if the window is asking whether to save a project, it tells the agent to ask you.
- `slicer_screenshot` returns a picture of just the slicer's window and the text in it.
- `slicer_click` clicks a button by its label, for example `Slice plate` or `Cancel`. Clicks only land inside the slicer window, and only while it's in front. Buttons that start, send, pause, stop, delete or discard something are refused unless you've said yes to that exact click.

On macOS, screenshots need Screen Recording permission and clicks need Accessibility permission for the app that runs the server (System Settings > Privacy & Security). Both are your call. On Windows nothing needs to be granted; the slicer must not run as administrator (Windows would drop the clicks). See [docs/windows-setup.md](docs/windows-setup.md).

### Calibration prints

`make_calibration_print` generates and slices a temperature tower (it changes the nozzle temperature at each block for you), flow-ratio cubes, retraction towers, or five first-layer squares spread across the bed.

### Planning and cost

`compare_slices` runs up to eight variants side by side. `estimate_cost` adds electricity and any labour or markup. `check_bed_fit` says whether a model fits and suggests a 45° turn, scaling, laying it down or splitting it if it doesn't.

## Install

You need:

1. Anycubic Slicer Next, installed from Anycubic's website and opened once, with your printer selected.
2. [uv](https://docs.astral.sh/uv/getting-started/installation/).

Then install this fork straight from GitHub:

```bash
uv tool install --python 3.13 git+https://github.com/tlutz-crypto/anycubic-slicer-mcp
```

That puts an `anycubic-slicer-mcp` command on your PATH (`uv tool dir --bin` prints where). For camera snapshots and
`watch_print` you also need [ffmpeg](https://ffmpeg.org/) (Windows: `winget install Gyan.FFmpeg`).

> The package `anycubic-slicer-mcp` on PyPI and in the MCP Registry is the **original** project, without the changes
> in this fork. Windows users: follow [docs/windows-setup.md](docs/windows-setup.md) for a step-by-step guide.

### Let your agent set it up

Copy this into Claude Code, Cursor, Codex, Antigravity or another coding agent.

```text
Set up the Anycubic Slicer MCP server, Windows fork (https://github.com/tlutz-crypto/anycubic-slicer-mcp), on this computer and connect it to the AI app you are running in.

1. Check that Anycubic Slicer Next is installed. On macOS look for /Applications/AnycubicSlicerNext.app; on Windows look for C:\Program Files\AnycubicSlicerNext\AnycubicSlicerNext.exe. If it is missing, stop and ask me to install it from Anycubic's website and open it once.
2. Check that uv is installed (run: uv --version). If it is not, show me the official install command from https://docs.astral.sh/uv/getting-started/installation/ and wait for me to run it.
3. Install the server:
   uv tool install --python 3.13 git+https://github.com/tlutz-crypto/anycubic-slicer-mcp
4. Find the full path of the anycubic-slicer-mcp command (run: uv tool dir --bin).
5. Register it as a stdio MCP server named "anycubic-slicer" in the app you are running in. It needs no arguments or environment variables.
   - Claude Code: claude mcp add anycubic-slicer --scope user -- anycubic-slicer-mcp
   - Codex: codex mcp add anycubic-slicer -- anycubic-slicer-mcp
   - DeepSeek Harness: add an insert entry for the @deepseek-ai/dsh-mcp-client plugin (serverName anycubic-slicer, transport stdio, command anycubic-slicer-mcp) to ~/.dsh/profiles/<profile>/cordis.patch.yml.
   - Cursor, Claude Desktop, Antigravity and others: add {"mcpServers": {"anycubic-slicer": {"command": "<full path from step 4>"}}} to the app's MCP config, keeping any servers already there.
6. Tell me if the app needs a restart to load the server. Once it's loaded, call the slicer_status tool and tell me which printer, process and filament it found.

Don't change anything else on my system, and ask before running any command that needs administrator rights.
```

### Or add it yourself

**Claude Code**

```bash
claude mcp add anycubic-slicer --scope user -- anycubic-slicer-mcp
```

**Codex**

```bash
codex mcp add anycubic-slicer -- anycubic-slicer-mcp
```

**DeepSeek Harness**: put this in `~/.dsh/profiles/desktop/cordis.patch.yml` (or your profile's folder), replacing the `[]` that's there, then restart Harness. It uses Harness's built-in `@deepseek-ai/dsh-mcp-client` plugin.

```yaml
- insert:
    - id: mcp-anycubic-slicer
      name: '@deepseek-ai/dsh-mcp-client'
      config:
        serverName: anycubic-slicer
        transport: stdio
        command: anycubic-slicer-mcp
```

**Cursor** (`~/.cursor/mcp.json`), **Claude Desktop** (`claude_desktop_config.json`), **Antigravity** and most other clients:

```json
{
  "mcpServers": {
    "anycubic-slicer": { "command": "anycubic-slicer-mcp" }
  }
}
```

Desktop apps often don't inherit your shell's PATH. If the server doesn't start, use the full path from `uv tool dir --bin`, for example `/Users/you/.local/bin/anycubic-slicer-mcp` or `C:\Users\you\.local\bin\anycubic-slicer-mcp.exe`.

**VS Code** (`.vscode/mcp.json`):

```json
{
  "servers": {
    "anycubic-slicer": { "type": "stdio", "command": "anycubic-slicer-mcp" }
  }
}
```

Then ask your agent to call `slicer_status`. It should report the printer you selected in the slicer.

### Update or remove

```bash
uv tool install --force --python 3.13 git+https://github.com/tlutz-crypto/anycubic-slicer-mcp
uv tool uninstall anycubic-slicer-mcp
```

On Windows, quit the MCP client (for Claude Desktop also from the system tray) before updating: a running server
locks its files and the update fails with "Access is denied".

## Tools

| Group | Tool | What it does |
|---|---|---|
| Slice | `slicer_status` | Finds the slicer and reports the printer, process and filament selected in it |
| | `list_presets` | Printer, process and filament presets, filtered to your printer |
| | `get_preset` | A preset's settings with inheritance resolved, or a search for setting names |
| | `save_user_preset` | Saves your own preset so it shows up in the slicer app |
| | `model_info` | Size, volume, triangles, pieces, watertight check and build-volume fit |
| | `slice_model` | G-code and `.gcode.3mf` with overrides, rotation, scale, copies, multi-colour, support/interface filament and prime tower position |
| | `open_in_slicer` | Opens a file in the slicer window, optionally as a project with exact presets, supports, prime tower and part position |
| Look | `gcode_summary` | Time, filament, cost, layers, first-layer time, colour changes, key settings |
| | `preview_gcode` | Top view of one layer or all layers, or a side view |
| | `animate_layers` | GIF of the print building up |
| | `print_card` | 1200×630 summary image |
| Plan | `compare_slices` | Up to eight variants compared on time, filament and cost |
| | `find_best_orientation` | Ranks orientations by goal |
| | `analyze_strength` | Orientation and settings for how the part is loaded |
| | `check_bed_fit` | Fit check with suggestions |
| | `estimate_cost` | Filament, electricity and extras |
| Filament | `create_filament_profile` | Filament preset from a spool label |
| | `add_spool` / `list_spools` / `update_spool` | Local spool inventory |
| Whole projects | `plan_project` | Plates for every part in a folder or .zip, plus the questions to ask you first |
| | `slice_project` | Slices an approved plan, one `.gcode.3mf` per plate |
| Fix and tune | `diagnose_print` | Causes and setting changes for print defects |
| | `make_calibration_print` | Temperature tower, flow, retraction or first-layer test, sliced |
| | `optimize_multicolor` | Measures and reduces colour-change waste |
| Printer (LAN mode) | `find_printers` | Finds Anycubic printers on your network and whether LAN mode is on |
| | `printer_status` | State, job, temperatures, errors explained, loaded filament and ACE slots |
| | `printer_camera_snapshot` | One photo from the printer's camera (needs ffmpeg) |
| | `send_print` | Uploads a sliced `.gcode.3mf` or `.gcode` and starts it, after you confirm |
| | `watch_print` | Status, camera photo, what to check now and the running file's settings |
| | `control_print` | Pause, resume or stop the current print, after you confirm |
| Printer (Anycubic Cloud) | `cloud_printer_status` | The printer's state and job, read from the slicer window's Workbench |
| | `print_from_slicer` | Starts the plate open in the slicer window through its Start Print dialog, after you confirm |
| Slicer window (Windows, macOS) | `restart_slicer` | Reopens the window with chosen presets selected and a file open |
| | `slicer_screenshot` | A picture of the slicer window and the text in it |
| | `slicer_click` | Clicks by label or position, presses keys, types text; print, stop and delete buttons and risky keys need your yes |

It also ships seven prompts that walk the agent through common jobs: `setup_check`, `filament_from_label`, `diagnose_from_photos`, `make_it_stronger`, `multicolor_waste`, `print_this_project` and `check_my_printer`.

## Safety

- Nothing starts, pauses, resumes or stops a print without your yes in the chat. Each of those tools previews first, and the agent is told never to act on its own.
- The server never connects to Anycubic Cloud itself and never reads your account login. Cloud printing goes through the slicer window, which you're signed in to.
- LAN printer tools only talk to a printer you point them at, on your own network (public addresses are refused). The printer's address is remembered; its LAN credentials are kept in memory only.
- Window clicks only land inside the slicer's window while it's in front, never in its title bar or window buttons, and buttons that print, stop, delete or discard need your yes. So do keys that could press a focused button (Enter, Space, Delete, letters) and typing while such a button is visible.
- If the slicer shows an Anycubic sign-in prompt, all window input is refused and you're asked to handle it. The server never signs in or types credentials.
- Slicer checks are never switched off: mixed nozzle temperatures are only allowed through the slicer's own option and only if you enabled it in the slicer's Preferences.
- 3MF project files that contain post-processing scripts are refused, because those scripts can run programs on your computer.
- Settings that hold custom G-code templates can't be overridden unless you set `ANYCUBIC_MCP_ALLOW_GCODE_TEMPLATES=1`.
- Network paths (UNC on Windows) are blocked unless you set `ANYCUBIC_MCP_ALLOW_NETWORK_PATHS=1`.
- New filament profiles are previews until you confirm, and existing presets aren't overwritten unless you ask.

## Configuration

Nothing is needed for a standard install. These environment variables cover the rest:

| Variable | Use |
|---|---|
| `ANYCUBIC_SLICER_EXE` | Path to the slicer program if it isn't in the default place |
| `ANYCUBIC_SLICER_DATA` | Path to the slicer's data folder |
| `ANYCUBIC_MCP_STATE_DIR` | Where the spool inventory, project plans and unpacked zips are kept |
| `ANYCUBIC_MCP_ALLOW_GCODE_TEMPLATES` | `1` allows overriding G-code template settings |
| `ANYCUBIC_MCP_ALLOW_NETWORK_PATHS` | `1` allows UNC network paths on Windows |
| `ANYCUBIC_PRINTER_HOST` | Your printer's IP address, so the printer tools don't need it each time |
| `ANYCUBIC_MCP_FFMPEG` | Path to ffmpeg for camera snapshots, if it isn't on your PATH |

## FAQ

**Which printers work?**
Any printer with a preset in Anycubic Slicer Next, since the server reads the slicer's own presets. That includes the Anycubic Kobra X, Kobra S1 and S1 Max, Kobra 4, Kobra 3 (V2, Max, Max V2), Kobra 2 (Neo, Plus, Pro, Max) and Kobra 1 (Plus, Max). It has been tested end to end on a Kobra X with a 0.4 mm nozzle (original project) and on a Kobra S1 with ACE Pro (this fork). If you try another model, please send a [printer report](https://github.com/tlutz-crypto/anycubic-slicer-mcp/issues/new?template=printer_report.yml).

**Does it work with OrcaSlicer or Bambu Studio?**
Not yet. It drives Anycubic Slicer Next, which is built on OrcaSlicer. Support for other OrcaSlicer-based slicers would be a welcome contribution.

**Does the slicer window need to be open?**
Not for slicing. The server runs the slicer in the background, using the printer, process and filament you last picked in the app, so open the app once to choose them. The cloud printer tools and the window tools do need it open.

**Does it send anything to my printer?**
Only when you say so. `send_print` (LAN mode) and `print_from_slicer` (Anycubic Cloud) start a print, and `control_print` pauses, resumes or stops one. Each shows you what it will do first and acts only after you confirm in the chat. Everything else reads.

**Can it slice PETG with a PLA support interface?**
In the window yes, from the command line only if your slicer build has the `allow_mix_temp` option and you enabled *Remove mixed temperature restriction* in Preferences. Anycubic Slicer Next 2.0.0.7 has no such option, so use `open_in_slicer` with your presets and `support_interface_filament`, slice in the window, export the `.gcode` and send it with `send_print(file=..., slots=[...])`.

**My Kobra S1 isn't found although LAN mode is on.**
If ping works but port 18910 is closed (`Test-NetConnection <ip> -Port 18910`), restart the printer once after switching LAN mode on. Port 9883 alone isn't enough: the MQTT credentials are only handed out on 18910.

**Does it work with Anycubic Cloud and the phone app?**
Yes, through the slicer window: keep LAN mode off, stay signed in to the slicer, and use `cloud_printer_status` and `print_from_slicer`. With this fork that works on Windows and macOS (the cloud parser expects the slicer UI in English). The LAN tools are faster and don't need the window, but LAN mode switches the cloud and the phone app's remote control off.

**Does it work on Linux?**
Not yet. Windows and macOS are supported. Linux pull requests are welcome.

**Is this an Anycubic product?**
No. It's an independent project under the MIT licence and isn't affiliated with or endorsed by Anycubic. Anycubic and Kobra are trademarks of their owner.

## Contributing

Fixes that are useful beyond this fork are best proposed to the [original project](https://github.com/pri-te-sh/anycubic-slicer-mcp) as well.

The most useful thing you can do right now is try it on a printer other than the Kobra X and [report what happened](https://github.com/tlutz-crypto/anycubic-slicer-mcp/issues/new?template=printer_report.yml). Bug fixes, new print defects for the doctor, calibration ideas and Linux support are all welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) to get set up; the test suite runs without the slicer installed.

## Licence

[MIT](LICENSE). Original work © 2026 pcb ([pri-te-sh/anycubic-slicer-mcp](https://github.com/pri-te-sh/anycubic-slicer-mcp)); fork changes © 2026 tlutz-crypto.
