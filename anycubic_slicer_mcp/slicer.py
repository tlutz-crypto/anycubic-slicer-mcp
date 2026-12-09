"""Run Anycubic Slicer Next headless and collect the results."""
from __future__ import annotations

import functools
import json
import mmap
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

import numpy as np

from . import gcode as gc
from .install import Install
from .mesh import MESH_SUFFIXES, load_mesh, rotation
from .presets import PresetError, PresetLibrary, flatten_for_cli
from .settings import SettingRouter

MODEL_SUFFIXES = MESH_SUFFIXES | {".step", ".stp"}
BED_TYPES = ["Cool Plate", "Engineering Plate", "High Temp Plate", "Textured PEI Plate",
             "Textured Cool Plate", "Supertack Plate", "Smooth PEI Plate"]
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SliceError(RuntimeError):
    pass


# ------------------------------------------------------------------ input safety
def checked_file(path: str, allowed: set[str]) -> Path:
    """An existing local file with an allowed extension. Network (UNC) paths are refused before
    touching the filesystem, because opening one makes Windows send credentials to that host."""
    raw = str(path).strip().strip('"')
    if raw.replace("/", "\\").startswith("\\\\") and not _allow_network():
        raise ValueError("Network paths aren't allowed (set ANYCUBIC_MCP_ALLOW_NETWORK_PATHS=1 to permit).")
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = Path.cwd() / p
    if p.suffix.lower() not in allowed and "".join(p.suffixes[-2:]).lower() not in allowed:
        raise ValueError(f"{p.name}: expected one of {', '.join(sorted(allowed))}")
    if not p.is_file():
        raise FileNotFoundError(f"File not found: {p}")
    return p.resolve()


def _allow_network() -> bool:
    import os
    return os.environ.get("ANYCUBIC_MCP_ALLOW_NETWORK_PATHS") == "1"


_PP_JSON = re.compile(rb'"post_process"\s*:\s*(\[[^\]]*\]|"[^"]*")')
_PP_XML = re.compile(rb'key="post_process"\s+value="([^"]*)"')
# [ \t] not \s: an empty "; post_process =" must not swallow the newline and read the next line as its value
_PP_INI = re.compile(rb"^;?[ \t]*post_process[ \t]*=[ \t]*(.*?)[ \t\r]*$", re.M)


def scan_3mf(path: Path) -> None:
    """Refuse 3MF projects that would make the slicer run a post-processing program."""
    try:
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.file_size > 64 * 1024 * 1024 or info.filename.lower().endswith((".model", ".png", ".gcode")):
                    continue
                data = z.read(info)
                if b"post_process" not in data and b"post\\u005fprocess" not in data:
                    continue
                if b"post\\u005fprocess" in data:
                    raise ValueError(f"{path.name}: obfuscated post-processing setting found; refusing.")
                values = [m.group(1) for r in (_PP_JSON, _PP_XML, _PP_INI) for m in r.finditer(data)]
                if not values:
                    raise ValueError(f"{path.name}: couldn't verify its post-processing setting; refusing.")
                for v in values:
                    if v.strip(b' []"\r') not in (b"", b'""'):
                        raise ValueError(f"{path.name} runs a post-processing script after slicing; refusing.")
    except zipfile.BadZipFile as exc:
        raise ValueError(f"{path.name} isn't a valid 3MF file.") from exc


# ------------------------------------------------------------------ request/result
@dataclass
class SliceRequest:
    models: list[str]
    printer: str | None = None
    process: str | None = None
    filaments: list[str] | None = None
    overrides: dict[str, Any] | None = None
    output_dir: str | None = None
    output_name: str | None = None
    plate: int = 0
    arrange: bool = True
    orient: bool = False
    rotation: dict[str, float] | None = None
    scale: float | None = None
    copies: int = 1
    object_filaments: list[int] | None = None
    filament_colours: list[str] | None = None
    bed_type: str | None = None
    timeout_s: int = 900
    extra_meshes: list[tuple[str, Any]] = field(default_factory=list)  # (name, Mesh) generated in-process


