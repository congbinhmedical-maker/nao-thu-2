"""Cấu hình Basic Memory và kết nối AI cho Não thứ 2. Mọi thứ nằm trong thư mục cài (ổ F).

Dùng:
  python cau_hinh_ai.py <thu-muc-cai>              # ghi cấu hình Basic Memory + tạo thư mục KetNoiAI
  python cau_hinh_ai.py <thu-muc-cai> --claude     # thêm kết nối vào Claude Desktop (sao lưu trước)
  python cau_hinh_ai.py <thu-muc-cai> --go-claude  # gỡ kết nối khỏi Claude Desktop
"""
import json, os, sys, time
from pathlib import Path

GOC = Path(sys.argv[1]).resolve()
HT = GOC / "HeThong"
BM_DIR = HT / "basic-memory"
DATA = GOC / "DuLieu"
KN = GOC / "KetNoiAI"
EXE = HT / "moi-truong" / "Scripts" / "basic-memory.exe"
MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"   # Việt, Anh, Trung, Hàn, Nhật... 50+ ngôn ngữ
NAME = "nao-thu-2"


def mcp_entry():
    return {
        "command": str(EXE),
        "args": ["mcp"],
        "env": {
            "BASIC_MEMORY_CONFIG_DIR": str(BM_DIR),
            "HF_HUB_OFFLINE": "1",
            "HF_HOME": str(HT / "hf"),
            "TEMP": str(HT / "tam"),
            "TMP": str(HT / "tam"),
            "PYTHONUTF8": "1",
        },
    }


def write_json(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")


def basic_memory_config():
    """Chỉ 1 dự án trỏ vào F:\\NaoThu2\\DuLieu. Không để Basic Memory tự tạo thư mục ở ổ C."""
    p = BM_DIR / "config.json"
    try:
        cfg = json.loads(p.read_text("utf-8"))
    except Exception:
        cfg = {}
    projects = {k: v for k, v in (cfg.get("projects") or {}).items()
                if k != "main" and str((v or {}).get("path", "")).upper().startswith(str(GOC.drive).upper())}
    projects[NAME] = {"path": str(DATA), "mode": "local"}
    cfg.update({
        "projects": projects,
        "default_project": NAME,
        "semantic_embedding_model": MODEL,
        "auto_update": False,
        "cloud_promo_opt_out": True,
    })
    write_json(p, cfg)
    (HT / "tam").mkdir(parents=True, exist_ok=True)


def ket_noi_files():
    entry = mcp_entry()
    write_json(KN / "claude_desktop_config.json", {"mcpServers": {NAME: entry}})
    write_json(KN / "cursor-mcp.json", {"mcpServers": {NAME: entry}})
    write_json(KN / "vscode-mcp.json", {"servers": {NAME: {"type": "stdio", **entry}}})
    (KN / "HUONG-DAN-KET-NOI.md").write_text(f"""# Kết nối AI vào Não thứ 2

Máy chủ MCP: `{EXE}` (đối số: `mcp`)

| AI | Cách nối |
|---|---|
| Claude Desktop | Bản cài đã tự thêm (nếu chọn). Làm tay: Settings → Developer → Edit Config, dán `claude_desktop_config.json` |
| Cursor | Settings → MCP → dán `cursor-mcp.json` |
| VS Code | Tạo `.vscode/mcp.json` từ `vscode-mcp.json` |
| Claude Code | `claude mcp add {NAME} -- "{EXE}" mcp` (thêm các biến env như trong file json) |
| ChatGPT, Gemini, AI khác | Mở Não thứ 2 → Nạp / Xuất → "Gói nạp cho AI", dán vào Project hoặc Gem |

Câu thử: "Tìm trong Não thứ 2 quy trình xử lý báo lỗi ghế nha khoa".
""", "utf-8")


def claude_paths():
    out = []
    appdata = os.environ.get("APPDATA")
    if appdata:
        out.append(Path(appdata) / "Claude" / "claude_desktop_config.json")
    local = os.environ.get("LOCALAPPDATA")
    if local:   # bản Claude cài từ Microsoft Store
        for pk in (Path(local) / "Packages").glob("Claude_*"):
            out.append(pk / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json")
    return out


def claude(add: bool):
    done = 0
    for p in claude_paths():
        if not p.parent.exists():
            continue   # chưa cài Claude Desktop ở vị trí này
        cfg = {}
        if p.exists():
            raw = p.read_text("utf-8")
            try:
                cfg = json.loads(raw) if raw.strip() else {}
            except Exception:
                print(f"Bỏ qua {p}: file cấu hình đang lỗi, không dám sửa.")
                continue
            bak = KN / "ban-sao" / f"claude_desktop_config.{time.strftime('%Y%m%d-%H%M%S')}.json"
            bak.parent.mkdir(parents=True, exist_ok=True)
            bak.write_text(raw, "utf-8")   # sao lưu nằm trên ổ F
        servers = cfg.setdefault("mcpServers", {})
        if add:
            servers[NAME] = mcp_entry()
        else:
            servers.pop(NAME, None)
        write_json(p, cfg)
        done += 1
        print(("Đã kết nối" if add else "Đã gỡ") + f" Claude Desktop: {p}")
    if not done:
        print("Không thấy Claude Desktop. Cài Claude Desktop xong, dán file KetNoiAI\\claude_desktop_config.json là được.")


if __name__ == "__main__":
    flags = sys.argv[2:]
    if "--go-claude" in flags:
        claude(False)
    elif "--claude" in flags:
        if EXE.exists():
            claude(True)
        else:
            print("Chưa cài phần Kết nối AI nên chưa nối Claude Desktop.")
    else:
        basic_memory_config()
        ket_noi_files()
        print("Đã ghi cấu hình Basic Memory và thư mục KetNoiAI.")
