# Changelog

Changes in this fork of [pri-te-sh/anycubic-slicer-mcp](https://github.com/pri-te-sh/anycubic-slicer-mcp), based on
upstream 1.4.1.

## 1.6.1

- Mixed nozzle temperatures: the server checks whether the installed slicer's command line knows `allow_mix_temp`
  (newer OrcaSlicer/BambuStudio bases) and passes it **only** if *Remove mixed temperature restriction* is enabled in
  the slicer's Preferences. Anycubic Slicer Next 2.0.0.7 doesn't have it; the error now explains why and how to slice
  in the window instead. `slicer_status` reports the state under `mixed_temperatures`. No check is ever disabled.
- `open_in_slicer`: `prime_tower_position` and `object_position` are written into the opened project
  (`wipe_tower_x/y` in `project_settings.config`, the build item transform in `3dmodel.model`).
- Window tools detect an Anycubic "Login Expired" sign-in prompt (window title or text), report it as `blocked_by`
  and refuse all input until the user handles it. Other open slicer dialogs are listed under `dialogs`.
- A minimised slicer window is restored automatically; clear message if Windows doesn't allow it.

## 1.6.0

- Windows: read the slicer's settings file despite the trailing `# MD5 checksum` line and write a valid checksum back.
  Fixes missing user presets, empty `gui_selection` and `restart_slicer` errors.
- The active printer's preset block is used for the selection, and multi-filament selections are read and written in
  the slicer's own layout (`filament`, `filament_01`, ...; colours comma-separated).
- Fix `'NoneType' object has no attribute 'lower'` on German Windows (tasklist output in the OEM code page).
- `slice_model`: `support_filament`, `support_interface_filament`, `prime_tower_position`; the result reports which
  filament printed support base and interface. Clear errors for mixed-temperature refusals and G-code path conflicts
  (prime tower vs. part).
- `send_print` accepts a plain `.gcode` exported from the window (`slots` required), reading model, filaments, time
  and weight from its header. Materials of one family (PLA, PLA+, PLA Galaxy) may share a slot, noted in the preview.
- `open_in_slicer` with `process` / `filaments` / `overrides` / support settings opens the model as a project with
  exactly those settings.
- Window: dropdown popups stay open (no refocusing of the main window while a slicer popup has focus), pointer hovers
  before clicking, waits up to 25 s for the window after a start, closes the slicer via `WM_CLOSE`.
- `slicer_click`: key combinations and `type_text`; only navigation keys and harmless shortcuts work without
  confirmation (Space now needs it too).

## 1.5.0

- Slicer window tools on Windows: Win32 window lookup, screen capture, clicks and keys, built-in Windows OCR
  (`winrt` packages, installed automatically on Windows). DPI-aware, never clicks the window buttons. This also enables
  `cloud_printer_status` and `print_from_slicer` on Windows.
- German button labels (e.g. "Druck starten", "Löschen", "Nicht speichern") are guarded like their English versions.
- New tool `watch_print`: status, camera photo, stage-specific checklist and the running file's slice settings.
- More settings in G-code summaries for tuning (first-layer temperature, flow, retraction, speeds, fans).
- Exact printer model check (a Kobra S1 Max file is refused on a Kobra S1); colour units without slots are ignored.
