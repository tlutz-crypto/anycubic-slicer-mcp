"""1.6.0: Windows settings file with MD5 checksum, filament_NN selection, tasklist decoding."""
import hashlib
import json
import subprocess

from anycubic_slicer_mcp import presets, window
from anycubic_slicer_mcp.install import Install


def _slicer_accepts(raw: bytes) -> bool:
    """The slicer's own check (derived from its files): MD5 of the LF text before the tag, no final newline."""
    i = raw.rfind(b"# MD5 checksum ")
    body = raw[:i].replace(b"\r\n", b"\n").rstrip(b"\n")
    return hashlib.md5(body).hexdigest().upper() == raw[i:].split()[3].decode()


def _conf_file(tmp_path, conf):
    p = tmp_path / "AnycubicSlicerNext.conf"
    p.write_bytes(presets.dump_conf(conf, True).replace("\n", "\r\n").encode())
    return p


CONF = {"app": {"preset_folder": "123456"},
        "presets": {"machine": "Anycubic Kobra S1 0.4 nozzle", "filaments": ["0", "|"]},
        "anycubic_presets": [
            {"machine": "Anycubic Kobra 3 0.4 nozzle", "process": "P3", "filament": "F3"},
            {"machine": "Anycubic Kobra S1 0.4 nozzle", "process": "Bracket test", "filament": "PETG @S1",
             "filament_01": "PLA @S1", "filament_colors": "#212721,#EFF0F1", "curr_bed_type": "4"}]}


def test_checksummed_settings_file_reads_and_the_written_checksum_passes(tmp_path):
    p = _conf_file(tmp_path, CONF)
    assert _slicer_accepts(p.read_bytes()) and presets.has_checksum(p)
    assert presets.read_conf(p) == CONF
    assert presets.read_conf(tmp_path / "missing.conf") is None


def test_selection_uses_the_active_printer_block_and_filament_nn(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    _conf_file(data, CONF)
    lib = presets.PresetLibrary(Install(executable=tmp_path / "x.exe", data_dir=data, os_name="windows"))
    sel = lib.selection()
    assert sel["machine"] == "Anycubic Kobra S1 0.4 nozzle" and sel["process"] == "Bracket test"
    assert sel["filaments"] == ["PETG @S1", "PLA @S1"] and sel["colours"] == ["#212721", "#EFF0F1"]
    assert lib.user_folder == "123456"


def test_select_presets_writes_the_slicers_layout_and_a_valid_checksum(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir()
    p = _conf_file(data, CONF)
    monkeypatch.setattr(window, "running", lambda install: False)
    inst = Install(executable=tmp_path / "x.exe", data_dir=data, os_name="windows")
    window.select_presets(inst, "Anycubic Kobra S1 0.4 nozzle", "Other", ["A", "B", "C"], None)
    raw = p.read_bytes()
    assert _slicer_accepts(raw.replace(b"\r\n", b"\n"))
    block = presets.read_conf(p)["anycubic_presets"][0]
    assert (block["filament"], block["filament_01"], block["filament_02"]) == ("A", "B", "C")
    assert block["filament_colors"] == "#212721,#EFF0F1,#FFFFFF" and block["process"] == "Other"
    window.select_presets(inst, "Anycubic Kobra S1 0.4 nozzle", None, ["A"], None)
    block = presets.read_conf(p)["anycubic_presets"][0]
    assert "filament_01" not in block and "filament_02" not in block


def test_running_survives_output_the_text_decoder_cannot_read(monkeypatch, tmp_path):
    monkeypatch.setattr(window, "IS_WIN", True)
    german = "INFORMATION: Es werden keine Aufgaben mit den angegebenen Kriterien ausgef\x81hrt.".encode("latin-1")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, german, b""))
    assert window.running(Install(executable=tmp_path / "AnycubicSlicerNext.exe", data_dir=tmp_path, os_name="windows")) is False
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, None, b""))
    assert window.running(Install(executable=tmp_path / "AnycubicSlicerNext.exe", data_dir=tmp_path, os_name="windows")) is False


