"""Offline reference processing and synthesis. All audio is mono, 48 kHz."""
import io
import gc
import subprocess
import unicodedata
import wave
from pathlib import Path
from typing import Callable

from setup_models import configure

configure()

import imageio_ffmpeg
import numpy as np
import soundfile as sf

RATE = 48_000
LIMIT = 5000
MAX_REFERENCE_SECONDS = 30
MAX_REFERENCE_FRAMES = RATE * MAX_REFERENCE_SECONDS


class InputError(ValueError):
    pass


def write_wav(path, samples):
    temporary = path.with_suffix(".tmp")
    try:
        sf.write(temporary, samples, RATE, format="WAV", subtype="PCM_16")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def clean_text(value: str) -> str:
    text = unicodedata.normalize("NFC", value).strip()
    if len(text) > LIMIT:
        raise InputError("Mỗi lần tạo được tối đa 5.000 ký tự. Hãy chia nhỏ nội dung.")
    if not any(c.isalnum() for c in text):
        raise InputError("Hãy nhập ít nhất một từ hoặc một số để đọc.")
    if any(len(part) > 160 for part in text.split()):
        raise InputError("Có một từ hoặc đường dẫn quá dài. Hãy rút gọn trước khi tạo.")
    return text


def read_reference(data: bytes) -> np.ndarray:
    try:
        with wave.open(io.BytesIO(data), "rb") as wav:
            if (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) != (1, 2, RATE):
                raise wave.Error()
            samples = np.frombuffer(wav.readframes(MAX_REFERENCE_FRAMES + 1), dtype="<i2").astype("float32") / 32768
    except (wave.Error, EOFError, ValueError) as exc:
        raise InputError("Không đọc được bản thu. Hãy chọn lại tệp hoặc thu lại.") from exc
    if not 3 * RATE <= len(samples) <= MAX_REFERENCE_FRAMES:
        raise InputError(f"Hãy chọn một đoạn giọng nói dài từ 3 đến {MAX_REFERENCE_SECONDS} giây.")
    samples -= samples.mean()
    peak = np.abs(samples).max()
    windows = samples[:len(samples) // 960 * 960].reshape(-1, 960)
    energy = np.sqrt(np.mean(np.square(windows), axis=1))
    active = energy > max(0.001, 0.02 * peak)
    if peak < 0.008 or active.sum() < 50:
        raise InputError("Bản thu quá nhỏ hoặc có nhiều khoảng lặng. Hãy nói gần mic hơn và thu lại.")
    if (np.abs(samples) > 0.995).mean() > 0.035:
        raise InputError("Âm thanh bị vỡ. Hãy giảm âm lượng mic và thu lại.")
    return samples * (0.9 / peak)


def style_window(samples: np.ndarray, sr: int) -> np.ndarray:
    """Pick up to 8 s of continuous, active speech for the Turbo acoustic prompt."""
    size = 8 * sr
    if samples.size <= size:
        return samples
    step = sr // 20
    frames = samples[:samples.size // step * step].reshape(-1, step)
    rms = np.sqrt(np.mean(frames * frames, axis=1))
    active = rms >= max(0.001, 0.035 * float(rms.max()))
    weights = np.where(rms > .75, -1, active.astype(np.int32))
    width = size // step
    scores = np.convolve(weights, np.ones(width, dtype=np.int32), mode="valid")
    scores -= 2 * active[:scores.size] + 2 * active[width-1:]
    first = int(np.argmax(scores))
    chosen = samples[first * step:first * step + size]
    bounds = np.flatnonzero(active[first:first + width])
    if not len(bounds):
        return chosen
    begin = max(0, (int(bounds[0]) - 3) * step)
    end = min(size, (int(bounds[-1]) + 4) * step)
    return chosen[begin:end] if end - begin >= 3 * sr else chosen


def analyze_voice(engine, samples: np.ndarray, sr: int, denoise: bool):
    # Turbo's prepare_reference crops both inputs at 8 s by default. Keep the
    # short prompt for rhythm, but use the independent 30 s speaker encoder.
    prompt = style_window(samples, sr)
    embedding, codes = engine.prepare_reference(prompt, sr=sr, denoise=denoise)
    if samples.size > 8 * sr:
        embedding = engine.extract_speaker_emb(samples, sr=sr)
    if (embedding is None or not np.isfinite(embedding).all() or not embedding.any()
            or codes is None or not codes.size):
        raise InputError("Không nhận diện được giọng trong mẫu. Hãy chọn đoạn nói rõ hơn.")
    return {"speaker_emb": embedding, "codes": codes}


def waveform(samples: np.ndarray, bins=320):
    """Fixed-size peak envelope for the seek bar, including the final short frame."""
    width = max(1, (len(samples) + bins - 1) // bins)
    peaks = np.pad(np.abs(samples), (0, width * bins - len(samples))).reshape(bins, width).max(1)
    return np.rint(100 * (peaks / max(float(peaks.max()), 0.001)) ** 0.65).astype(int).tolist()


def ffmpeg(data: bytes, output: list[str]) -> bytes:
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-nostdin", "-hide_banner", "-loglevel", "error",
           "-f", "f32le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:0", *output, "pipe:1"]
    result = subprocess.run(cmd, input=data, capture_output=True, timeout=90, check=True,
                            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not result.stdout:
        raise RuntimeError("Bộ chuyển đổi không trả về âm thanh.")
    return result.stdout


def as_mp3(path: Path):
    audio, _ = sf.read(path, dtype="float32")
    return ffmpeg(audio.tobytes(), ["-codec:a", "libmp3lame", "-b:a", "192k", "-f", "mp3"])


class Synthesizer:
    def __init__(self):
        self.model = None
        self.reference = None

    def forget(self):
        self.reference = None

    def unload(self):
        # Keep only the small speaker features for the next read with this voice.
        if self.model is not None:
            self.model.close()
            self.model = None
            gc.collect()

    def render(self, text: str, path: Path, speed: float, denoise: bool, update: Callable):
        update("Đang chuẩn bị mô hình", 0, 0)
        if self.model is None:
            from vieneu import Vieneu
            self.model = Vieneu(mode="v3turbo", backend="onnx", device="cpu", precision="fp32")
        from vieneu_utils.phonemize_text import normalize_to_chunks_v3_with_gaps
        from vieneu_utils.core_utils import gaps_to_silence, join_audio_chunks

        chunks, gaps = normalize_to_chunks_v3_with_gaps(text, max_chars=215)
        if not chunks:
            raise InputError("Không tìm thấy từ có thể đọc. Hãy kiểm tra lại nội dung.")
        if len(chunks) > 120 or sum(map(len, chunks)) > 15000:
            raise InputError("Có quá nhiều đoạn hoặc số cần đọc. Hãy chia nội dung thành hai phần.")
        fingerprint = (path, path.stat().st_mtime_ns, denoise)
        if self.reference is None or self.reference[0] != fingerprint:
            update("Đang phân tích giọng mẫu", 0, len(chunks))
            samples, sr = sf.read(path, dtype="float32")
            self.reference = (fingerprint, analyze_voice(self.model.engine, samples, sr, denoise))
        parts = []
        for i, chunk in enumerate(chunks):
            update(f"Đang đọc đoạn {i+1}/{len(chunks)}", i, len(chunks))
            wav = self.model.infer(chunk, voice=self.reference[1])
            if wav.size < 2400 or not np.isfinite(wav).all() or np.max(np.abs(wav)) < 0.002:
                raise InputError(f"Chưa đọc được đoạn {i+1}. Hãy kiểm tra dấu câu và thử lại.")
            parts.append(wav)
        update("Đang ghép âm thanh", len(chunks), len(chunks))
        audio = join_audio_chunks(parts, RATE, silence_ps=gaps_to_silence(gaps))
        if speed != 1:
            data = ffmpeg(audio.astype("<f4", copy=False).tobytes(),
                          ["-af", f"atempo={speed:.2f}", "-f", "f32le"])
            audio = np.frombuffer(data, dtype="<f4")
        peak = float(np.abs(audio).max())
        return audio * min(3.0, 0.94 / max(peak, 1e-6))
