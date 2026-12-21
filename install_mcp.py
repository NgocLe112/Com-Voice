"""Install the local stdio server for Codex and Claude without replacing other entries."""
import argparse
import datetime
import json
import os
from pathlib import Path
import tempfile
import tomllib

ROOT = Path(__file__).resolve().parent
PYTHON = ROOT / ".venv" / "Scripts" / "python.exe"
SERVER = ROOT / "voice_mcp.py"
NAME = "giong_minh"
ENTRY = {"command":str(PYTHON), "args":["-X", "utf8", "-B", str(SERVER)]}
CODEX = {**ENTRY, "startup_timeout_sec":30, "tool_timeout_sec":90}
HOME = Path.home()
DESKTOP = Path(os.environ["APPDATA"]) / "Claude" / "claude_desktop_config.json"
PACKAGED = (Path(os.environ["LOCALAPPDATA"]) / "Packages" / "Claude_pzs8sxrjxfjjc" /
            "LocalCache/Roaming/Claude/claude_desktop_config.json")


def targets():
    yield "Codex", Path(os.environ.get("CODEX_HOME", HOME/".codex"))/"config.toml"
    yield "Claude Desktop", DESKTOP
    if PACKAGED.is_file() and (not DESKTOP.is_file() or not DESKTOP.samefile(PACKAGED)):
        yield "Claude Desktop (MSIX)", PACKAGED
    if os.environ.get("CLAUDE_CONFIG_DIR"):
        yield "Claude Code", Path(os.environ["CLAUDE_CONFIG_DIR"])/".claude.json"
    else:
        yield "Claude Code", HOME/".claude.json"


def insert_json(text, key, value):
    """Insert one member without rewriting any existing JSON bytes."""
    decoder = json.JSONDecoder()
    container = text.index("{") + 1
    pos = container
    while True:
        while text[pos] in " \r\n\t,":
            pos += 1
        if text[pos] == "}":
            name = key
            break
        prop, pos = decoder.raw_decode(text, pos)
        pos = text.index(":", pos) + 1
        while text[pos].isspace():
            pos += 1
        if prop == key:
            container = pos + 1
            name, value = NAME, value[NAME]
            break
        _, pos = decoder.raw_decode(text, pos)
    separator = "" if text[container:].lstrip().startswith("}") else ","
    entry = json.dumps({name:value}, ensure_ascii=False, indent=2)[1:-2]
    if name == NAME:
        entry = entry.replace("\n","\n  ")
    if "\r\n" in text:
        entry = entry.replace("\n","\r\n")
    return text[:container] + entry + separator + text[container:]


def patch(path, raw):
    codex = path.suffix == ".toml"
    parse = tomllib.loads if codex else json.loads
    initial = raw.decode("utf-8-sig") if raw else ("" if codex else "{}\n")
    obj = parse(initial)
    section = "mcp_servers" if codex else "mcpServers"
    wanted = CODEX if codex else ENTRY
    mapping = obj.setdefault(section,{})
    if NAME in mapping:
        found = mapping[NAME]
        if found.get("command") == str(PYTHON) and found.get("args") == ENTRY["args"]:
            return raw
        raise RuntimeError(f"{path} already has a different {NAME} server. No changes made.")
    if codex:
        nl = "\r\n" if "\r\n" in initial else "\n"
        block = nl.join(f"{k} = {json.dumps(v,ensure_ascii=False)}" for k,v in CODEX.items())
        text = initial + nl + f"[mcp_servers.{NAME}]" + nl + block + nl
    else:
        text = insert_json(initial, section, {NAME:ENTRY})
    mapping[NAME] = wanted
    if parse(text) != obj:
        raise RuntimeError(f"Validation failed for {path}")
    return (b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + text.encode("utf-8")


def install(apply):
    if not PYTHON.is_file() or not SERVER.is_file():
        raise SystemExit("Run Mo Ung Dung.cmd first")
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    changes = []
    for label, path in targets():
        if path.is_symlink():
            raise RuntimeError(f"{label} uses a linked config. Inspect its destination first.")
        before = path.read_bytes() if path.exists() else b""
        after = patch(path,before)
        print(label, "unchanged" if after == before else "add", NAME)
        if before != after:
            changes.append((path, before, after))
    if not apply:
        return
    for path, before, after in changes:
        path.parent.mkdir(parents=True, exist_ok=True)
        if before:
            with path.with_name(path.name+".bak-giong-minh-"+stamp).open("xb") as backup:
                backup.write(before)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
            temp.write(after)
        staged = Path(temp.name)
        try:
            current = path.read_bytes() if path.exists() else b""
            if current != before:
                raise RuntimeError(f"{path} changed during installation. Please run again.")
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
        if path.read_bytes() != after:
            raise RuntimeError(f"Could not verify {path}")
    print("Verified",len(changes),"configuration updates. Backup suffix:",stamp)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    install(parser.parse_args().apply)
