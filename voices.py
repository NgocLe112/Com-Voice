"""Named voice samples, managed only by the local studio process under Studio.lock."""
from pathlib import Path
import json
import re
import uuid

import soundfile as sf

from speech import InputError, waveform, write_wav


def voice_name(value):
    value = " ".join(value.split())
    if len(value) > 64 or any(not c.isprintable() for c in value):
        raise InputError("Tên giọng cần có tối đa 64 ký tự hiển thị được.")
    return value


class Voices:
    def __init__(self, data: Path):
        self.base = data / "giong"
        self.base.mkdir(parents=True, exist_ok=True)
        self.index = self.base / "index.json"
        self.legacy = data / "giong-mau.wav"
        catalog = json.loads(self.index.read_text(encoding="utf-8")) if self.index.exists() else {}
        self.names = {key: name for key, name in catalog.get("names", {}).items()
                      if re.fullmatch("[0-9a-f]{32}|legacy", key) and self.path(key).is_file()}
        if self.legacy.is_file() and not self.index.exists():
            self.names["legacy"] = "Giọng của tôi"
        selected = catalog.get("active")
        self.active = selected if selected in self.names else next(iter(self.names), None)

    def path(self, key):
        if key == "legacy":
            return self.legacy
        if not re.fullmatch("[0-9a-f]{32}", key):
            raise InputError("Mã giọng mẫu không hợp lệ.")
        return self.base / f"{key}.wav"

    def save(self, names, active):
        if not names:
            self.index.unlink(missing_ok=True)
            self.names, self.active = {}, None
            return
        tmp = self.index.with_suffix(".tmp")
        tmp.write_text(json.dumps({"names": names, "active": active}, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.index)
        self.names, self.active = names, active

    def add(self, samples, name="", activate=True):
        name = voice_name(name)
        used = {n.casefold() for n in self.names.values()}
        if not name:
            n = 1
            name = "Giọng của tôi"
            while name.casefold() in used:
                n += 1
                name = f"Giọng của tôi {n}"
        if name.casefold() in used:
            raise InputError("Đã có mẫu mang tên này. Hãy chọn một tên khác.")
        key = uuid.uuid4().hex
        path = self.path(key)
        write_wav(path, samples)
        try:
            self.save({**self.names, key: name}, key if activate or not self.active else self.active)
        except OSError:
            path.unlink(missing_ok=True)
            raise
        return key

    def choose(self, key):
        if key not in self.names:
            raise InputError("Không tìm thấy giọng mẫu. Hãy xem lại danh sách giọng.")
        self.save(self.names, key)

    def remove_active(self):
        if not self.active:
            return
        key = self.active
        names = {k:v for k,v in self.names.items() if k != key}
        path = self.path(key)
        # Quarantine the clip until its catalog update has been committed.
        pending = path.with_suffix(".removing")
        path.replace(pending)
        try:
            self.save(names, next(iter(names), None))
        except OSError:
            pending.replace(path)
            raise
        pending.unlink()

    def version(self, key):
        return f"{key}-{self.path(key).stat().st_mtime_ns}"

    def describe(self, key, peaks=False):
        path = self.path(key)
        info = sf.info(path)
        item = {"id": key, "name": self.names[key], "active": key == self.active,
                "seconds": round(info.frames / info.samplerate, 3), "version": self.version(key)}
        if peaks:
            item["peaks"] = waveform(sf.read(path, dtype="float32")[0])
        return item

    def catalog(self):
        return [self.describe(key) for key in self.names]

    def current(self):
        return self.describe(self.active, peaks=True) if self.active else None
