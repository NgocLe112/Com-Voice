"""Local-only stdio bridge to Giọng Mình. No mic, network URLs or shell commands."""
from __future__ import annotations

import http.client
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from typing import Annotated, Literal, Any
from urllib.parse import urlencode
import wave

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import Field

from setup_models import ROOT
from speech import MAX_REFERENCE_FRAMES, MAX_REFERENCE_SECONDS, RATE


TEST = "--test" in sys.argv
PORT = 18765 if TEST else 8765
DATA = ROOT / (".test/data" if TEST else "data")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
START_LOCK = threading.Lock()
READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ADD = ToolAnnotations(readOnlyHint=False, destructiveHint=False, openWorldHint=False)
CHANGE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)
JobID = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Wait = Annotated[int, Field(ge=0, le=35)]

mcp = FastMCP(
    "giong_minh",
    instructions=(
        "Vietnamese voice studio on this PC. For the user's own or default voice, "
        "omit voice in create_narration so the current local selection is used. "
        "Do not reuse an old name or ID unless explicitly requested. "
        "Use list_voices(active_only=True) to check the selection, or list_voices() for all voices. "
        "Use upload_voice only for audio the user owns or has permission to use. "
        "Use create_narration to synthesize, then get_narration with the same job_id "
        "until success. Return the local file path to the user. Do not resubmit a running job."
    ),
    log_level="WARNING",
)


def request(path, method="GET", body=None, timeout=10):
    """Fixed IPv4 loopback. Never follow redirects or use environment proxies."""
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=timeout)
    headers = {"X-Giong-Minh": "1"}
    if isinstance(body, dict):
        headers["Content-Type"] = "application/json"
        body = json.dumps(body, ensure_ascii=False).encode("utf-8")
    elif body is not None:
        headers["Content-Type"] = "audio/wav"
    try:
        c.request(method, "/api/" + path, body=body, headers=headers)
        response = c.getresponse()
        result = json.loads(response.read())
        if not 200 <= response.status < 300:
            detail = result.get("detail")
            raise ToolError(detail if isinstance(detail, str) else "Dữ liệu yêu cầu không hợp lệ.")
        return result
    except (ValueError, http.client.HTTPException) as exc:
        raise ToolError("Phản hồi từ phòng thu không hợp lệ. Hãy kiểm tra cổng ứng dụng.") from exc
    finally:
        c.close()


def check_server():
    try:
        status = request("status", timeout=2)
    except (ConnectionRefusedError, TimeoutError, ConnectionResetError):
        return False
    if status.get("app") != "giong-minh" or status.get("api") != 2:
        raise ToolError(f"Cổng {PORT} đang chạy ứng dụng khác hoặc phiên bản cũ. Hãy mở lại Giọng Mình.")
    if not status["ready"]:
        raise ToolError("Thiếu mô hình. Hãy mở Mo Ung Dung.cmd để tải lại.")
    return True


def ensure_studio():
    with START_LOCK:
        if check_server():
            return
        args = [sys.executable, "-X", "utf8", str(ROOT / "launch.py"), "--background"]
        if TEST:
            args.append("--test")
        child = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
        # Other assistant clients could be starting the same studio concurrently.
        until = time.monotonic() + 18
        while time.monotonic() < until:
            time.sleep(.25)
            if check_server():
                return
            if child.poll() is not None:
                break
    raise ToolError("Không khởi động được phòng thu. Hãy mở Mo Ung Dung.cmd để xem lỗi.")


def local_clip(file_path, start, duration):
    """Decode just a selected stretch of a local audio file. No playlist or network input."""
    import imageio_ffmpeg
    path = Path(file_path)
    allowed = {".wav", ".mp3", ".m4a", ".aac", ".flac", ".webm", ".ogg", ".opus"}
    if not path.is_absolute() or path.suffix.lower() not in allowed:
        raise ToolError("Cần đường dẫn tuyệt đối đến tệp WAV, MP3, M4A, AAC, FLAC, WebM, OGG hoặc Opus.")
    if path.drive.startswith("\\") or ":" in str(path)[len(path.drive):]:
        raise ToolError("Chỉ nhận tệp âm thanh cục bộ.")
    try:
        path = path.resolve(strict=True)
        if path.drive.startswith("\\") or path.suffix.lower() not in allowed or not path.is_file():
            raise ToolError("Hãy chọn một tệp âm thanh có trên máy.")
        if os.name == "nt":
            import ctypes
            if ctypes.windll.kernel32.GetDriveTypeW(path.anchor) == 4:
                raise ToolError("Hãy sao chép bản thu về ổ đĩa trên máy rồi thử lại.")
        if path.stat().st_size > 25 * 1024 * 1024:
            raise ToolError("Tệp quá 25 MB. Hãy cắt ngắn bản thu trước.")
    except (OSError, ValueError) as exc:
        raise ToolError("Không mở được tệp nguồn. Kiểm tra đường dẫn cục bộ và quyền đọc.") from exc
    # AAC packet timestamps can end a few milliseconds before the requested
    # boundary. Decode a small margin and trim by mono sample count.
    requested = min(MAX_REFERENCE_FRAMES, round(duration * RATE))
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-v", "error",
           "-protocol_whitelist", "file", "-format_whitelist",
           "wav,mp3,mov,mp4,m4a,3gp,3g2,mj2,aac,flac,matroska,webm,ogg",
           "-ss", f"{start:.3f}", "-i", str(path), "-map", "0:a:0", "-t", f"{duration + .10:.3f}",
           "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:1"]
    try:
        result = subprocess.run(cmd, capture_output=True, check=True, timeout=20, creationflags=NO_WINDOW)
    except (subprocess.SubprocessError, OSError) as exc:
        raise ToolError("Không đọc được bản thu. Hãy thử tệp WAV hoặc MP3 khác.") from exc
    if len(result.stdout) < 3 * RATE * 2:
        raise ToolError("Từ vị trí đã chọn còn dưới 3 giây âm thanh. Hãy chọn điểm bắt đầu sớm hơn.")
    data = io.BytesIO()
    with wave.open(data, "wb") as out:
        out.setparams((1, 2, RATE, 0, "NONE", ""))
        out.writeframes(result.stdout[:requested * 2])
    return data.getvalue()


