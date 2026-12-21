"""Fetch only the pinned ONNX files needed by the offline application."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HUB = ROOT / ".models" / "hub"

MODELS = {
    "pnnbao-ump/VieNeu-TTS-v3-Turbo": (
        "b5daee790bf7f94da74232259b4d8388dd2b80a7",
        [
            "config.json", "denoiser.onnx", "speaker_encoder.onnx", "LICENSE", "NOTICE",
            "onnx_update/config.json", "onnx_update/tokenizer.json",
            "onnx_update/vieneu_acoustic_cached.onnx", "onnx_update/vieneu_backbone_shared.data",
            "onnx_update/vieneu_decode_step.onnx", "onnx_update/vieneu_prefill.onnx",
            "onnx_update/vieneu_v3_heads.npz",
        ],
    ),
    "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX": (
        "ceff0d0749bfb3fa2d61149794ec6feef0d1e1ae",
        [
            "codec_browser_onnx_meta.json", "moss_audio_tokenizer_decode_full.onnx",
            "moss_audio_tokenizer_decode_shared.data", "moss_audio_tokenizer_decode_step.onnx",
            "moss_audio_tokenizer_encode.data", "moss_audio_tokenizer_encode.onnx",
        ],
    ),
}


def configure(*, online=False):
    os.environ.update(
        HF_HOME=str(HUB.parent), HF_HUB_CACHE=str(HUB), HF_HUB_OFFLINE="0" if online else "1",
        HF_HUB_DISABLE_TELEMETRY="1", HF_HUB_DISABLE_IMPLICIT_TOKEN="1",
        HF_HUB_DISABLE_SYMLINKS_WARNING="1", HF_HUB_DOWNLOAD_TIMEOUT="90",
        GRADIO_ANALYTICS_ENABLED="False", DO_NOT_TRACK="1",
        OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
    )


def model_dir(repo):
    return HUB / ("models--" + repo.replace("/", "--"))


def ready():
    for repo, (revision, files) in MODELS.items():
        dest = model_dir(repo)
        ref = dest / "refs/main"
        if not ref.is_file() or ref.read_text().strip() != revision:
            return False
        if not all((dest / "snapshots" / revision / filename).is_file() for filename in files):
            return False
    return True


def install():
    configure(online=True)
    from huggingface_hub import snapshot_download

    for repo, (revision, files) in MODELS.items():
        print(f"Đang tải {repo} ...", flush=True)
        folder = Path(snapshot_download(repo, revision=revision, allow_patterns=files,
                                       cache_dir=HUB, max_workers=3, token=False))
        for filename in files:
            if not (folder / filename).is_file():
                raise RuntimeError(f"Thiếu tệp {filename}")
        # The SDK resolves the default branch inside its dedicated offline cache.
        ref = model_dir(repo) / "refs/main"
        ref.parent.mkdir(parents=True, exist_ok=True)
        ref.write_text(revision, encoding="ascii")
    print("Đã cài xong mô hình giọng nói.")


if __name__ == "__main__" and not ready():
    install()
