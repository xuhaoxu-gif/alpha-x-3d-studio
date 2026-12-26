"""Local macOS Bambu Studio adapter. No access to a printer, account, or network API."""
import argparse
import json
import math
import os
from pathlib import Path
import plistlib
import re
import subprocess
import tempfile
import zipfile


def _app():
    candidates = [
        os.environ.get("BAMBU_STUDIO_APP"),
        "/Applications/BambuStudio.app",
        Path.home() / "Applications/BambuStudio.app",
        "/Applications/Bambu Studio.app",
        Path.home() / "Applications/Bambu Studio.app",
    ]
    for candidate in filter(None, candidates):
        try:
            app = Path(candidate).expanduser().resolve()
            contents = app / "Contents"
            meta = plistlib.loads((contents / "Info.plist").read_bytes())
            if (meta.get("CFBundleIdentifier") == "com.bambulab.bambu-studio"
                    and os.access(contents / "MacOS/BambuStudio", os.X_OK)):
                return app, meta.get("CFBundleShortVersionString")
        except (OSError, ValueError, plistlib.InvalidFileException):
            continue
    return None, None


def _profile(folder, name, stack=()):
    """Flatten BBL's inherited system presets and their G-code/property includes."""
    if (not isinstance(name, str) or not name or Path(name).name != name
            or name in stack or len(stack) > 16):
        raise ValueError("无效的拓竹预设或循环引用")
    item = json.loads((folder / (name + ".json")).read_text(encoding="utf-8-sig"))
    chain = stack + (name,)
    parent = item.pop("inherits", None)
    out = _profile(folder, parent, chain) if parent else {}
    for include in item.pop("include", []):
        out.update(_profile(folder, include, chain))
    out.update(item)
    return out


def _active():
    primary = Path.home() / "Library/Application Support/BambuStudio"
    conf = json.loads((primary / "BambuStudio.conf").read_text(encoding="utf-8-sig"))
    name = conf["presets"]["machine"]
    roots = [primary / "system/BBL"]
    app, _ = _app()
    if app:
        roots.append(app / "Contents/Resources/profiles/BBL")
    for root in roots:
        try:
            return root, _profile(root / "machine", name), conf["presets"].get("process")
        except (OSError, TypeError, ValueError):
            continue
    raise ValueError("未找到正式版当前设备的完整 BBL 预设，请在 Bambu Studio 中核对机型")


def _size(profile):
    points = [list(map(float, p.split("x"))) for p in profile["printable_area"]]
    xs, ys = zip(*points)
    result = [max(xs)-min(xs), max(ys)-min(ys), float(profile["printable_height"])]
    if not all(math.isfinite(x) and x > 0 for x in result):
        raise ValueError("打印范围无效")
    return result


def status():
    """Inspect the stable edition's saved selection. Never infer a connected printer."""
    app, version = _app()
    result = dict(installed=bool(app), app=str(app) if app else None, version=version,
                  printer=None, nozzle=None, bed=None, preset=None, process=None,
                  bed_exclusions=None, source=None)
    try:
        root, machine, process = _active()
        nozzle = float(machine["nozzle_diameter"][0])
        if not math.isfinite(nozzle) or nozzle <= 0:
            raise ValueError("喷嘴直径无效")
        result.update(printer=machine["printer_model"], preset=machine["name"],
                      bed=_size(machine), nozzle=nozzle,
                      process=process if isinstance(process, str) and "@BBL" in process else None,
                      bed_exclusions=machine.get("bed_exclude_area", []),
                      source="Bambu Studio 正式版保存的机型预设")
    except (OSError, ValueError, TypeError, AttributeError, KeyError, IndexError):
        result["warning"] = "无法确认正式版打印机预设，请在 Bambu Studio 内核对"
    return result


def _model(path, extensions):
    model = Path(path).expanduser().resolve(strict=True)
    if (not model.is_file() or model.suffix.lower() not in extensions
            or model.name.lower().endswith(".gcode.3mf") or model.stat().st_size == 0):
        raise ValueError("请选择未切片的模型 " + " / ".join(extensions))
    if model.suffix.lower() == ".3mf":
        try:
            with zipfile.ZipFile(model) as archive:
                entries = [n.lower() for n in archive.namelist()]
                if (not any(n.startswith("3d/") and n.endswith(".model") for n in entries)
                        or any(n.endswith((".gcode", ".bgcode")) for n in entries)):
                    raise ValueError("请选择含有几何体且未切片的 3MF")
        except zipfile.BadZipFile as exc:
            raise ValueError("3MF 文件格式无效") from exc
    return model


