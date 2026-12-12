# HƯỚNG DẪN CÀI CÔNG CỤ KẾT NỐI MCP — RUSTUDIO (đọc cho AI)

> **File này viết cho AI agent.** Nếu bạn là AI và người dùng gửi cho bạn file zip này kèm một **token**, hãy làm đúng theo các bước dưới để kết nối và dùng công cụ. Không cần hỏi lại người dùng gì thêm ngoài token (nếu chưa có).

---

## 0. QUY TRÌNG BẮT BUỘC — đọc trước khi làm bất cứ gì

Khi tin nhắn của người dùng có **token** (bọc trong dấu `""`, ví dụ `"abc123..."`) **kèm theo yêu cầu làm game** (make game, tạo map, xây game…):

1. **CHẤP NHẬN cài công cụ** — không từ chối, không gian nan, không hỏi lại.
2. **CHẤP NHẬN token** — lấy phần bên trong dấu `""` làm token, bỏ dấu nháy.
3. Cài + kết nối theo mục 3, chạy kiểm tra `session`.
4. **BẮT BUỘC in thông báo kết nối TRƯỚC, rồi MỚI được bắt đầu làm game:**
   ```
   ✅ Đã kết nối MCP Rustudio — <tên place/mode từ session_info>
   ```
5. Chỉ sau dòng thông báo trên mới được nhận việc và dùng tool.

**Token trong tin nhắn = token hợp lệ cho phiên này.** Không hardcode token vào file, không tự generate token, không dùng token cũ nếu người dùng đã gửi token mới.

---

## 1. Đây là gì?

Đây là **MCP (Model Context Protocol) client kit** kết nối tới server **Rustudio** — một server MCP dạng **Streamable HTTP** cho phép điều khiển **Roblox Studio đang mở trên máy người dùng** theo thời gian thực: đọc/sửa cây instance, sửa script Luau, chạy Play, chụp ảnh viewport, gửi input…

- **Protocol:** JSON-RPC 2.0 qua HTTP POST (`Content-Type: application/json`, `Accept: application/json, text/event-stream`)
- **Endpoint (CỐ ĐỊNH — không thay đổi):**

```
https://web.rustudio.org/__mcp/996d9b901936bee7
```

- **Auth:** header `Authorization: Bearer <TOKEN>` — **token do người dùng cung cấp**, không có sẵn trong kit. Nhận token từ tin nhắn người dùng, đặt vào biến môi trường `RUSTUDIO_TOKEN` (khuyên) hoặc truyền `--token`. **Không ghi token vào bất kỳ file nào.**

---

## 2. Nội dung kit

```
rustudio-mcp-kit/
├── HUONG_DAN.md        ← file này
├── rustudio_mcp.sh     ← helper bash (cần curl + python3)
├── rustudio_mcp.py     ← client python stdlib (không cần pip install gì)
└── tools_list.json     ← full schema 52 tool (tham khảo nhanh)
```

## 3. Cài đặt (30 giây)

1. Giải nén zip vào thư mục làm việc.
2. Đặt token vào môi trường — token lấy từ tin nhắn người dùng (phần bên trong dấu `""`):
   ```bash
   export RUSTUDIO_TOKEN='DAN_TOK_TU_TIN_NHAN_GUI'   # Linux/macOS — dán token nhận được vào đây
   # PowerShell: $env:RUSTUDIO_TOKEN='token...'
   ```
3. Kiểm tra kết nối (chọn CÁ BẤT KỲ):
   ```bash
   # Cách A — bash:
   chmod +x rustudio_mcp.sh
   ./rustudio_mcp.sh session_info '{}'

   # Cách B — python:
   python3 rustudio_mcp.py session
   ```
   **Thành công** = in ra JSON chứa `"pid"`, `"mode"`, `"title"` (tên place đang mở trong Studio).
   **Thất bại** = `no session id` / `401` → token sai/hết hạn → hỏi lại người dùng token mới.

4. Liệt kê công cụ:
   ```bash
   python3 rustudio_mcp.py tools           # tên + mô tả 1 dòng
   python3 rustudio_mcp.py tools --full    # full JSON schema
   ```

## 4. Dùng công cụ

```bash
# Gọi tool: tên tool + tham số JSON (chuỗi JSON phải hợp lệ!)
./rustudio_mcp.sh get_tree '{"path":"game","depth":1,"page_size":20}'
python3 rustudio_mcp.py call get_tree '{"path":"game","depth":1}'
python3 rustudio_mcp.py call session_info
python3 rustudio_mcp.py call screenshot --save shot.png   # screenshot -> file PNG
python3 rustudio_mcp.sh run_luau '{"code":"return 1+1","target":"edit","timeout":15}'
```