def test_mixed_temperature_failure_is_explained_without_bypassing_it():
    from anycubic_slicer_mcp import slicer
    real = ("plate 1's got error when validate: Selected nozzle temperatures are incompatible. Each filament's nozzle "
            "temperature must fall within the recommended nozzle temperature range of the other filaments.")
    proc = subprocess.CompletedProcess([], 4294967234, real, "")
    on = slicer.explain_failure(proc, {}, "unsupported")
    assert "allow_mix_temp" in on and "--no-check" in on and "send_print" in on and "open_in_slicer" in on
    off = slicer.explain_failure(proc, {})
    assert "turn that on first" in off and "--no-check" not in off
    assert slicer.explain_failure(subprocess.CompletedProcess([], 1, "Nothing to be sliced", ""), {}) is None


def test_path_conflicts_are_reported():
    from anycubic_slicer_mcp import slicer
    out = "[error] plate 1: found slicing result conflict! Conflicts of G-code paths: WipeTower <-> bracket"
    msg = slicer.explain_failure(subprocess.CompletedProcess([], 1, out, ""), {})
    assert "prime_tower_position" in msg and "WipeTower" in msg
    assert slicer.conflict_warnings(subprocess.CompletedProcess([], 0, out, ""))


def test_support_filaments_report_and_validation():
    from anycubic_slicer_mcp import slicer, server
    fil = ["Anycubic PETG @S1", "Anycubic PLA @S1"]
    rep = slicer.support_filaments({"enable_support": "1", "support_filament": "0", "support_interface_filament": "2",
                                    "enable_prime_tower": "1", "wipe_tower_x": "141.556", "wipe_tower_y": "200"}, fil)
    assert rep == {"base": "0: default (the object's own filament)", "interface": "2: Anycubic PLA @S1",
                   "prime_tower_at": ["141.556", "200"]}
    assert slicer.support_filaments({"enable_support": "0"}, fil) == {"support": "off"}
    o = server._support_overrides({"wall_loops": 3}, 0, 2, [120.0, 180.0])
    assert o == {"wall_loops": 3, "support_filament": "0", "support_interface_filament": "2",
                 "wipe_tower_x": "120.0", "wipe_tower_y": "180.0"}
    assert server._support_overrides(None, None, None, None) is None
    import pytest
    with pytest.raises(ValueError):
        server._support_overrides(None, None, None, [1.0])


def _plain_gcode(tmp_path):
    g = tmp_path / "bracket_12mm_plate(01)_PETG_0.16.gcode"
    g.write_text("; HEADER_BLOCK_START\n; total layer number: 75\n; HEADER_BLOCK_END\nG1 X1\n"
                 "; filament used [g] = 49.57, 7.19\n; total filament used [g] = 56.76\n"
                 "; estimated printing time (normal mode) = 2h 50m 51s\n; filament_colour = #212721;#EFF0F1\n"
                 "; filament_type = PETG;PLA\n; printer_model = Anycubic Kobra S1\n", encoding="utf-8")
    return g


def test_plain_gcode_is_read_from_its_header(tmp_path):
    from anycubic_slicer_mcp import printer as lan
    job = lan.read_gcode_job(_plain_gcode(tmp_path))
    assert job["printer_model"] == "Anycubic Kobra S1" and job["time"] == "2h 50m" and job["weight_g"] == 56.76
    assert [(f["index"], f["type"], f["colour"]) for f in job["filaments"]] == [(0, "PETG", "#212721"), (1, "PLA", "#EFF0F1")]
    assert lan.material_family("PLA+") == lan.material_family("PLA Galaxy") == "PLA"
    assert lan.material_family("PLA-CF") != "PLA" and lan.material_family("PETG") == "PETG"