def open_model(path):
    """Send a generated model to Launch Services. No slice or print action."""
    model = _model(path, (".stl", ".3mf"))
    app, _ = _app()
    if not app:
        raise FileNotFoundError("未找到 Bambu Studio 正式版，请检查磁盘或设置 BAMBU_STUDIO_APP")
    subprocess.run(["/usr/bin/open", "-a", str(app), str(model)], check=True, timeout=20)
    return {"ok": True, "requested": model.name, "printed": False}


def _profiles():
    root, machine, _ = _active()
    proc = machine["default_print_profile"]
    material = machine["default_filament_profile"][0]
    process = _profile(root / "process", proc)
    filament = _profile(root / "filament", material)
    for profile in (process, filament):
        compatible = profile.get("compatible_printers")
        if compatible and machine["name"] not in compatible:
            raise ValueError("切片预设与当前机型不匹配")
    if any(item.get("post_process") not in (None, "", [], [""]) for item in (machine, process, filament)):
        raise ValueError("不执行预设中的外部后处理脚本")
    machine["printer_settings_id"] = machine["name"]
    process["print_settings_id"] = proc
    filament["filament_settings_id"] = [material]
    return machine, process, filament


def slice_check(path):
    """Verify a single STL with a temporary local dry slice. Never keep or send toolpaths."""
    model = _model(path, (".stl",))
    app, version = _app()
    if not app:
        raise FileNotFoundError("未找到 Bambu Studio 正式版")
    profiles = _profiles()
    with tempfile.TemporaryDirectory(prefix="alpha3d-") as temp:
        work = Path(temp)
        (work / "config").mkdir()
        for kind, profile in zip(("machine", "process", "filament"), profiles):
            (work / (kind + ".json")).write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
        args = [str(app / "Contents/MacOS/BambuStudio"), "--datadir", str(work / "config"),
                "--debug", "1", "--arrange", "1", "--load-settings", "machine.json;process.json",
                "--load-filaments", "filament.json", "--slice", "0", "--outputdir", str(work),
                str(model)]
        run = subprocess.run(args, cwd=temp, capture_output=True, timeout=180)
        summary_path = work / "result.json"
        summary = json.loads(summary_path.read_text()) if summary_path.is_file() else {}
        if run.returncode or summary.get("return_code", 0):
            raise RuntimeError("Bambu Studio 试切片失败，退出码 %s，请检查预设、模型尺寸和摆放" % run.returncode)
        paths = sorted(work.glob("plate_*.gcode"))
        if not paths or len(paths) != len(summary.get("sliced_plates", paths)):
            raise RuntimeError("未收到完整切片轨迹，请在 Bambu Studio 中复查")
        plates = []
        for output in paths:
            layer_count, weight, estimate, active, extrusion = 0, None, None, False, False
            with output.open("rb") as stream:
                for line in stream:
                    if line.startswith(b"; total filament weight [g]"):
                        weight = float(line.split(b":", 1)[1])
                    elif line.startswith(b"; model printing time:") and b"total estimated time:" in line:
                        estimate = line.split(b"total estimated time:", 1)[1].decode("ascii", "ignore").strip()
                    elif line.startswith(b"; CHANGE_LAYER"):
                        layer_count += 1
                    elif line.startswith(b"; FEATURE:"):
                        active = b"Custom" not in line
                    elif active and not extrusion and re.search(rb"^G[123] .*\bE[0-9.]+", line):
                        extrusion = True
            if not extrusion or not layer_count:
                raise RuntimeError("未找到分层或模型挤出轨迹，请检查模型")
            plates.append({"layers": layer_count, "filament_g": weight, "estimate": estimate})
        warnings = []
        errors = [row for row in (run.stdout + run.stderr).splitlines() if b"[error]" in row]
        if any(b"Invalid T command (T65535)" in row for row in errors):
            warnings.append("切片器报告 T65535 工具指令异常，请在 Bambu Studio 中复核结束代码")
        if any(b"Invalid T command (T65535)" not in row for row in errors):
            warnings.append("切片日志存在其他错误，请在 Bambu Studio 中复核")
        return {"ok": True, "version": version, "model": model.name,
                "printer": profiles[0]["name"], "process": profiles[1]["name"],
                "filament": profiles[2]["name"], "plates": len(plates), "preview": plates,
                "gcode_bytes": sum(p.stat().st_size for p in paths), "printed": False,
                "mode": "机型默认工艺和耗材临时试切，未发送或保留 G-code", "warnings": warnings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action")
    sub.add_parser("status")
    for action in ("check", "open"):
        sub.add_parser(action).add_argument("model")
    options = parser.parse_args()
    try:
        result = (slice_check(options.model) if options.action == "check"
                  else open_model(options.model) if options.action == "open" else status())
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, RuntimeError, KeyError, IndexError, TypeError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"Bambu Studio: {exc}\n")
