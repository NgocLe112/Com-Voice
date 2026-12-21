"""Start the installed Windows bridge with the same voices as the desktop app."""
from pathlib import Path
import runpy
import sys


def main():
    # The extension is launched by the application's own .venv interpreter.
    root = Path(sys.prefix).parent
    bridge = root / "voice_mcp.py"
    if not bridge.is_file():
        raise SystemExit("Không tìm thấy Giọng Mình. Hãy kiểm tra thư mục cài đặt trên Desktop.")
    sys.path.insert(0, str(root))
    runpy.run_path(str(bridge), run_name="__main__")


if __name__ == "__main__":
    main()