def test_send_plain_gcode_needs_slots_and_previews_petg_3_pla_4(tmp_path, monkeypatch):
    import pytest
    from anycubic_slicer_mcp import printer as lan
    from test_printer import FakeLink, T

    class S1(FakeLink):
        def __init__(self):
            slots = [{"index": 0, "type": "PLA", "color": [255, 255, 255], "status": 5},
                     {"index": 1, "type": "PLA Galaxy", "color": [31, 42, 68], "status": 5},
                     {"index": 2, "type": "PETG", "color": [33, 39, 33], "status": 5},
                     {"index": 3, "type": "PLA+", "color": [33, 39, 33], "status": 5}]
            super().__init__([
                (T + "/info/report", {"type": "info", "data": {"state": "free", "project": None, "model": "Kobra S1",
                                                               "urls": {"fileUploadurl": "http://h:18910/gcode_upload?s=t"}}}),
                (T + "/multiColorBox/report", {"type": "multiColorBox", "data": {"multi_color_box": [
                    {"id": 0, "loaded_slot": -1, "slots": slots}]}})])
            self.c.model = "Kobra S1"

    monkeypatch.setattr(lan, "open_link", lambda host, timeout=8.0: S1())
    uploads = []
    monkeypatch.setattr(lan, "upload_job", lambda url, path, timeout=300.0: uploads.append(path) or path.name)
    g = _plain_gcode(tmp_path)
    with pytest.raises(lan.PrinterError, match="needs slots"):
        lan.send_job("192.168.1.50", g, None, confirm=False)
    pre = lan.send_job("192.168.1.50", g, [3, 4], confirm=False)
    assert pre["started"] is False and pre["confirm_required"] and not uploads
    assert [(m["material"], m["slot"]) for m in pre["slots"]] == [("PETG", 3), ("PLA", 4)]
    assert any("same family" in n for n in pre["notes"])
    with pytest.raises(lan.PrinterError, match="has PLA"):
        lan.send_job("192.168.1.50", g, [1, 4], confirm=False)  # PETG into a PLA slot stays refused


def test_key_combinations_parse_and_only_harmless_keys_skip_confirm(monkeypatch):
    import pytest
    from anycubic_slicer_mcp import server
    assert window.parse_keys("ctrl+shift+i") == ([0x11, 0x10], ord("I"))
    assert window.parse_keys("down") == ([], 0x28) and window.parse_keys("F5") == ([], 0x74)
    for bad in ("", "ctrl+ctrl+a", "hyper+a", "ctrl+ä"):
        with pytest.raises(window.WindowError):
            window.parse_keys(bad)
    pressed = []
    monkeypatch.setattr(window, "press", lambda install, k: pressed.append(k) or {"pressed": k})
    monkeypatch.setattr(server, "_window_shot", lambda extra=None: [extra])
    click = server.slicer_click.__wrapped__
    for k in ("tab", "Down", "ctrl+i", "shift + tab"):
        click(key=k)
    assert pressed == ["tab", "down", "ctrl+i", "shift+tab"]
    for k in ("return", "space", "delete", "n", "alt+f4", "ctrl+s"):
        with pytest.raises(ValueError, match="confirm=True"):
            click(key=k)
    assert len(pressed) == 4
    click(key="return", confirm=True)
    assert pressed[-1] == "return"
    typed = []
    monkeypatch.setattr(window, "type_text", lambda install, t: typed.append(t) or {"typed": len(t)})
    server._LAST_SHOT.clear()
    server._LAST_SHOT.update(size=(1600, 870), items=[{"text": "Support/raft interface", "box": [0, 0, 1, 1]}])
    click(type_text="0.2")
    server._LAST_SHOT["items"].append({"text": "Don't save", "box": [0, 0, 1, 1]})
    with pytest.raises(ValueError, match="confirm=True"):
        click(type_text="n")
    assert typed == ["0.2"]