def find_voice(voice):
    items = request("voices")["voices"]
    if not items:
        raise ToolError("Chưa có giọng mẫu. Dùng upload_voice hoặc thu giọng ở phòng thu trước.")
    for item in items:
        if ((not voice and item["active"]) or item["id"] == voice or
                item["name"].casefold() == voice.strip().casefold()):
            return item
    raise ToolError("Không tìm thấy giọng này. Dùng list_voices để xem tên hoặc mã giọng.")


def compact(voice):
    return {field: voice[field] for field in ("id", "name", "active", "seconds")}


def recording(entry):
    key = entry["id"]
    if not re.fullmatch("[0-9a-f]{32}", key):
        raise ToolError("Mã bản đọc không hợp lệ.")
    fmt = "mp3" if entry.get("output_format") == "mp3" else "wav"
    base = DATA / "ban-doc" / key
    result = {"job_id":key, "state":"success", "seconds":entry["seconds"], "format":fmt,
              "voice":entry.get("voice_name"), "created":entry["created"],
              "audio_path":str(base.with_suffix("." + fmt)), "wav_path":str(base.with_suffix(".wav"))}
    if not Path(result["audio_path"]).is_file():
        raise ToolError("Tệp bản đọc đã bị di chuyển hoặc xóa.")
    return result


def wait_for(key, seconds):
    until = time.monotonic() + seconds
    while True:
        job = request("job/" + key)
        if job["state"] == "success":
            return recording(job["entry"])
        if job["state"] == "error":
            raise ToolError(job["message"])
        if job["state"] != "running" or time.monotonic() >= until:
            return {"job_id":key, **{k:job[k] for k in ("state", "message", "done", "total")}}
        time.sleep(.5)


@mcp.tool(annotations=READ)
def list_voices(active_only: bool = False) -> dict[str, Any]:
    """List saved voice metadata. Set active_only=true to return only the current default, or an empty list if unset. No audio."""
    ensure_studio()
    return {"voices": [compact(v) for v in request("voices")["voices"] if not active_only or v["active"]],
            "studio_url": f"http://127.0.0.1:{PORT}/"}


@mcp.tool(annotations=ADD)
def upload_voice(file_path: str, name: str = "", start_seconds: Annotated[float, Field(ge=0, le=600)] = 0,
                 duration_seconds: Annotated[float, Field(ge=3, le=MAX_REFERENCE_SECONDS)] = MAX_REFERENCE_SECONDS,
                 activate: bool = True) -> dict[str, Any]:
    """Add a named sample from an authorized, absolute local audio path. WAV/MP3/M4A/FLAC/AAC/OGG/WebM, max 25 MB. Select 3–30 seconds. Prefer 20–30 seconds of clean speech from one person. Does not overwrite an existing voice."""
    ensure_studio()
    clip = local_clip(file_path, start_seconds, duration_seconds)
    query = urlencode({"name": name, "activate": str(activate).lower()})
    return compact(request("voices?" + query, "POST", clip))


@mcp.tool(annotations=CHANGE)
def select_voice(voice: str) -> dict[str, Any]:
    """Make an existing voice name or ID the default for the studio and both assistants."""
    ensure_studio()
    item = find_voice(voice)
    return compact(request("voices/" + item["id"] + "/select", "POST"))


@mcp.tool(annotations=ADD)
def create_narration(text: Annotated[str, Field(min_length=1, max_length=5000)], voice: str = "",
                     output_format: Literal["wav","mp3"] = "wav",
                     speed: Annotated[float, Field(ge=.75,le=1.5)] = 1.0,
                     denoise: bool = True, wait_seconds: Wait = 20) -> dict[str, Any]:
    """Read Vietnamese text. Omit voice for the current default, refreshed on every call. Pass a name or ID only for an explicit override. Returns audio_path on success. When running, continue with get_narration(job_id) without resubmitting."""
    ensure_studio()
    item = find_voice(voice)
    job = request("render", "POST", {"voice_id":item["id"], "voice":item["version"], "text":text,
                                     "output_format":output_format, "speed":speed, "denoise":denoise})
    return wait_for(job["id"], wait_seconds)


@mcp.tool(annotations=READ)
def get_narration(job_id: JobID, wait_seconds: Wait = 15) -> dict[str, Any]:
    """Wait up to wait_seconds for a submitted job, or retrieve its existing WAV/MP3 path."""
    ensure_studio()
    return wait_for(job_id, wait_seconds)


@mcp.tool(annotations=READ)
def list_narrations(limit: Annotated[int, Field(ge=1,le=50)] = 10) -> dict[str, Any]:
    """Get recent local file paths and durations, newest first, without the scripts or audio bytes."""
    ensure_studio()
    return {"recordings": [recording(item) for item in request("recent?limit=" + str(limit))["entries"]]}


@mcp.tool(annotations=ToolAnnotations(readOnlyHint=False,destructiveHint=True,openWorldHint=False))
def cancel_narration(job_id: JobID) -> dict[str, Any]:
    """Request cancellation for a specific current render after its current segment. No saved files are deleted."""
    ensure_studio()
    return request("job/" + job_id, "DELETE")


if __name__ == "__main__":
    mcp.run(transport="stdio")

