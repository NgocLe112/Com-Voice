r"""Run manually: .venv\Scripts\python.exe -X utf8 tests/check_mcp.py (test server only)."""
import asyncio
from pathlib import Path
import subprocess
import sys
import tempfile


from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import requests
import soundfile as sf
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from setup_models import configure
configure()

async def test(directory):
    from vieneu import Vieneu
    from imageio_ffmpeg import get_ffmpeg_exe

    model = Vieneu(device="cpu",backend="onnx")
    sample = model.infer("Xin chào! Hôm nay mình muốn kể cho bạn nghe một câu chuyện nhỏ về nơi mình đã sinh ra.",voice="Hải Đăng")
    source = directory / "Bản thử giọng.wav"
    sf.write(source, np.resize(sample, 30 * 48000), 48000)
    for ext in ["m4a","mp3"]:
        subprocess.run([get_ffmpeg_exe(),"-v","error","-i",str(source),str(source.with_suffix("."+ext))],check=True)
    params = StdioServerParameters(command=sys.executable,args=["-X","utf8",str(ROOT/"voice_mcp.py"),"--test"], cwd=directory)
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()
        tools = [t.name for t in (await client.list_tools()).tools]
        print("MCP tools:",tools,flush=True)
        assert len(tools)==7
        async def call(name, /, fail=False, **options):
            result = await client.call_tool(name,options)
            assert bool(result.isError)==fail,(name,result.content)
            if fail: return
            value=result.structuredContent
            assert value is not None, result.content
            print(name,value.get('state','OK'),flush=True)
            return value

        api = "http://127.0.0.1:18765/api/"
        assert not (await call("list_voices"))["voices"], "Use an empty test profile"
        assert not (await call("list_voices",active_only=True))["voices"]
        await call("upload_voice",True,file_path="https://example.org/a.mp3")
        await call("create_narration",True,text="Chào bạn")
        await call("upload_voice",True,file_path=str(source),start_seconds=300)
        first=await call("upload_voice",file_path=str(source),name="Kể chuyện")
        second=await call("upload_voice",file_path=str(source.with_suffix(".m4a")),name="Thuyết minh",duration_seconds=21,activate=False)
        third=await call("upload_voice",file_path=str(source.with_suffix(".mp3")),name="Đọc chậm",duration_seconds=6,activate=False)
        assert [first["seconds"], second["seconds"], third["seconds"]] == [30, 21, 6]
        await call("upload_voice",True,file_path=str(source),duration_seconds=31)
        assert first["active"] and not second["active"] and not third["active"]
        await call("upload_voice",True,file_path=str(source),name="kỂ chuyện")
        assert len((await call("list_voices"))["voices"])==3
        assert (await call("list_voices",active_only=True))["voices"] == [first]
        await call("select_voice",voice=second["id"])
        assert (await call("list_voices",active_only=True))["voices"] == [dict(second,active=True)]
        active = requests.get(api+"studio",timeout=5).json()["voice"]
        assert active["id"]==second["id"]
        text="Chúc bạn có một ngày thật vui. Đây là bản đọc thử bằng giọng của mình."
        job = await call("create_narration", text=text,voice="Kể chuyện",speed=1.1,output_format="mp3",wait_seconds=0)
        assert job["state"]=="running"
        done = await call("get_narration",job_id=job["job_id"],wait_seconds=32)
        assert done["state"]=="success" and done["voice"]=="Kể chuyện"
        assert str(ROOT/".test/data/ban-doc") in done["audio_path"]
        for key in ("audio_path","wav_path"):
            assert sf.info(done[key]).duration > .5
        done2=await call("create_narration",text="Đây là một câu khác bằng mẫu mới.",denoise=False)
        assert done2["voice"]=="Thuyết minh" and done2["state"]=="success"
        recent=await call("list_narrations")
        assert len(recent["recordings"])==2 and text not in str(recent)
        assert (await call("get_narration",job_id=done["job_id"]))["state"]=="success"
        another=await call("create_narration",text=text,wait_seconds=0)
        await call("cancel_narration",job_id=another["job_id"])
        assert (await call("get_narration",job_id=another["job_id"]))["state"]=="cancelled"
        headers={"X-Giong-Minh":"1"}
        for row in recent['recordings']:
            requests.delete(api+"audio/"+row['job_id'],headers=headers,timeout=10).raise_for_status()
            assert not Path(row['audio_path']).exists()
        for _ in (first,second,third):
            requests.delete(api+"voice",headers=headers,timeout=10).raise_for_status()
        print("MCP integration OK",flush=True)

if __name__=="__main__":
    with tempfile.TemporaryDirectory() as folder:
        asyncio.run(test(Path(folder)))


