"""Optional browser smoke test. Uses Chrome, Playwright and the isolated test server."""
import sys
import tempfile
from pathlib import Path

import numpy as np
import requests
import soundfile as sf
from playwright.sync_api import expect, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from speech import RATE

URL = "http://127.0.0.1:18765/"


def fixture(folder):
    from vieneu import Vieneu
    model = Vieneu(backend="onnx", device="cpu")
    try:
        sample = model.infer(
            "Xin chào, hôm nay mình muốn kể cho bạn nghe một câu chuyện nhỏ về nơi mình đang sống.",
            voice="Hải Đăng",
        )[:6 * RATE]
    finally:
        model.close()
    source = folder / "Thử micro.wav"
    sf.write(source, np.resize(sample, 30 * RATE), RATE)
    sf.write(folder / "Dài.wav", np.pad(sample, (10 * RATE, 3 * RATE)), RATE)
    return source


def check(page, folder):
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(URL, wait_until="networkidle")

    def el(name):
        return page.locator("#" + name)

    def click(name):
        el(name).click(timeout=5000)

    for width in [320, 390, 550, 750, 1024, 1366]:
        page.set_viewport_size({"width": width, "height": 844})
        assert page.evaluate("document.body.scrollWidth") == width
    with page.expect_file_chooser() as chooser:
        click("upload")
    chooser.value.set_files(folder / "Dài.wav")
    expect(el("review")).to_be_visible()
    assert 9 < float(el("start").input_value()) < 11
    assert 3 <= float(el("length").input_value()) <= 6.4
    click("take")
    expect(el("text")).to_be_focused()
    el("text").fill("Xin chào, chúc bạn một ngày mới nhiều niềm vui!")
    el("text").press("Control+Enter")
    expect(el("output")).to_be_visible(timeout=45000)
    click("play")
    expect(el("play")).to_have_attribute("aria-label", "Tạm dừng bản đọc")
    expect(el("seek")).not_to_have_value("0")
    for fmt in ("mp3", "wav"):
        el("format").select_option(fmt)
        with page.expect_download() as download:
            click("download")
        target = folder / ("test." + fmt)
        download.value.save_as(target)
        assert sf.info(target).duration > 1

    page.reload(wait_until="networkidle")
    expect(el("savedVoice")).to_be_visible()
    click("changeVoice")
    click("recordMore")
    click("take")
    expect(el("take")).to_have_text("Dừng thu")
    expect(el("review")).to_be_visible(timeout=36000)
    assert 28 <= float(el("length").input_value()) <= 30
    click("take")
    expect(el("savedName")).to_have_text("Giọng của tôi 2")
    click("changeVoice")
    el("voiceChoice").select_option(label="Giọng của tôi")
    expect(el("savedName")).to_have_text("Giọng của tôi")
    click("historyButton")
    page.locator(".entryOpen").click()
    expect(el("history")).not_to_be_visible()
    click("historyButton")
    page.locator(".entry .danger").click()
    click("accept")
    expect(el("historyButton")).not_to_be_visible()
    for count in (1, 0):
        click("changeVoice")
        click("deleteVoice")
        click("accept")
        expect(el("voiceChoice").locator("option")).to_have_count(count)
    expect(el("newVoice")).to_be_visible()
    assert not errors, errors


if __name__ == "__main__":
    state = requests.get(URL + "api/studio", timeout=5, allow_redirects=False).json()
    assert not state["voices"] and not state["entries"] and not state["job"], "Use an empty test profile"
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
        folder = Path(tmp)
        source = fixture(folder)
        browser = playwright.chromium.launch(channel="chrome", headless=True, args=[
            "--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
            "--use-file-for-fake-audio-capture=" + str(source), "--mute-audio",
        ])
        try:
            check(browser.new_page(locale="vi-VN"), folder)
        finally:
            browser.close()
    print("UI integration OK")