def test_focus_is_left_alone_when_a_slicer_popup_is_in_front(monkeypatch, tmp_path):
    monkeypatch.setattr(window, "IS_MAC", False)
    monkeypatch.setattr(window, "IS_WIN", True)
    monkeypatch.setattr(window, "_front_is_slicer", lambda: True)
    monkeypatch.setattr(window, "_win_list", lambda: [{"id": 1, "owner": "AnycubicSlicerNext.exe", "title": "x",
                                                       "w": 3840.0, "h": 2088.0, "iconic": False}])
    monkeypatch.setattr(window, "_win_front", lambda w: (_ for _ in ()).throw(AssertionError("must not refocus")))
    window.bring_to_front(Install(executable=tmp_path / "AnycubicSlicerNext.exe", data_dir=tmp_path, os_name="windows"))


def test_open_in_slicer_builds_a_project_when_presets_are_given(tmp_path, monkeypatch):
    from anycubic_slicer_mcp import server
    stl = tmp_path / "bracket_12mm.stl"
    stl.write_bytes(b"solid x\nendsolid x\n")
    calls = {}

    def fake_export(req, out_dir):
        calls["req"] = req
        return out_dir / "bracket_12mm.3mf", {"printer": "S1", "process": "Bracket test", "filaments": ["PETG", "PLA"],
                                                      "overrides_applied": {"support_interface_filament": "process"}}
    monkeypatch.setattr(server.SLICER, "export_project", fake_export)
    monkeypatch.setattr(server.SLICER, "open_in_gui", lambda p: calls.setdefault("opened", p))
    from anycubic_slicer_mcp import slicer
    monkeypatch.setattr(slicer, "place_in_project", lambda path, tower, obj: calls.setdefault("placed", (tower, obj)) and {})
    out = server.open_in_slicer.__wrapped__(str(stl), process="Bracket test", filaments=["PETG", "PLA"],
                                            support_interface_filament=2)
    assert calls["req"].overrides == {"support_interface_filament": "2"}
    assert calls["opened"].name == "bracket_12mm.3mf" and out["process"] == "Bracket test"
    calls.clear()
    out = server.open_in_slicer.__wrapped__(str(stl))
    assert calls["opened"] == stl and "warning" in out


def test_mixed_temperature_permission_is_passed_only_if_set_and_supported(tmp_path, monkeypatch):
    from anycubic_slicer_mcp import slicer
    exe = tmp_path / "AnycubicSlicerNext.exe"
    exe.write_bytes(b"MZ...skip_useless_pick\0allow_newer_file\0")
    dll = tmp_path / "AnycubicSlicer.dll"
    dll.write_bytes(b"\0" * 64)
    assert not slicer.cli_knows(exe, "allow_mix_temp") and slicer.cli_knows(exe, "allow_newer_file")

    class Lib:
        conf = {"app": {"enable_high_low_temp_mixed_printing": "true"}}
    s = slicer.Slicer.__new__(slicer.Slicer)
    s.install = Install(executable=exe, data_dir=tmp_path, os_name="windows")
    s.library = Lib()
    assert s.mixed_temp_state() == "unsupported"          # 2.0.0.7: no such switch
    dll.write_bytes(b"\0allow_mix_temp\0")               # a later slicer that has it
    import os
    os.utime(dll, (1, 1))
    assert s.mixed_temp_state() == "passed"
    Lib.conf = {"app": {"enable_high_low_temp_mixed_printing": "false"}}
    assert s.mixed_temp_state() == "off"                   # never passed unless the user allowed it


