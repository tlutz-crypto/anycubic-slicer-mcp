# Windows setup

Step-by-step setup of this fork on Windows 10/11 with Claude Desktop. Other MCP clients work the same way; only the
config file differs (see the [README](../README.md#or-add-it-yourself)).

## 1. Prerequisites

1. Install **Anycubic Slicer Next** from Anycubic's website, open it once and select your printer, process and
   filaments. Close it again.
2. Install **uv** and **ffmpeg** (ffmpeg is needed for camera photos and `watch_print`). In PowerShell:

   ```powershell
   winget install astral-sh.uv
   winget install Gyan.FFmpeg
   ```

   Close and reopen PowerShell afterwards so both commands are found. If winget says uv is already installed and
   fails to update it, the existing uv is fine.

## 2. Install the server

```powershell
uv tool install --python 3.13 git+https://github.com/tlutz-crypto/anycubic-slicer-mcp
uv tool dir --bin
```

uv downloads its own Python 3.13 (your system Python is not touched). The second command prints the folder that
contains `anycubic-slicer-mcp.exe`, usually `C:\Users\<you>\.local\bin`.

> Use Python 3.13 or 3.12. Some dependencies (the Windows OCR bindings) may not have wheels for newer Python
> versions yet.

## 3. Connect Claude Desktop

Settings > Developer > Edit Config opens `claude_desktop_config.json`. Add the server and keep any servers that are
already there:

```json
{
  "mcpServers": {
    "anycubic-slicer": {
      "command": "C:\\Users\\<you>\\.local\\bin\\anycubic-slicer-mcp.exe"
    }
  }
}
```

Backslashes in JSON must be doubled. Quit Claude Desktop completely (also from the system tray) and start it again.
Ask Claude to run `slicer_status`: it should report the server version, your slicer version and the printer, process
and filaments selected in the slicer.

## 4. Printer (LAN mode)

On the printer: Settings > Network > **LAN Mode** on (not possible while printing). LAN mode switches the Anycubic
Cloud and the phone app's remote control off. The same screen shows the printer's IP address.

Then ask Claude to "find my printer". If nothing is found:

```powershell
Test-NetConnection <printer-ip>
Test-NetConnection <printer-ip> -Port 18910
Test-NetConnection <printer-ip> -Port 9883
```

| Result | Meaning |
|---|---|
| Ping fails | PC and printer can't reach each other: guest Wi-Fi, client isolation in the router, different network |
| Ping works, 18910 closed, 9883 open | The printer hasn't started its LAN handshake service yet. Restart the printer once with LAN mode on. Port 9883 alone isn't enough: the MQTT credentials are only handed out on 18910 |
| Ping works, both closed | LAN mode is off, or restart the printer |

A first test that prints almost nothing: ask Claude to make a `first_layer` calibration print and show the
`send_print` preview. Check the ACE slot mapping in the preview before you say yes.

## 5. Driving the slicer window

- Nothing needs to be granted on Windows. The slicer must **not** run as administrator, or Windows drops the clicks.
- Screenshots grab the screen area of the slicer window, so it is brought to the front first. Second monitors and
  display scaling are handled; a minimised window is restored automatically.
- Text recognition uses the built-in Windows OCR. It works best with **English** installed under Settings > Time &
  language > Language, and the slicer's UI set to English (required for the Anycubic Cloud tools).
- OCR sometimes misses the active tab or a few labels; `slicer_click` then takes `x`/`y` from the screenshot.
- Dropdowns: click the box once, then click the entry in the returned screenshot. Escape doesn't reach an open
  dropdown popup; click the current entry to close it unchanged.
- Keys: `tab`, `shift+tab`, `escape`, arrows, `pageup`/`pagedown`, `home`/`end` and `ctrl+a/c/x/v/z/y/i/r` work
  freely. Enter, Space, Delete, Backspace, letters and other combinations need your explicit yes, because they can
  press a focused button.
- If the slicer shows an Anycubic "Login Expired" prompt, all window input is refused until you sign in or close it
  yourself.

## 6. Multi-material with very different temperatures (e.g. PETG + PLA interface)

Anycubic Slicer Next 2.0.0.7's command line refuses filaments whose nozzle temperatures lie outside each other's
recommended range, even if *Remove mixed temperature restriction* is enabled in Preferences (that preference only
applies to the window, and this slicer version has no command-line option for it). The server never switches that
check off. `slicer_status` shows the current state under `mixed_temperatures`.

The route that works:

1. `open_in_slicer(path=<model.stl>, printer=..., process=..., filaments=["Anycubic PETG", "Anycubic PLA"], support_interface_filament=2, prime_tower_position=[x, y])`
   opens the model as a project with exactly these settings.
2. Slice in the window ("Slice plate") and export the `.gcode`.
3. `send_print(file=<exported.gcode>, slots=[3, 4])`: review the preview, then confirm.

If a later slicer version ships the `allow_mix_temp` command-line option, the server passes your Preferences setting
on automatically and `slice_model` works directly.

## Updating

Quit Claude Desktop completely first (a running server locks its files, the update would fail with "Access is
denied"), then:

```powershell
uv tool install --force --python 3.13 git+https://github.com/tlutz-crypto/anycubic-slicer-mcp
```