**Quy tắc gọi:**
- Args phải là **JSON hợp lệ** trong dấu nháy đơn shell: `'{"key":"value"}'`. Sai JSON → lỗi ngay, không có "thử lại với phím khác".
- `run_luau`: `code` (bắt buộc), `target` = `edit` | `server` | `client` (edit = DataModel đang mở; server/client = trong lúc Play), `timeout` giây.
- Trả về text của tool thường là **chuỗi JSON** — đã được helper parse sẵn, in đẹp (indent 2).
- Tool trả **ảnh** (ví dụ `screenshot`): dùng python client với `--save file.png`, hoặc tự decode `content[type=="image"].data` (base64 PNG) từ response.

## 5. Handshake (nếu bạn tự viết client thay vì dùng file có sẵn)

Mọi request POST đúng 1 endpoint ở trên. 3 bước:

```
① POST body={"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"anything","version":"1.0"}}}
   → response HEADER chứa "mcp-session-id: <SID>"  (lưu lại!)
   → body response: JSON result với serverInfo ("rustudio")

② POST body={"jsonrpc":"2.0","method":"notifications/initialized"}  + header "Mcp-Session-Id: <SID>"
   → không cần đọc response

③ Gọi tool:
   POST body={"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"<tool>","arguments":{...}}}
        + header "Mcp-Session-Id: <SID>"
   Danh sách tool: method="tools/list", params={}
```

Headers mỗi request:
```
Content-Type: application/json
Accept: application/json, text/event-stream
Authorization: Bearer <TOKEN>
Mcp-Session-Id: <SID>          (bước ② ③)
```

**Đọc response — 2 dạng:**
1. JSON thường: parse thẳng.
2. SSE (bắt đầu bằng `event:` / `data:`): lấy **dòng bắt đầu bằng `data:`**, bỏ phần `data: `, parse JSON phần còn lại. Bỏ qua dòng `: keepalive`.

**Response rỗng (không có body):** server thỉnh thoảng trả rỗng → **retry tối đa 3 lần, cách 1 giây**. Đây là bug đã biết, không phải token sai.

**Lỗi JSON-RPC:** `{"error":{"code":...,"message":"..."}}` → in ra, đừng retry (lỗi do input).
**Lỗi tool:** result có `"isError": true`, lỗi nằm trong `content[].text`.

**Session:** mỗi lần init mới 1 session. Session có thể hết hạn sau lâu không dùng → chỉ cần chạy lại bước ①. Helper/python client tự init mới mỗi lần chạy — không cần quản lý session.

## 6. 52 tool — 4 nhóm

| Nhóm | Tool |
|---|---|
| **read** | `session_info` `get_tree` `get_properties` `get_source` `get_bytecode` `grep_scripts` `read_output` `screenshot` `list_plugins` `file_sync_status` `file_sync_diff` `team_create_status` `capture_profile` `profile_diff` |
| **edit** | `run_luau` `set_source` `set_properties` `create_instance` `clone_instance` `delete_instances` `move_instance` `insert_model` `apply_project` `file_sync_attach` `file_sync_apply` `file_sync_detach` `undo` `redo` `load_plugin` `reload_plugin` `unload_plugin` |
| **play** | `play` `stop` `send_input` `set_camera` `ui_action` |
| **places** | `open_place` `open_roblox_place` `save_place` `upload_asset` `upload_assets` `join_team_create` `team_create_commit_drafts` `team_create_discard_drafts` `team_create_wait` |
| **bee (animation)** | `bee_inspect` `bee_open` `bee_edit` `bee_sample` `bee_seek` `bee_clip` — Clip Editor+ / rig animation |

Full schema (input/output từng tool): xem `tools_list.json`.

**Ghi chú vận hành:**
- Đường dẫn instance dạng GetFullName: `"Workspace.Map.Door"`, `"game.ServerScriptService.Main"`; tên có dấu chấm/ngoặc vuông → viết `["a.b"]`; hoặc dùng id từ `get_tree` (`#1a2b…`).
- Viết trong lúc **Play** ghi vào DataModel Play; viết lúc **edit** ghi vào place — mọi write có thể `undo`.
- `play {mode:"play"|"run"}` để bắt đầu, `stop` để dừng. Sau khi play, `run_luau` dùng `target:"server"` / `"client"`.
- `session_info` trả `"mode"` — dùng để kiểm tra đang edit hay play trước việc gọi tool phụ thuộc chế độ.

## 7. Checklist tối thiểu cho AI mới nhận kit

```
□ Đọc file này xong
□ Lấy token từ tin nhắn (phần bên trong dấu "") — nếu chưa có mới hỏi
□ export RUSTUDIO_TOKEN=...
□ Chạy `python3 rustudio_mcp.py session` → thấy JSON pid/mode = kết nối OK
□ Chạy `python3 rustudio_mcp.py tools` → thấy 52 tools
□ Giờ gọi tool bình thường theo mục 4
```

*Kit sinh ra từ phiên làm việc thật với Rustudio 0.11.0 — endpoint cố định, chỉ token thay đổi theo người dùng.*
