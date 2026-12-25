# Com Voice

**Giọng Mình** chuyển văn bản tiếng Việt thành MP3 hoặc WAV bằng giọng bạn thu trực tiếp hoặc tải lên. Chọn mẫu dài 3–30 giây. Chỉ dùng giọng của bạn hoặc giọng bạn được phép sử dụng.

## Giọng kể COM

[Tải mẫu Giọng kể COM](https://raw.githubusercontent.com/NgocLe112/Com-Voice/main/giong-minh-web/dist/giong-ke-com.wav) · WAV 30 giây · 48 kHz · 2,88 MB

Chủ giọng đã đồng ý chia sẻ công khai mẫu này để mọi người tạo lời đọc tiếng Việt bằng Com Voice. Trên Windows hoặc web, chọn **Tải giọng lên**, mở tệp `giong-ke-com.wav` rồi chọn **Dùng giọng này**. Nếu đã có giọng khác, mở **Đổi mẫu** trước.

Mẫu có sẵn trong [giong-minh-web/dist](./giong-minh-web/dist). Với Claude hoặc Codex đã kết nối MCP, bạn có thể yêu cầu như sau.

> Dùng giong_minh kiểm tra danh sách giọng. Nếu chưa có “Giọng kể COM”, hãy thêm tệp giong-minh-web/dist/giong-ke-com.wav trong thư mục Com-Voice bằng đường dẫn tuyệt đối, đặt tên “Giọng kể COM”. Dùng giọng đó để đọc đoạn văn của tôi.

Chỉ mẫu này được chia sẻ. Các bản thu riêng và lịch sử đọc của mỗi người vẫn nằm trong thư viện của họ.

## Chạy trên Windows

1. Cài [uv](https://docs.astral.sh/uv/) hoặc Python 3.13 (64 bit). Tải mã nguồn về và giải nén. Nếu định cài tiện ích MCPB, đặt dự án tại `%USERPROFILE%\Desktop\App tạo voice từ giọng của tôi` để tệp `Mo Ung Dung.cmd` nằm ngay trong thư mục này.
2. Nhấp đúp **Mo Ung Dung.cmd**. Lần mở đầu cần Internet để cài thư viện và tải mô hình. Sau đó bạn có thể dùng ngoại tuyến.
3. Mở [phòng thu trên máy](http://127.0.0.1:8765/), chọn **Tải giọng lên** hoặc **Thu âm**, nghe lại rồi bấm **Dùng giọng này**.

## Kết nối Claude và Codex

- **Claude Desktop** có thể cài [giong_minh-1.1.0.mcpb](./giong_minh-1.1.0.mcpb) sau khi chạy bản Windows ở đường dẫn trên. Gói này sử dụng ứng dụng đã cài trên máy.
- **Codex, Claude Code và Claude Desktop** có thể dùng trình cài cấu hình nếu bạn đặt thư mục ở vị trí khác. Chạy các lệnh dưới đây từ thư mục dự án trong PowerShell. Lệnh đầu cho xem trước thay đổi. Lệnh thứ hai sao lưu rồi ghi cấu hình. Tránh cài hai lần cho cùng một ứng dụng.

```powershell
.\.venv\Scripts\python.exe -X utf8 install_mcp.py
.\.venv\Scripts\python.exe -X utf8 install_mcp.py --apply
```

Khởi động lại ứng dụng AI và thử yêu cầu “Dùng giong_minh liệt kê các giọng đã lưu”.

### Dùng giọng mặc định trong Claude và Codex

Trên cùng máy Windows, các ứng dụng kết nối với cùng phòng thu sẽ dùng chung giọng đang chọn. Sau khi bấm **Dùng giọng này**, bạn có thể yêu cầu ngay trong phiên hiện tại.

> Dùng giong_minh đọc đoạn sau bằng giọng mặc định hiện tại của tôi. Xuất MP3.

Khi gọi `create_narration`, bỏ qua tham số `voice`. Công cụ lấy giọng đang chọn ở mỗi lần tạo. Nếu truyền tên hoặc mã cũ, công cụ sẽ dùng đúng giọng đó cho lần đọc này. Để kiểm tra riêng giọng mặc định, gọi `list_voices` với `{"active_only": true}`.

Đổi mẫu giọng không cần cài lại MCPB. Mẫu giọng nằm trong thư mục `data/` trên máy và được loại khỏi Git. Trên máy khác, hãy thêm bản thu qua phòng thu của máy đó.

## Chạy bản web

Từ thư mục dự án, chạy lệnh sau bằng Python rồi mở [bản web trên máy](http://127.0.0.1:8080/).

```shell
python -m http.server 8080 --bind 127.0.0.1 --directory giong-minh-web/dist
```

Để triển khai lên máy chủ HTTPS, chỉ cần phục vụ thư mục [giong-minh-web/dist](./giong-minh-web/dist). Mỗi trình duyệt lưu mẫu và lịch sử riêng. Bản web không tự đồng bộ với Windows. MCP dùng bản Windows.

Bản web xử lý âm thanh trên thiết bị, dùng [VieNeu Nano](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Nano) 24 kHz, tối đa 2.000 ký tự mỗi lần. Lần tạo đầu nên dùng Wi-Fi vì trình duyệt cần tải khoảng 377 MB mô hình. Chọn **Lưu trữ trên thiết bị** để xóa bộ nhớ đệm mô hình nếu cần. Tải các bản muốn giữ về máy trước khi xóa dữ liệu của trang. Chất giọng có thể khác bản Windows dùng VieNeu Turbo 48 kHz.

## Tạo bản đọc trên Windows

**Nếu đã có giọng mẫu**, nhập văn bản rồi bấm **Tạo giọng đọc** hoặc **Ctrl + Enter**. Bấm phát để nghe, chọn MP3 hoặc WAV rồi bấm **Tải xuống**.

## Thêm giọng lần đầu

1. Chọn **Tải giọng lên** để mở tệp có sẵn, hoặc **Thu âm** → **Bắt đầu thu** và cho phép dùng micro. Nói tự nhiên trong 20–30 giây ở nơi yên tĩnh. Bạn có thể dừng sớm. Micro tự dừng sau 30 giây.
2. Nghe lại rồi chọn **Dùng giọng này**. Với tệp dài, ứng dụng gợi ý đoạn ít khoảng lặng, tối đa 30 giây. Bạn có thể chỉnh điểm bắt đầu và độ dài trước khi lưu. Độ dài tối thiểu là 3 giây.
3. Dán tối đa 5.000 ký tự tiếng Việt rồi bấm **Tạo giọng đọc**. Lần đầu nên thử một câu ngắn. Nếu giọng chưa giống, hãy thử mẫu rõ tiếng hơn, chỉ có bạn nói và không lẫn nhạc.

Ứng dụng nhớ mẫu đã chọn. Mở **Đổi mẫu** để thu lại, thêm tệp hoặc chọn mẫu khác. Mở **Bản đã tạo** để nghe lại, tải hoặc xóa từng bản đọc.

## Để giọng đọc giống bạn hơn

Cả hai bản dùng toàn bộ mẫu đã chọn, tối đa 30 giây, để nhận diện âm sắc. Ứng dụng chọn một đoạn nói liền mạch trong mẫu để lấy nhịp và ngữ điệu, tối đa 8 giây trên Windows và 5 giây trên web.

Mẫu ngắn đã lưu vẫn dùng được. Muốn có thêm dữ liệu, vào **Đổi mẫu** và tải lại tệp gốc hoặc thu một đoạn mới. Giữ khoảng cách đến micro ổn định, chỉ để một người nói, tránh nhạc nền và tiếng vang. Nên nói theo đúng cách bạn muốn bản đọc thể hiện. Tạo cùng một câu với cả hai mẫu để so sánh. Mẫu dài hơn có thể giúp nhận diện âm sắc nhưng không đảm bảo giống hơn ở mọi câu.

Tệp giọng mẫu có thể là WAV, MP3, M4A, FLAC hoặc OGG tùy trình duyệt, tối đa 25 MB và 10 phút. Chỉ sử dụng giọng của mình hoặc giọng đã được chủ sở hữu cho phép.

## Hoạt động trên máy

Ứng dụng tự giải phóng mô hình sau khoảng một phút không tạo bản đọc. Lần đọc tiếp theo có thể mất thêm vài giây để nạp lại. Khi đóng hết các thẻ, ứng dụng tự dừng sau khoảng 5 phút không hoạt động và đợi bản đang tạo hoàn tất.

<details>
<summary>Dùng với Codex và Claude qua MCP</summary>

Cầu nối MCP có tên `giong_minh`. Cấu hình được cài cho người dùng Windows hiện tại. Sau lần cài đầu, khởi động lại [Codex](https://learn.chatgpt.com/docs/extend/mcp?surface=codex-app) và thoát hẳn rồi mở lại [Claude Desktop](https://modelcontextprotocol.io/docs/develop/connect-local-servers). Với [Claude Code](https://code.claude.com/docs/en/mcp), mở phiên mới và dùng `/mcp` để kiểm tra. Phòng thu tự khởi động khi trợ lý gọi công cụ, kể cả khi bạn chưa mở trang web.

**Một số câu có thể dùng ngay**

- “Dùng giong_minh liệt kê các giọng đã lưu và cho tôi biết giọng đang chọn.”
- “Dùng giong_minh thêm giọng của tôi từ tệp `D:\Thu am\giong-toi.m4a`, lấy 25 giây từ giây thứ 2, đặt tên Thuyết minh.” Hãy thay đường dẫn minh họa bằng tệp có thật trên máy này.
- “Dùng giong_minh đọc câu ‘Chào mọi người, hôm nay mình sẽ giới thiệu một ý tưởng mới.’ bằng giọng Thuyết minh ở tốc độ 1,05×. Xuất MP3 và cho tôi đường dẫn.”
- “Dùng giong_minh tìm ba bản đọc gần nhất để tôi chọn tệp đưa vào CapCut.”

MCP nhận đường dẫn tuyệt đối đến tệp trên máy Windows đang chạy ứng dụng. Nếu bản thu nằm trên điện thoại, hãy chép tệp về máy trước. Khi dùng trợ lý, nội dung bạn nhập trong cuộc trò chuyện, tên giọng và đường dẫn trả về có thể được dịch vụ trợ lý xử lý. Cầu nối không gửi dữ liệu âm thanh vào cuộc trò chuyện. Để giữ cả kịch bản ngoài cuộc trò chuyện, hãy nhập trực tiếp trong phòng thu.

| Công cụ | Cách dùng |
|---|---|
| `list_voices` | Xem tên, mã và thời lượng. Đặt `active_only=true` để chỉ xem giọng mặc định. Danh sách rỗng nếu chưa có mẫu. |
| `upload_voice` | Truyền `file_path`, `name`, `start_seconds` và `duration_seconds` từ 3 đến 30. Mặc định lấy tối đa 30 giây từ vị trí chỉ định. Đặt `activate=false` để giữ giọng mặc định hiện tại. |
| `select_voice` | Chọn giọng mặc định theo tên hoặc mã. |
| `create_narration` | Nhập `text`, có thể chọn `voice`, `output_format` là `wav` hoặc `mp3`, `speed` từ 0,75 đến 1,5 và `denoise`. Chọn giọng ở bước này chỉ áp dụng cho bản đọc đó. |
| `get_narration` | Khi trạng thái còn là `running`, tra lại cùng `job_id` đến khi hoàn tất. Dùng `audio_path` để lấy tệp đã tạo. |
| `list_narrations` | Xem các tệp gần đây, tối đa 50 bản. |
| `cancel_narration` | Dừng bản đang tạo theo `job_id` sau đoạn hiện tại. |

</details>

<details>
<summary>Nơi lưu tệp và cách khắc phục sự cố</summary>

Ứng dụng chỉ lắng nghe trên máy này tại `127.0.0.1:8765`. Văn bản và âm thanh được xử lý tại chỗ. Không cần tài khoản hay khóa API.

- `data/giong` chứa các giọng đã lưu và danh sách tên. Ứng dụng vẫn nhận `data/giong-mau.wav` từ phiên bản đầu. Nút thùng rác trong **Đổi mẫu** xóa mẫu đang chọn và giữ nguyên tệp nguồn.
- `data/ban-doc` chứa bản WAV, nội dung, thiết lập của lịch sử và bản MP3 khi yêu cầu định dạng này qua MCP. Xóa giọng mẫu vẫn giữ các bản đọc cũ. Muốn xóa bản đọc, dùng thùng rác trong **Bản đã tạo**. Các tệp đã tải xuống là bản sao riêng.
- Tệp lưu dưới dạng thông thường. Người có quyền đọc thư mục có thể mở chúng. Khi chia sẻ mã nguồn, hãy bỏ qua thư mục `data`.
- Nếu micro không hoạt động, mở phòng thu bằng Chrome hoặc Edge và kiểm tra quyền micro của địa chỉ này. Bạn cũng có thể chọn tệp đã thu sẵn.
- Cấu hình MCP dùng đường dẫn tuyệt đối. Nếu di chuyển thư mục, hãy mở lại bằng **Mo Ung Dung.cmd** và cập nhật đường dẫn trong cấu hình MCP. Khi thiếu thư viện hoặc mô hình, bộ khởi động cần Internet để tải lại. Sau khi đã cài đủ, ứng dụng chạy ngoại tuyến.

</details>

<details>
<summary>Thông tin kỹ thuật và kiểm thử</summary>

Bản đã thử dùng Python 3.13, FastAPI, ONNX Runtime trên CPU và [VieNeu-TTS v3 Turbo](https://github.com/pnnbao97/VieNeu-TTS/blob/main/README.vi.md) của Phạm Nguyễn Ngọc Bảo. Tệp cài dùng các phiên bản cố định trong `requirements.txt` và hai bản mô hình đã chọn trong `setup_models.py`.

- [VieNeu-TTS-v3-Turbo](https://huggingface.co/pnnbao-ump/VieNeu-TTS-v3-Turbo) và [MOSS-Audio-Tokenizer-Nano-ONNX](https://huggingface.co/OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX) nằm trong `.models`.
- FFmpeg đi kèm `imageio-ffmpeg` để chỉnh tốc độ và xuất MP3. Phông Be Vietnam Pro được lưu trong `web/fonts` kèm giấy phép.
- Chạy `.venv\Scripts\python.exe -m unittest discover -s tests -v` từ thư mục dự án để kiểm tra bằng giọng thử tổng hợp trong thư mục tạm. Bài kiểm tra không cần micro cá nhân.
- Dùng `.venv\Scripts\python.exe -X utf8 install_mcp.py` để xem trước cấu hình. Thêm `--apply` để sao lưu và thêm các mục còn thiếu. Trình cài không thay cấu hình trùng tên đang trỏ sang ứng dụng khác.
- Chạy `.venv\Scripts\python.exe -X utf8 tests\check_install.py` để kiểm tra các cấu hình bằng giao thức MCP qua stdio. Bài thử `tests\check_mcp.py` dùng thư mục riêng `.test/data` và cổng 18765 để kiểm tra cả bảy công cụ bằng giọng tổng hợp.
- Để kiểm tra giao diện, chạy `launch.py --test --no-browser` với dữ liệu thử trống rồi chạy `tests\check_ui.py` ở cửa sổ khác. Bài thử dùng Chrome với micro mô phỏng và cần thêm Playwright trong môi trường kiểm thử. Ứng dụng thường ngày không cần Playwright.

</details>
