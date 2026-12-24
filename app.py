# -*- coding: utf-8 -*-
"""TemizBilgi: videodaki kişisel bilgileri siler (FFmpeg + ExifTool)."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VIDEO_EXT = {
    ".mp4",
    ".mov",
    ".m4v",
    ".mkv",
    ".webm",
    ".avi",
    ".wmv",
    ".3gp",
    ".mts",
    ".m2ts",
    ".ts",
    ".flv",
    ".mpg",
    ".mpeg",
    ".ogv",
    ".qt",
}
FASTSTART_EXT = {".mp4", ".m4v", ".mov", ".3gp", ".qt"}
SKIP_TAGS = {
    "SourceFile",
    "ExifToolVersion",
    "FileName",
    "Directory",
    "FilePermissions",
    "Error",
    "Warning",
}
PERSONAL_RE = re.compile(
    r"("
    r"date|time|gps|latitude|longitude|altitude|location|place|"
    r"make|model|lens|camera|serial|firmware|owner|device|"
    r"artist|author|creator|copyright|credit|comment|title|description|"
    r"encoder|encoding|software|tool|producer|handlername|"
    r"apple|iphone|ipad|android|samsung|xiaomi|huawei|google|"
    r"itunes|userdata|information|history|uniqueid|mediauid|"
    r"create|modify|year|purchase|account|genre|album|composer|"
    r"keywords|subject|headline|caption|by-line"
    r")",
    re.I,
)
EMPTY_DATE_RE = re.compile(r"^0000[:\-].*")
GENERIC_HANDLERS = {
    "videohandler",
    "soundhandler",
    "video handler",
    "sound handler",
    "audio handler",
    "core media video",
    "core media audio",
    "core media metadata",
    "datahandler",
    "alias data handler",
    "soun",
    "vide",
    "meta",
    "hint",
}
TECHNICAL_NAMES = {
    "duration",
    "trackduration",
    "mediaduration",
    "imageduration",
    "imagewidth",
    "imageheight",
    "imagesize",
    "megapixels",
    "videoframerate",
    "avgbitrate",
    "bitrate",
    "audiochannels",
    "audiosamplerate",
    "audiobitspersample",
    "audioformat",
    "compressorid",
    "compressortype",
    "bitdepth",
    "sourceimagewidth",
    "sourceimageheight",
    "rotation",
    "matrixstructure",
    "handlertype",
    "trackid",
    "nexttrackid",
    "timescale",
    "mediatimescale",
    "preferredrate",
    "preferredvolume",
    "balance",
    "graphicsmode",
    "opcolor",
    "majorbrand",
    "minorversion",
    "compatiblebrands",
    "moviedatasize",
    "moviedataoffset",
    "filesize",
    "filetype",
    "filetypeextension",
    "mimetype",
    "trackheaderversion",
    "mediaheaderversion",
    "movieheaderversion",
    "previewtime",
    "previewduration",
    "postertime",
    "selectiontime",
    "selectionduration",
    "currenttime",
    "tracklayer",
    "videofullrangeflag",
    "colorspace",
    "chromaformat",
    "bufferSize",
    "maxbitrate",
    "averagebitrate",
    "xresolution",
    "yresolution",
    "resolutionunit",
    "bitspersample",
    "encodingprocess",
    "colorcomponents",
    "ycbcrsubsampling",
    "trackvolume",
    "medialanguagecode",
    "pixelaspectratio",
    "mediadatasize",
    "mediadataoffset",
    "videohandler",
}

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
WINDOW = None


def _hide_console() -> None:
    if os.name != "nt":
        return
    try:
        import ctypes

        hwnd = ctypes.windll.kernel32.GetConsoleWindow()
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 0)
    except Exception:
        pass


def _which(names: list[str], extras: list[Path]) -> str | None:
    for extra in extras:
        if extra.is_file():
            return str(extra)
    for name in names:
        found = shutil.which(name)
        if found:
            return found
    return None


def find_ffmpeg() -> str | None:
    home = Path.home()
    extras = [
        ROOT / "tools" / "ffmpeg.exe",
        ROOT / "tools" / "ffmpeg" / "bin" / "ffmpeg.exe",
    ]
    winget = home / "AppData/Local/Microsoft/WinGet/Packages"
    if winget.is_dir():
        extras.extend(winget.glob("Gyan.FFmpeg*/ffmpeg-*/bin/ffmpeg.exe"))
    return _which(["ffmpeg", "ffmpeg.exe"], extras)


def find_ffprobe(ffmpeg: str | None) -> str | None:
    extras: list[Path] = [ROOT / "tools" / "ffprobe.exe"]
    if ffmpeg:
        sibling = Path(ffmpeg).with_name("ffprobe.exe")
        extras.insert(0, sibling)
    return _which(["ffprobe", "ffprobe.exe"], extras)


def find_exiftool() -> str | None:
    home = Path.home()
    extras = [
        ROOT / "tools" / "exiftool.exe",
        ROOT / "tools" / "ExifTool.exe",
        home / "AppData/Local/Programs/ExifTool/exiftool.exe",
        home / "AppData/Local/Programs/ExifTool/ExifTool.exe",
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "ExifTool" / "exiftool.exe",
    ]
    return _which(["exiftool", "exiftool.exe", "ExifTool.exe"], extras)


def run_cmd(cmd: list[str], timeout: int | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        timeout=timeout,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )


def decode(data: bytes) -> str:
    if not data:
        return ""
    for enc in ("utf-8", "utf-8-sig", "cp1254", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def is_empty_value(value: object) -> bool:
    text = str(value).strip().lower()
    if text in {"", "0", "n/a", "none", "null", "unknown", "und"}:
        return True
    if EMPTY_DATE_RE.match(str(value).strip()):
        return True
    return False


def is_personal_tag(full_name: str, value: object = "") -> bool:
    if is_empty_value(value):
        return False
    short = full_name.split(":")[-1]
    group = full_name.split(":")[0].lower() if ":" in full_name else ""
    if group in {"file", "system", "exiftool"}:
        return False
    if short.lower() in {n.lower() for n in TECHNICAL_NAMES}:
        return False
    if short.lower() in {"handlerdescription", "handlername"}:
        return str(value).strip().lower() not in GENERIC_HANDLERS
    if group in {"exif", "xmp", "iptc", "photoshop", "icc_profile", "keys", "userdata", "itemlist"}:
        return True
    return bool(PERSONAL_RE.search(short))


def unique_dest(path: Path) -> Path:
    if not path.exists():
        return path
    i = 2
    while True:
        candidate = path.with_name(f"{path.stem}_{i}{path.suffix}")
        if not candidate.exists():
            return candidate
        i += 1


def file_info(path: str) -> dict:
    p = Path(path)
    return {
        "path": str(p),
        "name": p.name,
        "dir": str(p.parent),
        "ext": p.suffix.lower(),
        "size": p.stat().st_size if p.exists() else 0,
        "is_video": p.suffix.lower() in VIDEO_EXT,
    }


def expand_paths(paths: list[str]) -> list[dict]:
    found: list[Path] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            for child in sorted(p.rglob("*")):
                if child.is_file() and child.suffix.lower() in VIDEO_EXT:
                    found.append(child)
        elif p.is_file():
            found.append(p)
    seen: set[str] = set()
    out: list[dict] = []
    for item in found:
        key = str(item.resolve())
        if key in seen:
            continue
        seen.add(key)
        info = file_info(key)
        if info["is_video"]:
            out.append(info)
    return out


def inspect_file(path: str) -> dict:
    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    exif = find_exiftool()
    p = Path(path)
    if not p.is_file():
        return {"ok": False, "error": "Dosya bulunamadı."}

    technical = {
        "duration": None,
        "width": None,
        "height": None,
        "fps": None,
        "vcodec": None,
        "acodec": None,
        "bitrate": None,
    }
    if ffprobe:
        probe = run_cmd(
            [
                ffprobe,
                "-hide_banner",
                "-show_format",
                "-show_streams",
                "-print_format",
                "json",
                str(p),
            ],
            timeout=60,
        )
        if probe.returncode == 0:
            try:
                data = json.loads(decode(probe.stdout) or "{}")
            except json.JSONDecodeError:
                data = {}
            fmt = data.get("format") or {}
            technical["duration"] = fmt.get("duration")
            technical["bitrate"] = fmt.get("bit_rate")
            for stream in data.get("streams") or []:
                if stream.get("codec_type") == "video" and not technical["vcodec"]:
                    technical["vcodec"] = stream.get("codec_name")
                    technical["width"] = stream.get("width")
                    technical["height"] = stream.get("height")
                    technical["fps"] = stream.get("avg_frame_rate")
                elif stream.get("codec_type") == "audio" and not technical["acodec"]:
                    technical["acodec"] = stream.get("codec_name")

    tags: list[dict] = []
    if exif:
        shot = run_cmd(
            [exif, "-a", "-G1", "-s", "-j", "-n", "-charset", "filename=UTF8", str(p)],
            timeout=90,
        )
        payload = decode(shot.stdout).strip()
        if payload:
            try:
                rows = json.loads(payload)
                blob = rows[0] if rows else {}
            except json.JSONDecodeError:
                blob = {}
            for key, value in blob.items():
                short = key.split(":")[-1]
                if short in SKIP_TAGS:
                    continue
                if value is None or value == "":
                    continue
                text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
                if len(text) > 240:
                    text = text[:237] + "…"
                tags.append(
                    {
                        "key": key,
                        "name": short,
                        "value": text,
                        "personal": is_personal_tag(key, text),
                    }
                )

    personal = [t for t in tags if t["personal"]]
    other = [t for t in tags if not t["personal"]]
    return {
        "ok": True,
        "path": str(p),
        "name": p.name,
        "size": p.stat().st_size,
        "technical": technical,
        "tags": tags,
        "personal": personal,
        "other": other,
        "personal_count": len(personal),
        "other_count": len(other),
    }


def rotation_of(path: str, ffprobe: str | None, exif: str | None) -> str | None:
    if ffprobe:
        shot = run_cmd(
            [
                ffprobe,
                "-v",
                "error",
                "-select_streams",
                "v:0",
                "-show_entries",
                "stream_tags=rotate",
                "-of",
                "default=nw=1:nk=1",
                path,
            ],
            timeout=30,
        )
        val = decode(shot.stdout).strip()
        if val:
            return val
    if exif:
        shot = run_cmd([exif, "-s3", "-Rotation", path], timeout=30)
        val = decode(shot.stdout).strip()
        if val:
            return val
    return None


def clean_one(path: str, overwrite: bool = False, keep_rotation: bool = True) -> dict:
    src = Path(path)
    if not src.is_file():
        return {"ok": False, "error": "Dosya bulunamadı.", "path": path}

    ffmpeg = find_ffmpeg()
    ffprobe = find_ffprobe(ffmpeg)
    exif = find_exiftool()
    if not ffmpeg:
        return {"ok": False, "error": "FFmpeg bulunamadı.", "path": path}
    if not exif:
        return {"ok": False, "error": "ExifTool bulunamadı.", "path": path}

    before = inspect_file(str(src))
    rotate = rotation_of(str(src), ffprobe, exif) if keep_rotation else None

    if overwrite:
        fd, tmp_name = tempfile.mkstemp(suffix=src.suffix, dir=str(src.parent), prefix=".__temiz__")
        os.close(fd)
        dest = Path(tmp_name)
    else:
        dest = unique_dest(src.with_name(f"{src.stem}_clean{src.suffix}"))

    # Yalnız görüntü ve ses alınır: bazı drone ve aksiyon kameraları GPS'i altyazı
    # ya da veri kanalına yazıyor, o kanallar kopyalanırsa konum dosyada kalır.
    cmd = [
        ffmpeg, "-y", "-i", str(src),
        "-map", "0:V?", "-map", "0:a?", "-sn", "-dn",
        "-map_metadata", "-1", "-map_chapters", "-1",
        "-c", "copy",
    ]
    if src.suffix.lower() in FASTSTART_EXT:
        cmd += ["-movflags", "+faststart"]
    if rotate:
        cmd += ["-metadata:s:v:0", f"rotate={rotate}"]
    cmd.append(str(dest))
    first = run_cmd(cmd)

    if first.returncode != 0 or not dest.exists() or dest.stat().st_size == 0:
        dest.unlink(missing_ok=True)
        err = decode(first.stderr).strip().splitlines()
        hint = err[-1] if err else "FFmpeg kopyalama başarısız."
        return {"ok": False, "error": hint, "path": path}

    exif_cmd = [exif, "-all=", "-overwrite_original", "-q", "-q", str(dest)]
    run_cmd(exif_cmd, timeout=120)
    if keep_rotation and rotate:
        run_cmd(
            [exif, f"-Rotation={rotate}", "-overwrite_original", "-q", "-q", str(dest)],
            timeout=60,
        )

    final_path = dest
    if overwrite:
        try:
            os.replace(str(dest), str(src))
            final_path = src
        except OSError as exc:
            return {
                "ok": False,
                "error": f"Üzerine yazılamadı: {exc}",
                "path": path,
                "output": str(dest),
            }

    after = inspect_file(str(final_path))
    return {
        "ok": True,
        "path": path,
        "output": str(final_path),
        "before_personal": before.get("personal_count", 0),
        "after_personal": after.get("personal_count", 0),
        "after": after,
        "size": final_path.stat().st_size,
    }


class Api:
    def status(self) -> dict:
        ffmpeg = find_ffmpeg()
        ffprobe = find_ffprobe(ffmpeg)
        exif = find_exiftool()
        return {
            "ffmpeg": bool(ffmpeg),
            "ffprobe": bool(ffprobe),
            "exiftool": bool(exif),
            "ffmpeg_path": ffmpeg,
            "exiftool_path": exif,
            "ready": bool(ffmpeg and exif),
        }

    def expand(self, paths: list[str]) -> list[dict]:
        return expand_paths(paths or [])

    def pick_files(self) -> list[dict]:
        if WINDOW is None:
            return []
        import webview

        chosen = WINDOW.create_file_dialog(
            webview.FileDialog.OPEN,
            allow_multiple=True,
            file_types=(
                "Video (*.mp4;*.mov;*.m4v;*.mkv;*.webm;*.avi;*.wmv;*.3gp;*.mts;*.m2ts;*.ts;*.flv;*.mpg;*.mpeg)",
                "Tüm dosyalar (*.*)",
            ),
        )
        if not chosen:
            return []
        return expand_paths(list(chosen))

    def inspect(self, path: str) -> dict:
        return inspect_file(path)

    def clean_one(self, path: str, overwrite: bool = False, keep_rotation: bool = True) -> dict:
        return clean_one(path, overwrite=overwrite, keep_rotation=keep_rotation)

    def open_folder(self, path: str) -> bool:
        target = Path(path)
        folder = target.parent if target.is_file() else target
        if not folder.exists():
            return False
        if os.name == "nt":
            if target.is_file():
                subprocess.run(["explorer", "/select,", str(target)], creationflags=CREATE_NO_WINDOW)
            else:
                os.startfile(folder)  # noqa: S606
        return True


def bind_drop(window) -> None:
    gate = window.dom.get_element("#gate")
    if not gate:
        return

    def on_drop(event: dict) -> None:
        files = (event or {}).get("dataTransfer", {}).get("files", [])
        paths = [f.get("pywebviewFullPath") for f in files if f.get("pywebviewFullPath")]
        if not paths:
            return
        window.evaluate_js(f"window.__addPaths({json.dumps(paths)})")

    gate.on("dragover", lambda _e: None)
    gate.on("drop", on_drop)


def main() -> None:
    global WINDOW
    try:
        import webview
    except ImportError:
        raise SystemExit("pywebview kurulu değil: pip install -r requirements.txt") from None

    ui = (ROOT / "ui" / "index.html").resolve()
    if not ui.is_file():
        raise SystemExit(f"Arayüz bulunamadı: {ui}")

    api = Api()
    WINDOW = webview.create_window(
        "TemizBilgi",
        ui.as_uri(),
        js_api=api,
        width=1240,
        height=820,
        min_size=(980, 680),
        background_color="#0e0d0b",
        text_select=True,
    )

    def on_shown() -> None:
        _hide_console()

    def on_loaded() -> None:
        try:
            bind_drop(WINDOW)
        except Exception:
            pass

    WINDOW.events.shown += on_shown
    WINDOW.events.loaded += on_loaded
    webview.start()


if __name__ == "__main__":
    main()