class Slicer:
    def __init__(self, install: Install, library: PresetLibrary):
        self.install = install
        self.library = library

    # -------------------------------------------------------------- presets
    def choose(self, printer: str | None, process: str | None, filaments: list[str] | None) -> dict[str, Any]:
        lib, notes = self.library, []
        sel = lib.selection()
        machine = lib.get("machine", printer).name if printer else sel["machine"]
        if not machine:
            raise PresetError("No printer given and none selected in the slicer. Pass printer=...")
        machine = lib.get("machine", machine).name
        defaults = lib.defaults_for(machine)
        if process:
            proc = lib.get("process", process, machine).name
        elif sel["process"] and sel["machine"] == machine and sel["process"] in lib.all("process"):
            proc = sel["process"]
        else:
            proc = defaults["process"] or lib.get("process", "", machine).name
        if not lib.fits(lib.get("process", proc), machine):
            notes.append(f"Process '{proc}' was made for another printer.")
        if filaments:
            fils = [lib.get("filament", f, machine).name for f in filaments]
        elif sel["filaments"] and sel["machine"] == machine:
            fils = [f for f in sel["filaments"] if f in lib.all("filament")] or defaults["filaments"]
        else:
            fils = defaults["filaments"]
        if not fils:
            raise PresetError("No filament given and the printer has no default. Pass filaments=[...]")
        for f in fils:
            if not lib.fits(lib.get("filament", f), machine):
                notes.append(f"Filament '{f}' was made for another printer.")
        return {"printer": machine, "process": proc, "filaments": fils, "notes": notes}

    def configs(self, chosen: dict[str, Any], overrides: dict[str, Any] | None,
                bed_type: str | None = None, colours: list[str] | None = None) -> tuple[dict, dict]:
        lib = self.library
        cfg = {
            "machine": flatten_for_cli(lib.resolve("machine", chosen["printer"])),
            "process": flatten_for_cli(lib.resolve("process", chosen["process"])),
            "filament": [flatten_for_cli(lib.resolve("filament", f)) for f in chosen["filaments"]],
        }
        # The command-line slicer only accepts a process/filament whose compatible_printers names this
        # printer (or the system printer it derives from); list them so any choice is accepted.
        lineage = lib.printer_lineage(chosen["printer"])
        for c in [cfg["process"], *cfg["filament"]]:
            c["compatible_printers"] = lineage
            c["compatible_printers_condition"] = ""
        if bed_type:
            match = next((b for b in BED_TYPES if b.lower() == bed_type.lower()), None)
            if not match:
                raise ValueError(f"bed_type must be one of: {', '.join(BED_TYPES)}")
            cfg["process"]["curr_bed_type"] = match
        for i, colour in enumerate(colours or []):
            if i < len(cfg["filament"]):
                if not re.fullmatch(r"#[0-9A-Fa-f]{6}", colour):
                    raise ValueError(f"Colour '{colour}' must look like #RRGGBB.")
                cfg["filament"][i]["default_filament_colour"] = [colour.upper()]
                cfg["filament"][i]["filament_colour"] = [colour.upper()]
        placed = SettingRouter(lib).apply(cfg, overrides)
        return cfg, placed

    # -------------------------------------------------------------- run
    def mixed_temp_state(self) -> str:
        """'passed' when the user's Preferences allow mixed temperatures and this slicer's command line has the
        matching switch; 'unsupported' when allowed but the slicer can't take it; 'off' when not allowed."""
        pref = str((self.library.conf.get("app") or {}).get("enable_high_low_temp_mixed_printing", "")).lower()
        if pref not in ("true", "1"):
            return "off"
        return "passed" if cli_knows(self.install.executable, "allow_mix_temp") else "unsupported"

    def _run(self, args: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess:
        exe = self.install.executable
        if not exe.is_file():
            raise SliceError(f"Anycubic Slicer Next not found at {exe}. Install it, or set ANYCUBIC_SLICER_EXE.")
        try:
            return subprocess.run([str(exe), *args], cwd=cwd, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=timeout,
                                  stdin=subprocess.DEVNULL, creationflags=NO_WINDOW)
        except subprocess.TimeoutExpired as exc:
            raise SliceError(f"The slicer didn't finish within {timeout}s.") from exc

    def to_stl(self, model: Path, work: Path) -> Path:
        """STEP → STL via the slicer, so it can be measured and transformed."""
        out = work / "step_export"
        out.mkdir(exist_ok=True)
        proc = self._run(["--export-stl", "--outputdir", str(out), str(model)], work, 300)
        stls = sorted(out.glob("*.stl"))
        if proc.returncode != 0 or not stls:
            raise SliceError(f"Couldn't convert {model.name} to STL: {_tail(proc)}")
        return stls[0]

    def prepare_models(self, req: SliceRequest, work: Path) -> list[Path]:
        paths = []
        for m in req.models:
            p = checked_file(m, MODEL_SUFFIXES)
            if p.suffix.lower() == ".3mf":
                scan_3mf(p)
            paths.append(p)
        for name, mesh in req.extra_meshes:
            paths.append(mesh.save_stl(work / f"{name}.stl"))
        if req.rotation or req.scale:
            transformed = []
            for p in paths:
                src = self.to_stl(p, work) if p.suffix.lower() in {".step", ".stp"} else p
                mesh = load_mesh(src)
                r = req.rotation or {}
                matrix = rotation(r.get("x", 0), r.get("y", 0), r.get("z", 0))
                if req.scale:
                    if not 0.01 <= req.scale <= 100:
                        raise ValueError("scale must be between 0.01 and 100")
                    matrix = matrix * req.scale
                transformed.append(mesh.transformed(matrix).on_bed().save_stl(work / f"{p.stem}.stl"))
            paths = transformed
        if req.copies and req.copies > 1:
            if req.copies > 200:
                raise ValueError("copies must be 200 or fewer")
            paths = [p for p in paths for _ in range(req.copies)]
        return paths

    def _setup(self, req: SliceRequest) -> tuple[dict[str, Any], dict, dict]:
        if not req.models and not req.extra_meshes:
            raise ValueError("Give at least one model file.")
        self.library.reload()
        chosen = self.choose(req.printer, req.process, req.filaments)
        for key in ("support_filament", "support_interface_filament"):
            v = (req.overrides or {}).get(key)
            if v is not None and not (str(v).isdigit() and int(v) <= len(chosen["filaments"])):
                raise ValueError(f"{key} must be 0 (default: the object's filament) to {len(chosen['filaments'])}, "
                                 f"the number of filaments; got {v!r}.")
        cfg, placed = self.configs(chosen, req.overrides, req.bed_type, req.filament_colours)
        return chosen, cfg, placed

    def _cli_args(self, req: SliceRequest, cfg: dict, work: Path, outdir: Path, export: str) -> list[str]:
        """Write the configs into work and return the command line for them (without --slice and the models)."""
        (work / "machine.json").write_text(json.dumps(cfg["machine"]), encoding="utf-8")
        (work / "process.json").write_text(json.dumps(cfg["process"]), encoding="utf-8")
        fil_files = []
        for i, f in enumerate(cfg["filament"]):
            fp = work / f"filament_{i + 1}.json"
            fp.write_text(json.dumps(f), encoding="utf-8")
            fil_files.append(fp.name)
        args = ["--arrange", "1" if req.arrange else "0", "--orient", "1" if req.orient else "0",
                "--load-settings", "machine.json;process.json", "--load-filaments", ";".join(fil_files),
                "--outputdir", str(outdir), "--export-3mf", export]
        if req.object_filaments:
            ids = [int(i) for i in req.object_filaments]
            if any(i < 1 or i > len(fil_files) for i in ids):
                raise ValueError(f"object_filaments entries must be between 1 and {len(fil_files)}")
            per_model = ids * (req.copies if req.copies and req.copies > 1 else 1)
            args += ["--load-filament-ids", ",".join(str(i) for i in per_model)]
        return args

    def export_project(self, req: SliceRequest, out_dir: Path) -> tuple[Path, dict[str, Any]]:
        """An unsliced project .3mf with the chosen printer, process, filaments and overrides baked in, for the
        window to open with exactly these settings. Nothing is sliced, so no slicing checks run here; the window
        runs them when the user slices there."""
        chosen, cfg, placed = self._setup(req)
        name = _safe_name(req.output_name or Path(req.models[0]).stem)
        out_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="acmcp-") as tmp:
            work = Path(tmp)
            models = self.prepare_models(req, work)
            outdir = work / "out"
            outdir.mkdir()
            proc = self._run(self._cli_args(req, cfg, work, outdir, f"{name}.3mf") + [str(m) for m in models],
                             work, req.timeout_s)
            made = outdir / f"{name}.3mf"
            if proc.returncode != 0 or not made.is_file():
                raise SliceError(f"Couldn't build the project file (exit {proc.returncode}): {_tail(proc)}")
            final = out_dir / made.name
            shutil.move(str(made), final)
        return final, {**chosen, "overrides_applied": placed}

    def slice(self, req: SliceRequest) -> dict[str, Any]:
        t0 = time.time()
        chosen, cfg, placed = self._setup(req)
        first = Path(req.models[0]) if req.models else None
        out_dir = Path(req.output_dir).expanduser() if req.output_dir else (first.expanduser().resolve().parent if first else Path.cwd())
        out_dir.mkdir(parents=True, exist_ok=True)
        name = _safe_name(req.output_name or (first.stem if first else req.extra_meshes[0][0]))
        with tempfile.TemporaryDirectory(prefix="acmcp-") as tmp:
            work = Path(tmp)
            models = self.prepare_models(req, work)
            outdir = work / "out"
            outdir.mkdir()
            args = ["--slice", str(int(req.plate)),
                    *self._cli_args(req, cfg, work, outdir, f"{name}.gcode.3mf")]
            mixed = self.mixed_temp_state()
            if mixed == "passed":
                args.append("--allow-mix-temp")
            proc = self._run(args + [str(m) for m in models], work, req.timeout_s)
            gcodes = sorted(outdir.glob("plate_*.gcode"), key=lambda p: int(re.findall(r"\d+", p.stem)[0]))
            three_mf = outdir / f"{name}.gcode.3mf"
            if proc.returncode != 0 or not gcodes:
                raise SliceError(explain_failure(proc, self.library.conf, self.mixed_temp_state()) or
                                 f"Slicing failed (exit {proc.returncode}): {_tail(proc)}")
            info = read_slice_info(three_mf) if three_mf.exists() else {}
            plates = []
            for g in gcodes:
                n = int(re.findall(r"\d+", g.stem)[0])
                dest = out_dir / (f"{name}.gcode" if len(gcodes) == 1 else f"{name}_plate{n}.gcode")
                shutil.move(str(g), dest)
                summary = gc.summarize(dest)
                plate_info = info.get(n, {})
                plates.append({"plate": n, **{k: v for k, v in summary.items() if k != "settings"},
                               "settings": summary.get("settings", {}), **plate_info})
            final_3mf = None
            if three_mf.exists():
                final_3mf = out_dir / three_mf.name
                shutil.move(str(three_mf), final_3mf)
        warnings = [w for p in plates for w in p.pop("warnings", [])]
        warnings += [w for w in conflict_warnings(proc) if w not in warnings]
        for p in plates:
            if p.get("outside_bed"):
                warnings.append(f"Plate {p['plate']}: part of the model is outside the printable area.")
        return {
            "ok": True,
            "printer": chosen["printer"], "process": chosen["process"], "filaments": chosen["filaments"],
            "overrides_applied": placed, "plates": plates,
            **({"mixed_temperatures": "allowed by your Preferences ('Remove mixed temperature restriction'), "
                                      "passed to the slicer as allow_mix_temp"} if mixed == "passed" else {}),
            "support_filaments": support_filaments(plates[0].get("settings", {}) if plates else {}, chosen["filaments"]),
            "gcode_3mf": str(final_3mf) if final_3mf else None,
            "warnings": warnings + chosen["notes"],
            "elapsed_s": round(time.time() - t0, 1),
        }

    def open_in_gui(self, path: Path) -> None:
        if self.install.os_name == "macos" and self.install.app_bundle:
            subprocess.Popen(["open", "-a", str(self.install.app_bundle), str(path)],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            subprocess.Popen([str(self.install.executable), str(path)], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True,
                             creationflags=NO_WINDOW)


@functools.lru_cache(maxsize=8)
def _binary_has(path: str, mtime: float, needle: bytes) -> bool:
    try:
        with open(path, "rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
            return m.find(needle) != -1
    except (OSError, ValueError):
        return False


def cli_knows(executable: Path, option: str) -> bool:
    """Whether this slicer build defines a command-line option: its name is compiled into the program (on Windows
    into AnycubicSlicer*.dll next to the .exe). Reading the binary is the only check that runs nothing."""
    files = [executable, *executable.parent.glob("AnycubicSlicer*.dll")] if executable.is_file() else []
    return any(_binary_has(str(f), f.stat().st_mtime, option.encode()) for f in files)


def place_in_project(path: Path, prime_tower: list[float] | None = None,
                     object_xy: list[float] | None = None) -> dict[str, Any]:
    """Set where the window shows the prime tower and the part, in an unsliced project .3mf (rewritten in place).
    The window reads the tower from project_settings.config (wipe_tower_x/y, one value per plate) and the part from
    the build item's transform in 3D/3dmodel.model (last three numbers = x, y, z of the part's origin)."""
    with zipfile.ZipFile(path) as z:
        files = {i.filename: z.read(i) for i in z.infolist()}
    done: dict[str, Any] = {}
    if prime_tower:
        key = "Metadata/project_settings.config"
        cfg = json.loads(files[key])
        plates = max(1, len(cfg.get("wipe_tower_x") or []))
        cfg["wipe_tower_x"] = [f"{prime_tower[0]:g}"] * plates
        cfg["wipe_tower_y"] = [f"{prime_tower[1]:g}"] * plates
        files[key] = json.dumps(cfg, indent=4).encode("utf-8")
        done["prime_tower_position"] = list(prime_tower)
    if object_xy:
        key = "3D/3dmodel.model"
        text = files[key].decode("utf-8")
        build = re.search(r"<build\b.*?</build>", text, re.S)
        items = re.findall(r'<item\b[^>]*\btransform="([^"]+)"', build.group(0)) if build else []
        if len(items) != 1:
            raise ValueError(f"object_position moves a single part; this project has {len(items)}.")
        nums = items[0].split()
        if len(nums) != 12:
            raise ValueError("Unexpected transform in the project file; the part wasn't moved.")
        nums[9], nums[10] = f"{object_xy[0]:g}", f"{object_xy[1]:g}"
        new_build = build.group(0).replace(f'transform="{items[0]}"', f'transform="{" ".join(nums)}"')
        files[key] = (text[:build.start()] + new_build + text[build.end():]).encode("utf-8")
        done["object_position"] = list(object_xy)
    if done:
        tmp = path.with_suffix(".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            for name, data in files.items():
                z.writestr(name, data)
        tmp.replace(path)
    return done


MIXED_TEMP = "nozzle temperatures are incompatible"
CONFLICT = re.compile(r"conflict", re.I)


def explain_failure(proc: subprocess.CompletedProcess, conf: dict[str, Any], mixed: str = "off") -> str | None:
    """A plain-language reason for the failures the command line can't get past on its own."""
    text = (proc.stderr or "") + (proc.stdout or "")
    if MIXED_TEMP in text.lower():
        reason = {
            "unsupported": "'Remove mixed temperature restriction' is on in your Preferences, but this slicer version's "
                           "command line has no switch to take it over (newer OrcaSlicer/BambuStudio bases have "
                           "allow_mix_temp; once Anycubic ships it, this server passes your setting on by itself). "
                           "Its only other switch (--no-check) would also turn off the G-code path collision check, "
                           "so this server doesn't use it. ",
            "passed": "Your Preferences allow mixed temperatures and that was passed on, but the slicer still refused: "
                      "a filament's own recommended range is probably invalid. ",
        }.get(mixed, "The slicer window can allow it under Preferences > 'Remove mixed temperature restriction'; "
                     "turn that on first if you want it. ")
        return ("The slicer refused these filaments: each one's nozzle temperature must lie inside the other "
                "filaments' recommended range. " + reason
                + "To slice anyway: open_in_slicer with model, printer, process and filaments, slice in the window, "
                  "export the .gcode (or .gcode.3mf) and send it with send_print(file=..., slots=[...]).")
    if CONFLICT.search(text) and ("wipe" in text.lower() or "tower" in text.lower() or "path" in text.lower()):
        lines = [l for l in text.splitlines() if CONFLICT.search(l)]
        return ("G-code path conflict, most likely the prime tower against a part: "
                + " | ".join(l.strip() for l in lines[-3:])
                + ". Move the prime tower with prime_tower_position=[x, y], move the part, or turn it off with "
                  "overrides={'enable_prime_tower': false} if only one filament prints per layer.")
    return None


def conflict_warnings(proc: subprocess.CompletedProcess) -> list[str]:
    text = (proc.stderr or "") + (proc.stdout or "")
    return [f"G-code path conflict: {l.strip()}" for l in text.splitlines()
            if CONFLICT.search(l) and "[trace]" not in l][-3:]


def support_filaments(settings: dict[str, Any], filaments: list[str]) -> dict[str, Any]:
    """Which filament really printed support base and interface, as written into the G-code."""
    if str(settings.get("enable_support", "")) not in ("1", "true"):
        return {"support": "off"}

    def who(key: str) -> str:
        raw = str(settings.get(key, "0")).split(",")[0].strip() or "0"
        n = int(raw) if raw.isdigit() else 0
        return (f"{n}: {filaments[n - 1]}" if 0 < n <= len(filaments) else f"{n}") if n else \
            "0: default (the object's own filament)"
    out = {"base": who("support_filament"), "interface": who("support_interface_filament")}
    if str(settings.get("enable_prime_tower", "")) in ("1", "true") and settings.get("wipe_tower_x"):
        out["prime_tower_at"] = [settings.get("wipe_tower_x"), settings.get("wipe_tower_y")]
    return out


def read_slice_info(three_mf: Path) -> dict[int, dict[str, Any]]:
    """Per-plate prediction, weight, filament use and warnings from the sliced 3MF."""
    out: dict[int, dict[str, Any]] = {}
    try:
        with zipfile.ZipFile(three_mf) as z:
            root = ET.fromstring(z.read("Metadata/slice_info.config"))
    except (KeyError, zipfile.BadZipFile, ET.ParseError, OSError):
        return out
    for plate in root.findall("plate"):
        meta = {m.get("key"): m.get("value") for m in plate.findall("metadata")}
        n = int(meta.get("index", "1"))
        out[n] = {
            "outside_bed": meta.get("outside") == "true",
            "support_used": meta.get("support_used") == "true",
            "filaments_used": [
                {"slot": int(f.get("id", "0")), "type": f.get("type"), "colour": f.get("color"),
                 "used_g": float(f.get("used_g") or 0), "used_m": float(f.get("used_m") or 0)}
                for f in plate.findall("filament")
            ],
            "warnings": [w.get("msg", "").replace("_", " ") for w in plate.findall("warning")],
        }
    return out


def _safe_name(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned[:100] or "model"


def _tail(proc: subprocess.CompletedProcess, n: int = 8) -> str:
    text = (proc.stderr or "") + (proc.stdout or "")
    lines = [l for l in text.splitlines() if l.strip() and "[trace]" not in l]
    errors = [l for l in lines if "error" in l.lower() or "fail" in l.lower()]
    picked = (errors or lines)[-n:]
    return " | ".join(re.sub(r"^\[[^\]]+\]\s*(\[[^\]]+\]\s*)*", "", l) for l in picked) or "no output"