def test_place_in_project_sets_tower_and_part_like_the_window_stores_them(tmp_path):
    import zipfile
    import pytest
    from anycubic_slicer_mcp import slicer
    model = ('<?xml version="1.0"?><model><resources/><build p:UUID="x">\n  <item objectid="2" '
             'transform="1 0 0 0 1 0 0 0 1 126 82.645001 0" printable="1"/>\n </build></model>')
    f = tmp_path / "p.3mf"
    with zipfile.ZipFile(f, "w") as z:
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/project_settings.config", json.dumps({"wipe_tower_x": ["15"], "wipe_tower_y": ["220"],
                                                                   "layer_height": "0.16"}))
        z.writestr("Metadata/model_settings.config", "<config/>")
    done = slicer.place_in_project(f, [180.0, 30.5], [110.0, 140.0])
    assert done == {"prime_tower_position": [180.0, 30.5], "object_position": [110.0, 140.0]}
    with zipfile.ZipFile(f) as z:
        cfg = json.loads(z.read("Metadata/project_settings.config"))
        assert cfg["wipe_tower_x"] == ["180"] and cfg["wipe_tower_y"] == ["30.5"] and cfg["layer_height"] == "0.16"
        assert 'transform="1 0 0 0 1 0 0 0 1 110 140 0"' in z.read("3D/3dmodel.model").decode()
        assert z.read("Metadata/model_settings.config") == b"<config/>"
    assert slicer.place_in_project(f) == {}
    two = tmp_path / "two.3mf"
    with zipfile.ZipFile(two, "w") as z:
        z.writestr("3D/3dmodel.model", model.replace("</build>", '<item objectid="4" transform="1 0 0 0 1 0 0 0 1 8 8 0"/></build>'))
        z.writestr("Metadata/project_settings.config", "{}")
    with pytest.raises(ValueError, match="single part"):
        slicer.place_in_project(two, None, [1.0, 1.0])


def test_login_prompt_is_reported_and_blocks_all_input(monkeypatch):
    import pytest
    from anycubic_slicer_mcp import server
    assert window.login_prompt(["Prepare", "Login Expired"]) == "Login Expired"
    assert window.login_prompt(["• Anmeldung abgelaufen"]) and window.login_prompt(["Log in", "Preview"]) is None
    monkeypatch.setattr(server.cloud, "capture", lambda install: ({"image_size": [1600, 870]},
                        [{"text": "Login Expired", "box": [700, 400, 120, 20]}, {"text": "Log in", "box": [760, 480, 60, 20]}]))
    monkeypatch.setattr(server.cloud, "SHOT", type("P", (), {"read_bytes": lambda self: b"png"})())
    monkeypatch.setattr(window, "other_windows", lambda: ["Login Expired"])
    out = json.loads(server._window_shot()[1])
    assert "doesn't sign in" in out["blocked_by"] and out["dialogs"] == ["Login Expired"]
    sent = []
    monkeypatch.setattr(window, "click", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(window, "press", lambda *a, **k: sent.append(a))
    monkeypatch.setattr(window, "type_text", lambda *a, **k: sent.append(a))
    click = server.slicer_click.__wrapped__
    for kw in ({"text": "Log in"}, {"x": 10, "y": 10}, {"key": "tab"}, {"type_text": "secret"},
               {"key": "return", "confirm": True}):
        with pytest.raises(ValueError, match="sign-in prompt"):
            click(**kw)
    assert not sent


def test_minimised_window_is_restored_before_anything_else(monkeypatch, tmp_path):
    monkeypatch.setattr(window, "IS_MAC", False)
    monkeypatch.setattr(window, "IS_WIN", True)
    main = {"id": 1, "owner": "AnycubicSlicerNext.exe", "title": "x", "w": 160.0, "h": 28.0, "iconic": True}
    monkeypatch.setattr(window, "_win_list", lambda: [main])
    monkeypatch.setattr(window, "_front_is_slicer", lambda: True)  # a minimised window can still be 'foreground'
    fronted = []
    monkeypatch.setattr(window, "_win_front", lambda w: fronted.append(w["id"]))
    window.bring_to_front(Install(executable=tmp_path / "AnycubicSlicerNext.exe", data_dir=tmp_path, os_name="windows"))
    assert fronted == [1]
