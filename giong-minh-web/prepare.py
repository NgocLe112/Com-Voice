"""Rebuild the static model index and Vietnamese pronunciation table from public files.
Run in the source folder with a local copy of VieNeu-TTS-v3-Nano as the first argument.
No microphone input, saved voices, or narration content is used here.
"""
import hashlib
import json
import sys
import unicodedata
from pathlib import Path

import numpy as np
from sea_g2p import G2P

revision = "58743fbdfbc6675cfdbe7b6f6d75489660cb16d9"
folder = Path(sys.argv[1])
out = Path(__file__).parent / "dist"
graphs = "speaker_encoder codec_encoder reference_encoder text_encoder duration_predictor vector_estimator codec_decoder".split()
cfg = json.loads((folder / "config.json").read_text(encoding="utf-8"))
cfg["source"] = "https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Nano/resolve/" + revision + "/"
cfg["graphs"] = {}
for name in graphs:
    path = folder / (name + ".onnx")
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    cfg["graphs"][name] = {"size": path.stat().st_size, "sha256": digest}
constants = np.load(folder / "constants.npz")
joined = np.concatenate([constants["null_spk"].ravel(), constants["null_style"].ravel()])
joined.astype("<f4").tofile(out / "conditioning.bin")
for key in ["latent_mean", "latent_std", "latent_scale"]:
    cfg[key] = constants[key].tolist()
(out / "model.json").write_text(json.dumps(cfg, ensure_ascii=False), encoding="utf-8")

# Enumerate Vietnamese syllables, including both spellings of hoà/hòa, thúy/thuý, etc.
onsets = [""] + "b c ch d đ g gh gi h k kh l m n ng ngh nh p ph q qu r s t th tr v x".split()
vowels = "a ă â e ê i o ô ơ u ư y ai ao au ay âu ây eo êu ia iê iu oa oă oe oi ôi ơi oo ôô ua uă uâ uê ui uô uơ uy ưa ưi ươ ưu ya yê iêu oai oao oay oeo uây uôi uya uyê uyu ươi ươu yêu uai uay uao oong".split()
words = set()
for v in vowels:
    for tail in ["", "c", "ch", "m", "n", "ng", "nh", "p", "t"]:
        if tail and v in "ai ao au ay âu ây eo êu iu oi ôi ơi ui ưi ưu ya iêu oai oao oay oeo uây uôi uya uyu ươi ươu yêu uai uay uao".split():
            continue
        for onset in onsets:
            for tone in ("\u0301\u0323" if tail in ("c", "ch", "p", "t") else "0\u0300\u0301\u0303\u0309\u0323"):
                for k in range(1, len(v) + 1):
                    word = onset + v[:k] + tone.replace("0", "") + v[k:] + tail
                    words.add(unicodedata.normalize("NFC", word))
g = G2P()
table = {}
vocab = set(cfg["vocab"])
candidates = sorted(words)
for start in range(0, len(candidates), 4096):
    batch = candidates[start:start + 4096]
    for w, p in zip(batch, g.convert(batch)):
        if p and " " not in p and (p.count("ˈ") + p.count("ˌ")) <= 1 and set(p) <= vocab:
            table[w] = p
extra = """a b c d đ e f g h i j k l m n o p q r s t u v w x y z
hello welcome internet website web google youtube facebook tiktok instagram zalo
online offline design video review studio audio voice test code iphone android
app zoom email marketing view villa decor concept apartment coffee music happy
new year samsung laptop computer microsoft apple spa resort style capcut revit
sketchup model autocad cinema shop team office file data facebook nice hi like
wifi windows home chatgpt codex claude pro premium openai software podcast
ai ô ơi ừ ờ ừm hử à ạ ừm nhé vâng""".split()
table.update(zip(extra, g.convert(extra)))
(out / "vi.json").write_text(json.dumps(table, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
print(f"{len(table)} pronunciations, {sum(i['size'] for i in cfg['graphs'].values())} bytes of ONNX data")
