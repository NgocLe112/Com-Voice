"""Local web application. Only the UI and explicit audio routes are served."""
import json
import logging
import re
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from setup_models import ROOT, ready
from speech import (MAX_REFERENCE_FRAMES, InputError, RATE, Synthesizer, as_mp3, clean_text,
                    read_reference, waveform, write_wav)
from voices import Voices

PORT = 8765
MODEL_IDLE_SECONDS = 60
WEB = ROOT / "web"
BUSY = "Đang tạo bản đọc. Hãy chờ hoặc dừng bản hiện tại trước."
MISSING = "Không tìm thấy bản đọc này trong lịch sử."


class RenderOptions(BaseModel):
    text: str
    speed: float = Field(ge=0.75, le=1.5, default=1.0, allow_inf_nan=False)
    denoise: bool = True
    voice: str
    voice_id: str | None = None
    output_format: Literal["wav", "mp3"] = "wav"


class Cancelled(Exception):
    pass


class Studio:
    def __init__(self, data):
        self.history = data / "ban-doc"
        self.history.mkdir(exist_ok=True, parents=True)
        self.voices = Voices(data)
        self.revision = uuid.uuid4().hex
        self.synth = Synthesizer()
        self.lock = threading.RLock()
        self.job = None
        self.stop = threading.Event()
        self.last_visit = time.monotonic()
        self.last_render = self.last_visit

    def busy(self):
        return self.job and self.job["state"] == "running"

    def require_idle(self):
        if self.busy():
            raise HTTPException(409, BUSY)

    def release_if_idle(self):
        with self.lock:
            if not self.busy() and time.monotonic() - self.last_render >= MODEL_IDLE_SECONDS:
                self.synth.unload()

    def entries(self, limit=None):
        result = []
        paths = self.history.glob("*.json")
        if limit is not None:
            paths = sorted(paths, key=lambda item: item.stat().st_mtime_ns, reverse=True)
        for path in paths:
            if re.fullmatch("[a-f0-9]{32}", path.stem) and path.with_suffix(".wav").is_file():
                try:
                    item = json.loads(path.read_text(encoding="utf-8"))
                    if item["id"] == path.stem:
                        result.append(item)
                        if limit is not None and len(result) >= limit:
                            break
                except (OSError, ValueError, TypeError, KeyError):
                    logging.warning("Không đọc được thông tin tệp %s", path.name)
        return sorted(result, key=lambda item: item["created"], reverse=True)

    def changed(self):
        self.revision = uuid.uuid4().hex

    def run(self, options: RenderOptions, key: str, voice_id: str):
        def update(message, done, total):
            with self.lock:
                if self.stop.is_set():
                    raise Cancelled()
                self.job.update(message=message, done=done, total=total)

        wav = self.history / f"{key}.wav"
        info = wav.with_suffix(".json")
        try:
            audio = self.synth.render(options.text, self.voices.path(voice_id), options.speed, options.denoise, update)
            entry = {"id": key, "text": options.text, "speed": options.speed,
                     "voice_name": self.voices.names[voice_id], "output_format": options.output_format,
                     "denoise": options.denoise, "created": datetime.now().astimezone().isoformat(),
                     "seconds": round(len(audio) / RATE, 3), "peaks": waveform(audio)}
            with self.lock:
                if self.stop.is_set():
                    raise Cancelled()
                write_wav(wav, audio)
                try:
                    if options.output_format == "mp3":
                        wav.with_suffix(".mp3").write_bytes(as_mp3(wav))
                    info.write_text(json.dumps(entry, ensure_ascii=False), encoding="utf-8")
                except Exception:
                    wav.unlink(missing_ok=True)
                    wav.with_suffix(".mp3").unlink(missing_ok=True)
                    info.unlink(missing_ok=True)
                    raise
                self.job.update(state="success", message="Đã tạo bản đọc", entry=entry)
        except Cancelled:
            with self.lock:
                self.job.update(state="cancelled", message="Đã dừng tạo bản đọc.")
        except Exception as exc:
            message = "Không thể tạo bản đọc. Hãy kiểm tra mẫu giọng và thử lại."
            if isinstance(exc, InputError):
                message = str(exc)
            else:
                logging.exception("Lỗi tổng hợp giọng nói")
            with self.lock:
                self.job.update(state="error", message=message)
        finally:
            with self.lock:
                self.changed()
                self.last_visit = self.last_render = time.monotonic()


