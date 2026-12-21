"""Open a single user session on loopback, with no hosted services."""
import argparse
import json
import socket
import threading
import time
import urllib.request
import webbrowser

import uvicorn

from setup_models import ROOT, ready
from studio import PORT, create_app


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--background", action="store_true", help="Serve MCP clients until idle")
    parser.add_argument("--test", action="store_true", help="Keep test recordings separate")
    args = parser.parse_args()
    if not ready():
        raise SystemExit("Chưa có mô hình. Hãy mở Mo Ung Dung.cmd để cài đặt.")
    port = 18765 if args.test else PORT
    url = f"http://127.0.0.1:{port}/"
    with socket.socket() as probe:
        probe.settimeout(0.25)
        if probe.connect_ex(("127.0.0.1", port)) == 0:
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(url + "api/status", timeout=3) as response:
                    if json.load(response).get("app") != "giong-minh":
                        raise ValueError()
            except Exception:
                raise SystemExit(f"Cổng {port} đang được chương trình khác sử dụng.")
            if not args.no_browser and not args.background:
                webbrowser.open(url)
            return

    app = create_app(ROOT / (".test/data" if args.test else "data"), port)
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, access_log=False,
                                           proxy_headers=False, log_level="warning"))

    def on_start():
        while not server.started:
            time.sleep(0.1)
        print(f"Giọng Mình đang chạy tại {url}", flush=True)
        if not args.no_browser and not args.background:
            print("Giữ cửa sổ này mở khi sử dụng. Đóng cửa sổ để tắt ứng dụng.")
            webbrowser.open(url)
        # Browser tabs send a local keep-alive. Never interrupt a running render.
        studio = app.state.studio
        while not server.should_exit:
            time.sleep(5)
            studio.release_if_idle()
            if not args.no_browser and not studio.busy() and time.monotonic() - studio.last_visit > 300:
                server.should_exit = True

    threading.Thread(target=on_start, daemon=True).start()
    server.run()


if __name__ == "__main__":
    main()
