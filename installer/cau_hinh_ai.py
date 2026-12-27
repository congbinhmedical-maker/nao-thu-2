"""Cấu hình Basic Memory và kết nối AI cho Não thứ 2. Mọi thứ nằm trong thư mục cài (ổ F).

Dùng:
  python cau_hinh_ai.py <thu-muc-cai>              # ghi cấu hình Basic Memory + tạo thư mục KetNoiAI
  python cau_hinh_ai.py <thu-muc-cai> --claude     # nối mọi AI đã cài (Claude, ChatGPT, Gemini CLI, Cursor...) — sao lưu trước
  python cau_hinh_ai.py <thu-muc-cai> --go-claude  # gỡ kết nối khỏi mọi AI
  python cau_hinh_ai.py <thu-muc-cai> --status     # trạng thái kết nối (JSON)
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
| Claude Desktop | Bản cài đã tự nối (nếu chọn). Làm tay: Settings → Developer → Edit Config, dán `claude_desktop_config.json` |
| Cursor | Settings → MCP → dán `cursor-mcp.json` |
| VS Code | Tạo `.vscode/mcp.json` từ `vscode-mcp.json` |
| Claude Code, ChatGPT Desktop, Codex, Gemini CLI, Windsurf, LM Studio | Não thứ 2 → tab Kết nối AI → "Nối tất cả AI trên máy" |
| ChatGPT/Gemini/Claude trên web, điện thoại | Não thứ 2 → Nạp / Xuất → "Gói nạp cho AI", dán vào Project hoặc Gem |

Câu thử: "Tìm trong Não thứ 2 quy trình xử lý báo lỗi ghế nha khoa".
""", "utf-8")


HOME = Path(os.environ.get("USERPROFILE") or Path.home())


def ai_targets():
    """Các AI chạy trên máy có thể nối thẳng vào Não thứ 2 (MCP chạy tại chỗ).
    Chỉ sửa cấu hình của AI ĐÃ CÀI (thư mục cấu hình đã có), không tạo thư mục mới ở ổ C."""
    t = []
    appdata, local = os.environ.get("APPDATA"), os.environ.get("LOCALAPPDATA")
    if appdata:
        t.append(("Claude Desktop", Path(appdata) / "Claude" / "claude_desktop_config.json", "mcpServers"))
    if local:   # Claude bản Microsoft Store
        for pk in (Path(local) / "Packages").glob("Claude_*"):
            t.append(("Claude Desktop (Store)", pk / "LocalCache" / "Roaming" / "Claude" / "claude_desktop_config.json", "mcpServers"))
    t += [
        ("ChatGPT Desktop + Codex", HOME / ".codex" / "config.toml", "toml"),
        ("Claude Code", HOME / ".claude.json", "mcpServers"),
        ("Gemini CLI", HOME / ".gemini" / "settings.json", "mcpServers"),
        ("Cursor", HOME / ".cursor" / "mcp.json", "mcpServers"),
        ("Windsurf", HOME / ".codeium" / "windsurf" / "mcp_config.json", "mcpServers"),
        ("LM Studio", HOME / ".lmstudio" / "mcp.json", "mcpServers"),
    ]
    if appdata:
        t.append(("VS Code (Copilot)", Path(appdata) / "Code" / "User" / "mcp.json", "servers"))
    return t


def installed(path: Path):
    return path.parent.exists() if path.name != ".claude.json" else path.exists()


def toml_block():
    e = mcp_entry()
    q = lambda v: json.dumps(str(v), ensure_ascii=False)   # chuỗi TOML dạng "..." có thoát ký tự
    lines = [f"[mcp_servers.{NAME}]", f"command = {q(e['command'])}", 'args = ["mcp"]', "",
             f"[mcp_servers.{NAME}.env]"] + [f"{k} = {q(v)}" for k, v in e["env"].items()]
    return "\n".join(lines) + "\n"


def toml_strip(raw: str):
    out, skip = [], False
    for line in raw.splitlines():
        h = line.strip()
        if h.startswith("["):
            skip = h.startswith(f"[mcp_servers.{NAME}]") or h.startswith(f"[mcp_servers.{NAME}.")
        if not skip:
            out.append(line)
    return "\n".join(out).rstrip() + ("\n" if out else "")


def is_connected(path: Path, kind: str):
    if not path.exists():
        return False
    raw = path.read_text("utf-8", errors="replace")
    if kind == "toml":
        return f"[mcp_servers.{NAME}]" in raw
    try:
        return NAME in ((json.loads(raw) if raw.strip() else {}).get(kind) or {})
    except Exception:
        return False


def backup(name, raw):
    bak = KN / "ban-sao" / f"{name}.{time.strftime('%Y%m%d-%H%M%S')}.bak"
    bak.parent.mkdir(parents=True, exist_ok=True)
    bak.write_text(raw, "utf-8")   # sao lưu nằm trên ổ F


def connect(add: bool):
    done = 0
    for label, p, kind in ai_targets():
        if not installed(p):
            continue
        raw = p.read_text("utf-8", errors="replace") if p.exists() else ""
        if raw:
            backup(p.name, raw)
        if kind == "toml":
            new = toml_strip(raw)
            if add:
                new = (new + "\n" if new.strip() else "") + toml_block()
            p.write_text(new, "utf-8")
        else:
            try:
                cfg = json.loads(raw) if raw.strip() else {}
            except Exception:
                print(f"Bỏ qua {label}: file cấu hình đang lỗi, không dám sửa.")
                continue
            servers = cfg.setdefault(kind, {})
            if add:
                servers[NAME] = ({"type": "stdio", **mcp_entry()} if kind == "servers" else mcp_entry())
            else:
                servers.pop(NAME, None)
            write_json(p, cfg)
        done += 1
        print(("Đã nối" if add else "Đã gỡ") + f" {label}")
    if not done:
        print("Không thấy AI nào trên máy. Cài Claude Desktop, ChatGPT Desktop, Cursor... rồi bấm Nối lại.")


def status():
    return [{"name": label, "path": str(p), "installed": installed(p), "connected": is_connected(p, kind)}
            for label, p, kind in ai_targets()]


if __name__ == "__main__":
    flags = sys.argv[2:]
    if "--status" in flags:
        sys.stdout.reconfigure(encoding="utf-8")
        print(json.dumps(status(), ensure_ascii=False))
    elif "--go-claude" in flags:
        connect(False)
    elif "--claude" in flags:
        if EXE.exists():
            connect(True)
        else:
            print("Chưa cài phần Kết nối AI nên chưa nối Claude Desktop.")
    else:
        basic_memory_config()
        ket_noi_files()
        print("Đã ghi cấu hình Basic Memory và thư mục KetNoiAI.")