def create_app(data: Path = ROOT / "data", port: int = PORT):
    studio = Studio(data)
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.state.studio = studio
    hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}

    @app.middleware("http")
    async def local_requests(request: Request, call_next):
        host = request.headers.get("host", "")
        origin = request.headers.get("origin")
        if host not in hosts or (origin and origin != f"http://{host}"):
            return Response(status_code=403)
        if request.headers.get("sec-fetch-site") in {"cross-site", "same-site"}:
            return Response(status_code=403)
        if request.method not in {"GET", "HEAD"}:
            if request.headers.get("x-giong-minh") != "1":
                return Response(status_code=403)
            maximum = (2 * MAX_REFERENCE_FRAMES + 4096
                       if request.url.path in {"/api/voice", "/api/voices"} else 64000)
            length = request.headers.get("content-length", "0")
            if (not length.isdecimal() or len(length) > 9 or int(length) > maximum or
                    request.headers.get("transfer-encoding")):
                return JSONResponse({"detail": "Tệp hoặc văn bản quá dài."}, status_code=413)
        studio.last_visit = time.monotonic()
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store" if request.url.path.startswith("/api/") else "no-cache",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Permissions-Policy": "camera=(), microphone=(self), geolocation=()",
            "Content-Security-Policy": (
                "default-src 'self'; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; frame-ancestors 'none'; object-src 'none'; "
                "base-uri 'none'; form-action 'none'"
            ),
        })
        return response

    @app.exception_handler(InputError)
    async def invalid(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.get("/")
    def index():
        return FileResponse(WEB / "index.html")

    @app.get("/api/status")
    def status():
        return {"app": "giong-minh", "ready": ready(), "api": 2, "revision": studio.revision}

    @app.get("/api/studio")
    def snapshot(latest: bool = False):
        with studio.lock:
            return {"voice": studio.voices.current(), "voices": studio.voices.catalog(), "revision": studio.revision,
                    "entries": studio.entries(1 if latest else None), "job": dict(studio.job) if studio.busy() else None}

    @app.get("/api/voices")
    def voices():
        with studio.lock:
            return {"voices": studio.voices.catalog(), "active": studio.voices.active}

    @app.get("/api/recent")
    def recent(limit: int = 10):
        with studio.lock:
            return {"entries": [{k:v for k,v in item.items() if k not in {"text", "peaks"}}
                                for item in studio.entries(max(1, min(limit, 50)))]}

    @app.get("/api/voice")
    def get_voice(v: str = ""):
        with studio.lock:
            key = studio.voices.active
            if not key:
                raise HTTPException(404, "Chưa lưu giọng mẫu.")
            if v and studio.voices.version(key) != v:
                raise HTTPException(409, "Giọng mẫu vừa thay đổi.")
            return Response(studio.voices.path(key).read_bytes(), media_type="audio/wav")

    @app.post("/api/voices")
    @app.put("/api/voice")
    async def put_voice(request: Request, name: str = "", activate: bool = True):
        audio = read_reference(await request.body())
        with studio.lock:
            studio.require_idle()
            key = studio.voices.add(audio, name, activate)
            studio.changed()
            return studio.voices.describe(key, peaks=True)

    @app.post("/api/voices/{key}/select")
    def select_voice(key: str):
        with studio.lock:
            studio.require_idle()
            studio.voices.choose(key)
            studio.changed()
            return studio.voices.current()

    @app.delete("/api/voice")
    def delete_voice(version: str = ""):
        with studio.lock:
            studio.require_idle()
            current = studio.voices.active
            if version and (not current or studio.voices.version(current) != version):
                raise HTTPException(409, "Giọng đang chọn vừa thay đổi. Hãy kiểm tra lại trước khi xóa.")
            studio.voices.remove_active()
            studio.synth.forget()
            studio.changed()
            return {"ok": True}

    @app.post("/api/render", status_code=202)
    def render(options: RenderOptions):
        options.text = clean_text(options.text)
        with studio.lock:
            studio.require_idle()
            voice_id = options.voice_id or studio.voices.active
            if not voice_id or voice_id not in studio.voices.names:
                raise HTTPException(400, "Hãy thu âm hoặc tải giọng mẫu của bạn trước.")
            if options.voice != studio.voices.version(voice_id):
                raise HTTPException(409, "Giọng mẫu vừa thay đổi. Hãy tải lại trang.")
            if not ready():
                raise HTTPException(503, "Thiếu mô hình. Hãy mở lại ứng dụng bằng tệp Mo Ung Dung.cmd.")
            studio.stop.clear()
            key = uuid.uuid4().hex
            studio.job = {"id": key, "state": "running", "message": "Đang chuẩn bị",
                          "done": 0, "total": 0}
            studio.changed()
            threading.Thread(target=studio.run, args=(options, key, voice_id), daemon=True).start()
            return dict(studio.job)

    @app.get("/api/job/{key}")
    def progress(key: str):
        with studio.lock:
            if studio.job is None or key != studio.job["id"]:
                if re.fullmatch("[a-f0-9]{32}", key):
                    info = studio.history / f"{key}.json"
                    if info.exists() and info.with_suffix(".wav").exists():
                        return {"id": key, "state": "success", "message": "Đã tạo bản đọc",
                                "entry": json.loads(info.read_text(encoding="utf-8"))}
                raise HTTPException(404, "Phiên tạo đã kết thúc. Hãy kiểm tra lịch sử.")
            return dict(studio.job)

    @app.delete("/api/job/{key}")
    def cancel(key: str):
        with studio.lock:
            if studio.busy() and studio.job["id"] == key:
                studio.stop.set()
                studio.job["message"] = "Đang dừng sau đoạn hiện tại"
                return {"requested": True}
            return {"requested": False}

    def recording(key):
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise HTTPException(404, MISSING)
        path = studio.history / f"{key}.wav"
        if not path.is_file():
            raise HTTPException(404, MISSING)
        return path

    @app.get("/api/audio/{key}.{ext}")
    def listen(key: str, ext: str, download: bool = False):
        path = recording(key)
        name = "Giong-Minh-" + datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y%m%d-%H%M%S")
        if ext == "wav":
            return FileResponse(path, media_type="audio/wav", filename=name + ".wav" if download else None)
        if ext == "mp3":
            if path.with_suffix(".mp3").is_file():
                return FileResponse(path.with_suffix(".mp3"), media_type="audio/mpeg", filename=name+".mp3")
            return Response(as_mp3(path), media_type="audio/mpeg",
                            headers={"Content-Disposition": f'attachment; filename="{name}.mp3"'})
        raise HTTPException(404, MISSING)

    @app.delete("/api/audio/{key}")
    def delete(key: str):
        with studio.lock:
            path = recording(key)
            try:
                path.with_suffix(".mp3").unlink(missing_ok=True)
                path.unlink()
                path.with_suffix(".json").unlink(missing_ok=True)
                if studio.job and studio.job["id"] == key:
                    studio.job = None
                studio.changed()
            except PermissionError as exc:
                raise HTTPException(409, "Tệp đang được sử dụng. Hãy dừng phát rồi thử lại.") from exc
        return {"ok": True}

    app.mount("/web", StaticFiles(directory=WEB))
    return app
