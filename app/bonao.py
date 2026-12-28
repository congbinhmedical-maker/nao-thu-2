#!/usr/bin/env python3
"""Não thứ 2 — máy chủ cục bộ.

Lưu mỗi ghi chú thành 1 file Markdown trong thư mục anh chọn (ổ cứng bất kỳ),
mở giao diện bộ não 3D tại http://localhost:8765, xuất toàn bộ ra 1 file .zip.
Chỉ dùng thư viện chuẩn của Python 3.9+. Không gửi dữ liệu ra ngoài.

Chạy:  python bonao.py                 (lần đầu sẽ hỏi thư mục lưu)
       python bonao.py --root D:\\BoNao  (chỉ định thư mục)
       python bonao.py --port 8800
"""
import argparse, io, json, os, re, shutil, subprocess, sys, threading, time, unicodedata, webbrowser, zipfile
from pathlib import PureWindowsPath
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

APP_DIR = Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"
TEMPLATE_DIR = APP_DIR / "mau-thu-muc"
CONFIG_FILE = APP_DIR / "config.json"   # nằm cạnh phần mềm (trên ổ F)
DRIVE = os.environ.get("BONAO_DRIVE", "F:").upper()   # chỉ được lưu trên ổ này
INBOX = "0-Hop-thu"
SKILL_DIR = "3-Tham-khao/Skill-AI"
DNA_DIR = "3-Tham-khao/DNA"
TRASH = "4-Luu-tru/_Da-xoa"
CONVERT_EXT = (".docx", ".pdf", ".pptx", ".xlsx", ".xls", ".html", ".htm", ".csv", ".epub", ".msg", ".xml", ".ipynb")
KNOWN = ["title", "type", "tags", "nguon", "cap-nhat", "due", "ivl"]
LOCK = threading.Lock()


# ---------------- cấu hình ----------------
def load_config():
    try:
        return json.loads(CONFIG_FILE.read_text("utf-8"))
    except Exception:
        return {}


def save_config(cfg):
    CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), "utf-8")


BASE_NAME = "NaoThu2"   # mọi thứ gom trong 1 thư mục: F:\\NaoThu2


def default_root():
    # Phần mềm cài ở F:\\NaoThu2\\PhanMem -> dữ liệu ở F:\\NaoThu2\\DuLieu
    if APP_DIR.name.lower() == "phanmem":
        return str(APP_DIR.parent / "DuLieu")
    if os.name == "nt":
        return DRIVE + "\\" + BASE_NAME + "\\DuLieu"
    return str(Path.home() / BASE_NAME / "DuLieu")


def check_root(root, nt=None):
    """Chỉ cho phép thư mục nằm trên ổ DRIVE (áp dụng trên Windows)."""
    nt = (os.name == "nt") if nt is None else nt
    if not nt:
        return
    drive = PureWindowsPath(str(root)).drive.upper()
    if drive != DRIVE:
        raise ValueError(f"Chỉ được lưu trên ổ {DRIVE}. Ví dụ: {DRIVE}\\NaoThu2\\DuLieu")
    if not Path(DRIVE + "\\").exists():
        raise ValueError(f"Không thấy ổ {DRIVE}. Hãy mở hoặc cắm ổ {DRIVE} rồi chạy lại.")


def export_dir(root: Path) -> Path:
    """File xuất nằm cạnh dữ liệu, cùng thư mục gốc: F:\\NaoThu2\\Xuat."""
    if root.name.lower() == "dulieu":
        return root.parent / "Xuat"
    return root.parent / (root.name + "-Xuat")


def prepare_root(root: Path):
    """Tạo thư mục; nếu trống thì chép mẫu PARA vào."""
    root.mkdir(parents=True, exist_ok=True)
    if not any(p for p in root.iterdir() if not p.name.startswith(".")) and TEMPLATE_DIR.exists():
        shutil.copytree(TEMPLATE_DIR, root, dirs_exist_ok=True)
    (root / INBOX).mkdir(exist_ok=True)


# ---------------- chuyển đổi sang Markdown (MarkItDown) ----------------
def converter():
    """Tìm công cụ markitdown: bản cài để ở F:\\NaoThu2\\HeThong\\moi-truong."""
    for c in (APP_DIR.parent / "HeThong" / "moi-truong" / "Scripts" / "markitdown.exe",
              APP_DIR.parent / "HeThong" / "moi-truong" / "bin" / "markitdown"):
        if c.exists():
            return str(c)
    return shutil.which("markitdown")


def convert_to_md(root: Path, name: str, data: bytes) -> str:
    exe = converter()
    if not exe:
        raise ValueError("Chưa có bộ chuyển đổi (cài lại phần 'Kết nối AI')")
    tmp = root / "_tam"          # thư mục tạm nằm ngay trong dữ liệu, không dùng ổ C
    tmp.mkdir(exist_ok=True)
    f = tmp / f"{int(time.time()*1000)}{Path(name).suffix.lower()}"
    f.write_bytes(data)
    try:
        env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", TEMP=str(tmp), TMP=str(tmp))
        r = subprocess.run([exe, str(f)], capture_output=True, timeout=300, env=env,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            raise ValueError(r.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or "lỗi chuyển đổi")
        return r.stdout.decode("utf-8", "replace")
    finally:
        f.unlink(missing_ok=True)


# ---------------- frontmatter ----------------
def _scalar(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
        v = v[1:-1]
    return v


def parse_note(text):
    meta, body = {}, text
    if text.startswith("---"):
        m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
        if m:
            body = text[m.end():]
            key = None
            for line in m.group(1).splitlines():
                if re.match(r"^\s*-\s+", line) and key:
                    meta.setdefault(key, [])
                    if isinstance(meta[key], list):
                        meta[key].append(_scalar(re.sub(r"^\s*-\s+", "", line)))
                    continue
                km = re.match(r"^([A-Za-z0-9_\-]+):\s*(.*)$", line)
                if not km:
                    continue
                key, val = km.group(1), km.group(2)
                if val.startswith("[") and val.endswith("]"):
                    meta[key] = [_scalar(x) for x in val[1:-1].split(",") if x.strip()]
                elif val == "":
                    meta[key] = []
                else:
                    meta[key] = _scalar(val)
    return meta, body.lstrip("\n")


def _yaml_val(v):
    if isinstance(v, list):
        return "[" + ", ".join(str(x) for x in v) + "]"
    s = str(v)
    if s == "" or re.search(r"[:#\[\]{}]|^[\s'\"-]", s):
        return '"' + s.replace('"', '\\"') + '"'
    return s


def dump_note(meta, body):
    keys = [k for k in KNOWN if k in meta] + [k for k in meta if k not in KNOWN]
    lines = [f"{k}: {_yaml_val(meta[k])}" for k in keys if meta[k] not in (None, "") or k == "tags"]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + body.strip() + "\n"


# ---------------- tiện ích ----------------
def slug(s):
    s = unicodedata.normalize("NFD", s.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-")
    return (s[:80] or "ghi-chu").rstrip("-")


def plain_text(md: str) -> str:
    """Bỏ chú thích, ảnh, ký hiệu Markdown: còn lại chữ thật."""
    t = re.sub(r"<!--.*?-->", " ", md, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"[#*_`>|\-]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def type_of_folder(folder: str) -> str:
    f = folder.lower()
    for key, t in (("bai-hoc", "bai-hoc"), ("quy-trinh", "quy-trinh"), ("prompt", "prompt"), ("y-tuong", "y-tuong"),
                   ("skill", "skill"), ("dna", "dna")):
        if key in f:
            return t
    return "kien-thuc"


def folder_of_type(t) -> str:
    return {"bai-hoc": "3-Tham-khao/Bai-hoc", "quy-trinh": "3-Tham-khao/Quy-trinh-SOP", "prompt": "3-Tham-khao/Prompt-AI",
            "y-tuong": "3-Tham-khao/Y-tuong", "kien-thuc": "3-Tham-khao/Kien-thuc", "dna": DNA_DIR,
            "skill": SKILL_DIR}.get(str(t or "").replace("_", "-"), INBOX)


class Store:
    def __init__(self, root):
        self.root = Path(root).resolve()

    def safe(self, rel):
        p = (self.root / rel).resolve()
        if p != self.root and self.root not in p.parents:
            raise ValueError("Đường dẫn không hợp lệ")
        return p

    def md_files(self):
        for p in self.root.rglob("*.md"):
            rel = p.relative_to(self.root)
            if any(part.startswith((".", "_")) for part in rel.parts):
                continue
            # trong 1 skill chỉ hiện SKILL.md; file kèm theo (tài liệu, script) là một phần của skill
            if p.name != "SKILL.md" and SKILL_DIR in rel.as_posix() and any(
                    (q / "SKILL.md").exists() for q in p.parents if q == self.root or self.root in q.parents):
                continue
            yield p, rel

    @staticmethod
    def guess_type(rel, meta):
        t = str(meta.get("type") or "").replace("_", "-")
        if rel.name == "SKILL.md" or SKILL_DIR in rel.as_posix():
            return "skill"
        if t:
            return t
        if DNA_DIR in rel.as_posix():
            return "dna"
        return "kien-thuc"

    def to_json(self, p, rel):
        text = p.read_text("utf-8", errors="replace")
        meta, body = parse_note(text)
        tags = meta.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
        st = p.stat()
        return {
            "id": rel.as_posix(),
            "folder": rel.parent.as_posix() if rel.parent.as_posix() != "." else "",
            "title": str(meta.get("title") or meta.get("name") or (p.parent.name if p.name == "SKILL.md" else p.stem)),
            "type": self.guess_type(rel, meta),
            "raw": p.name == "SKILL.md",
            "desc": str(meta.get("description") or ""),
            "tags": [str(t).lstrip("#") for t in tags],
            "source": str(meta.get("nguon") or ""),
            "due": str(meta.get("due") or ""),
            "ivl": int(meta.get("ivl") or 1) if str(meta.get("ivl") or "1").isdigit() else 1,
            "body": body,
            "updated": datetime.fromtimestamp(st.st_mtime).isoformat(timespec="seconds"),
        }

    def list(self):
        out = [self.to_json(p, rel) for p, rel in self.md_files()]
        out.sort(key=lambda n: n["updated"], reverse=True)
        return out

    def folders(self):
        fs = []
        for p in sorted(self.root.rglob("*")):
            if p.is_dir():
                rel = p.relative_to(self.root)
                if not any(x.startswith(".") or x.startswith("_") for x in rel.parts):
                    fs.append(rel.as_posix())
        return fs

    def unique(self, folder, name):
        base = self.safe(folder) / f"{name}.md"
        i = 2
        while base.exists():
            base = self.safe(folder) / f"{name}-{i}.md"
            i += 1
        return base

    def save(self, d):
        title = (d.get("title") or "").strip()
        if not title:
            raise ValueError("Thiếu tiêu đề")
        folder = (d.get("folder") or INBOX).strip("/")
        self.safe(folder).mkdir(parents=True, exist_ok=True)
        meta, old = {}, None
        if d.get("id"):
            old = self.safe(d["id"])
            if old.exists():
                text = old.read_text("utf-8", errors="replace")
                meta, _ = parse_note(text)
                if old.name == "SKILL.md":
                    # Giữ nguyên phần đầu của skill để AI vẫn nạp được, chỉ thay nội dung
                    m = re.match(r"^---\s*\n.*?\n---\s*\n", text, re.S)
                    head = m.group(0) if m else ""
                    old.write_text(head.rstrip("\n") + "\n\n" + d.get("body", "").strip() + "\n", "utf-8")
                    return self.to_json(old, old.relative_to(self.root))
        meta.update({
            "title": title,
            "type": d.get("type") or "kien-thuc",
            "tags": [str(t).strip().lstrip("#") for t in d.get("tags", []) if str(t).strip()],
            "nguon": d.get("source", ""),
            "cap-nhat": date.today().isoformat(),
        })
        if d.get("due"):
            meta["due"] = d["due"]
        if d.get("ivl"):
            meta["ivl"] = int(d["ivl"])
        if old and old.exists() and old.parent == self.safe(folder):
            target = old
        else:
            target = self.unique(folder, slug(title))
        target.write_text(dump_note(meta, d.get("body", "")), "utf-8")
        if old and old.exists() and old != target:
            old.unlink()
        return self.to_json(target, target.relative_to(self.root))

    def delete(self, rel):
        p = self.safe(rel)
        if not p.exists():
            return
        trash = self.safe(TRASH)
        trash.mkdir(parents=True, exist_ok=True)
        if p.name == "SKILL.md":
            p = p.parent   # xóa skill = chuyển cả thư mục skill vào thùng rác
        dest = trash / p.name
        if dest.exists():
            dest = trash / f"{p.stem}-{int(time.time())}{p.suffix}"
        shutil.move(str(p), str(dest))

    def import_files(self, files, target=""):
        import base64
        have = {n["title"].strip().lower() for n in self.list()}
        added = skipped = 0
        target = (target or "").strip("/")
        # 1) Skill: thư mục có SKILL.md -> chép nguyên vẹn vào 3-Tham-khao/Skill-AI/<tên skill>/
        roots = set()
        for f in files:
            pth = str(f.get("path") or f.get("name") or "").replace("\\", "/")
            if pth.split("/")[-1] == "SKILL.md":
                roots.add(pth.rsplit("/", 1)[0] if "/" in pth else "")
        rest = []
        for f in files:
            pth = str(f.get("path") or f.get("name") or "").replace("\\", "/")
            root = max((r for r in roots if r == "" or pth.startswith(r + "/")), key=len, default=None)
            if root is None:
                rest.append(f)
                continue
            skill_name = slug(root.split("/")[-1]) if root else "skill-" + date.today().isoformat()
            relp = pth[len(root) + 1:] if root else pth.split("/")[-1]
            dest = self.safe(f"{SKILL_DIR}/{skill_name}/{relp}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            if f.get("b64") is not None:
                dest.write_bytes(base64.b64decode(f["b64"]))
            else:
                dest.write_text(str(f.get("content", "")), "utf-8")
            if relp == "SKILL.md":
                added += 1
        files = rest
        # 2) Word, PDF, Excel, PowerPoint, web... -> Markdown để mọi AI đọc được; giữ bản gốc
        errors = []
        conv = []
        for f in files:
            name = str(f.get("name", ""))
            if not name.lower().endswith(CONVERT_EXT):
                conv.append(f)
                continue
            data = base64.b64decode(f["b64"]) if f.get("b64") is not None else str(f.get("content", "")).encode()
            try:
                md = convert_to_md(self.root, name, data).strip()
            except Exception as e:
                errors.append(f"{name}: {e}")
                skipped += 1
                continue
            keep = self.safe(f"_Tep-goc/{date.today().isoformat()}/{name}")
            keep.parent.mkdir(parents=True, exist_ok=True)
            keep.write_bytes(data)
            title = Path(name).stem
            if title.lower() in have:
                skipped += 1
                continue
            folder = target or INBOX
            ntype = "dna" if (folder.startswith(DNA_DIR) or ("dna" in name.lower() and folder == INBOX)) else type_of_folder(folder)
            if ntype == "dna" and folder == INBOX:
                folder = DNA_DIR
            tags = [Path(name).suffix.lstrip(".").lower()]
            if len(plain_text(md)) < 40:   # slide/PDF toàn hình ảnh: chưa có chữ
                tags.append("can-doc-anh")
                errors.append(f"{name}: chủ yếu là hình ảnh nên chưa đọc được chữ. Kéo file này vào Claude Desktop và nói: "
                              f"\"Đọc file này, viết thành bài học và lưu vào Não thứ 2\".")
            self.save({"title": title, "type": ntype, "tags": tags,
                       "source": f"Tệp gốc: _Tep-goc/{date.today().isoformat()}/{name}",
                       "body": md or "(Tệp không có chữ để chuyển đổi)", "folder": folder})
            have.add(title.lower()); added += 1
        files = conv
        # 3) Còn lại: ghi chú thường, DNA...
        for f in files:
            if f.get("content") is None and f.get("b64") is not None:
                try:
                    f["content"] = base64.b64decode(f["b64"]).decode("utf-8")
                except Exception:
                    skipped += 1
                    continue
            if not str(f.get("name", "")).lower().endswith((".md", ".markdown", ".txt", ".json")):
                skipped += 1
                continue
            name, content = str(f.get("name", "")), str(f.get("content", ""))
            if name.lower().endswith(".json"):
                try:
                    data = json.loads(content)
                    notes = data if isinstance(data, list) else data.get("notes", [])
                except Exception:
                    continue
                for n in notes:
                    t = str(n.get("title", "")).strip()
                    if not t or t.lower() in have:
                        skipped += 1
                        continue
                    self.save({"title": t, "type": n.get("type"), "tags": n.get("tags") or [],
                               "source": n.get("source", ""), "body": n.get("body", ""),
                               "folder": n.get("folder") or target or folder_of_type(n.get("type"))})
                    have.add(t.lower()); added += 1
                continue
            meta, body = parse_note(content)
            title = str(meta.get("title") or "")
            if not title:
                h = re.search(r"^#\s+(.+)$", body, re.M)
                title = h.group(1).strip() if h else Path(name).stem
                if h and body.lstrip().startswith(h.group(0)):
                    body = body.lstrip()[len(h.group(0)):].lstrip("\n")
            if title.lower() in have:
                skipped += 1
                continue
            tags = meta.get("tags", [])
            folder = target or INBOX
            ntype = meta.get("type") or ("dna" if folder.startswith(DNA_DIR) or "dna" in name.lower() and folder == INBOX else "kien-thuc")
            if ntype == "dna" and folder == INBOX:
                folder = DNA_DIR
            self.save({"title": title, "type": ntype,
                       "tags": tags if isinstance(tags, list) else [tags],
                       "source": meta.get("nguon") or name, "body": body, "folder": folder})
            have.add(title.lower()); added += 1
        return {"added": added, "skipped": skipped, "errors": errors[:5]}

    def export_zip(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for p in self.root.rglob("*"):
                if p.is_file():
                    z.write(p, p.relative_to(self.root).as_posix())
        return buf.getvalue()


STORE: Store = None  # type: ignore


# ---------------- HTTP ----------------

# ---------- Kết nối AI (Claude Desktop, Cursor, VS Code, Claude Code) ----------
GOC = APP_DIR.parent if APP_DIR.name.lower() == "phanmem" else None   # F:\NaoThu2 khi chạy bản cài
AI_NAME = "nao-thu-2"


def claude_exe():
    la = os.environ.get("LOCALAPPDATA")
    if not la:
        return None
    for c in (Path(la) / "AnthropicClaude" / "claude.exe", Path(la) / "Programs" / "Claude" / "Claude.exe"):
        if c.is_file():
            return c
    return None


def run_cau_hinh(flag):
    script = APP_DIR / "cai-dat" / "cau_hinh_ai.py"
    return subprocess.run([sys.executable, str(script), str(GOC), flag], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def ai_status():
    st = {"installed": False, "goc": str(GOC) if GOC else "", "apps": [], "claude_app": bool(claude_exe()),
          "files": {}}
    if not GOC:
        return st
    st["installed"] = (GOC / "HeThong" / "moi-truong" / "Scripts" / "basic-memory.exe").is_file()
    kn = GOC / "KetNoiAI"
    for name in ("claude_desktop_config.json", "cursor-mcp.json", "vscode-mcp.json"):
        f = kn / name
        if f.is_file():
            st["files"][name] = f.read_text("utf-8")
    try:
        st["apps"] = json.loads(run_cau_hinh("--status").stdout or "[]")
    except Exception:
        pass
    return st


def ai_action(action):
    if not GOC:
        raise ValueError("Chỉ dùng được khi chạy từ bản cài (F:\\NaoThu2).")
    if action == "folder":
        kn = GOC / "KetNoiAI"
        kn.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(kn))
        return {"ok": True, "msg": "Đã mở thư mục " + str(kn)}
    if action == "open-claude":
        exe = claude_exe()
        if not exe:
            raise ValueError("Không thấy Claude Desktop trên máy. Tải tại claude.ai/download.")
        subprocess.Popen([str(exe)])
        return {"ok": True, "msg": "Đang mở Claude Desktop"}
    flag = {"connect": "--claude", "disconnect": "--go-claude"}.get(action)
    if not flag:
        raise ValueError("Thao tác không hợp lệ")
    if not (GOC / "HeThong" / "moi-truong" / "Scripts" / "basic-memory.exe").is_file():
        raise ValueError("Chưa cài phần Kết nối AI. Chạy lại bản cài và tích mục Kết nối AI.")
    r = run_cau_hinh(flag)
    return {"ok": r.returncode == 0, "msg": (r.stdout + r.stderr).strip()}



# ---------- Tự cập nhật từ GitHub (chỉ thay phần mềm, KHÔNG đụng dữ liệu) ----------
REPO = "congbinhmedical-maker/nao-thu-2"
UPD_DIR = APP_DIR / "_capnhat"          # nằm trong PhanMem trên ổ F
UPD_READY = UPD_DIR / "moi"
UPD_FILES = ["bonao.py", "VERSION", "web", "mau-thu-muc", "cai-dat/cau_hinh_ai.py", "cai-dat/cai-dat-ai.cmd"]
UPD_STATE = {"current": "", "latest": "", "status": "", "msg": "", "full_url": ""}
SERVER = None


def local_version():
    try:
        return (APP_DIR / "VERSION").read_text("utf-8").strip() or "0.0.0"
    except Exception:
        return "0.0.0"


def vtuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in re.split(r"[.\-]", str(v).lstrip("v"))[:3])


def http_get(url, timeout=20):
    from urllib.request import Request, urlopen
    req = Request(url, headers={"User-Agent": "NaoThu2-capnhat", "Accept": "application/vnd.github+json"})
    with urlopen(req, timeout=timeout) as r:
        return r.read()


def check_update(download=True):
    """Hỏi GitHub bản mới nhất. Nếu là bản nhẹ thì tải, kiểm SHA-256, giải nén sẵn vào _capnhat/moi."""
    import hashlib
    cur = local_version()
    UPD_STATE.update(current=cur, status="checking", msg="")
    try:
        rel = json.loads(http_get(f"https://api.github.com/repos/{REPO}/releases/latest", 8))
        assets = {a["name"]: a["browser_download_url"] for a in rel.get("assets", [])}
        full = next((u for n, u in assets.items() if n.endswith(".exe")), rel.get("html_url", ""))
        if "capnhat.json" not in assets:
            UPD_STATE.update(status="none", latest=rel.get("tag_name", "").lstrip("v"), full_url=full)
            return UPD_STATE
        man = json.loads(http_get(assets["capnhat.json"]))
        new = man["version"]
        UPD_STATE.update(latest=new, full_url=full)
        if vtuple(new) <= vtuple(cur):
            UPD_STATE.update(status="latest", msg="Đang dùng bản mới nhất")
            return UPD_STATE
        if vtuple(cur) < vtuple(man.get("min_full", "0")):
            UPD_STATE.update(status="full", msg=f"Bản {new} cần cài lại bằng bản cài đầy đủ (có thay đổi thành phần lớn).")
            return UPD_STATE
        if (UPD_READY / "VERSION").is_file() and (UPD_READY / "VERSION").read_text("utf-8").strip() == new:
            UPD_STATE.update(status="ready", msg=f"Bản {new} đã tải xong, khởi động lại để dùng.")
            return UPD_STATE
        if not download:
            UPD_STATE.update(status="available", msg=f"Có bản mới {new}")
            return UPD_STATE
        UPD_STATE.update(status="downloading", msg=f"Đang tải bản {new}…")
        data = http_get(assets[man["zip"]], 120)
        if hashlib.sha256(data).hexdigest() != man["sha256"]:
            raise ValueError("Gói cập nhật sai mã kiểm tra, đã bỏ qua.")
        tmp = UPD_DIR / "dang-tai"
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for m in z.namelist():
                t = (tmp / m).resolve()
                if tmp.resolve() not in t.parents and t != tmp.resolve():
                    raise ValueError("Gói cập nhật không hợp lệ")
            z.extractall(tmp)
        for need in ("bonao.py", "VERSION", "web/index.html"):
            if not (tmp / need).is_file():
                raise ValueError("Gói cập nhật thiếu " + need)
        shutil.rmtree(UPD_READY, ignore_errors=True)
        tmp.rename(UPD_READY)
        UPD_STATE.update(status="ready", msg=f"Bản {new} đã tải xong, khởi động lại để dùng.")
    except Exception as e:
        UPD_STATE.update(status="error", msg="Không kiểm tra được bản mới: " + str(e)[:200])
    return UPD_STATE


def backup_before_update(keep=3):
    """Sao lưu nguyên thư mục dữ liệu ra Xuat/_SaoLuu trước khi cập nhật. Cập nhật không bao giờ ghi vào DuLieu."""
    try:
        root = Path(load_config().get("root") or default_root())
        if not root.is_dir():
            return True   # chưa có dữ liệu thì không có gì để mất
        dst = export_dir(root) / "_SaoLuu"
        dst.mkdir(parents=True, exist_ok=True)
        f = dst / f"truoc-cap-nhat_{local_version()}_{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
            for p in root.rglob("*"):
                if p.is_file() and "_tam" not in p.relative_to(root).parts:
                    z.write(p, p.relative_to(root).as_posix())
        with zipfile.ZipFile(f) as z:          # kiểm tra file sao lưu đọc lại được
            if z.testzip() is not None:
                return False
        for old in sorted(dst.glob("truoc-cap-nhat_*.zip"))[:-keep]:
            old.unlink()
        print("Đã sao lưu dữ liệu:", f)
        return True
    except Exception as e:
        print("Lỗi sao lưu:", e)
        return False


def apply_staged():
    """Chạy lúc khởi động: nếu có bản mới đã tải sẵn thì thay vào. Trả về True nếu đã thay."""
    if not (UPD_READY / "VERSION").is_file():
        return False
    if not backup_before_update():
        print("Không sao lưu được dữ liệu nên CHƯA cập nhật (an toàn trước hết).")
        return False
    old = UPD_DIR / "ban-cu"
    shutil.rmtree(old, ignore_errors=True)
    old.mkdir(parents=True)
    try:
        for rel in UPD_FILES:
            src, dst = UPD_READY / rel, APP_DIR / rel
            if not src.exists():
                continue
            if dst.exists():
                (old / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(dst), str(old / rel))
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(dst))
    except Exception as e:   # lỗi giữa chừng: trả lại bản cũ
        print("Cập nhật lỗi, trả lại bản cũ:", e)
        for rel in UPD_FILES:
            if (old / rel).exists():
                if (APP_DIR / rel).is_dir():
                    shutil.rmtree(APP_DIR / rel, ignore_errors=True)
                elif (APP_DIR / rel).exists():
                    (APP_DIR / rel).unlink()
                shutil.move(str(old / rel), str(APP_DIR / rel))
        return False
    shutil.rmtree(UPD_READY, ignore_errors=True)
    print("Đã cập nhật lên bản", local_version())
    return True


def relaunch(extra=()):
    """Mở lại Não thứ 2 bằng mã mới, dùng chung cửa sổ đen hiện tại."""
    args = [a for a in sys.argv[1:] if a != "--restart"] + list(extra)
    subprocess.Popen([sys.executable, str(APP_DIR / "bonao.py")] + args)


def auto_update_loop():
    if not GOC or load_config().get("tu_cap_nhat") is False:
        return
    time.sleep(5)
    while True:
        check_update(download=True)
        time.sleep(6 * 3600)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def guard(self):
        # Chỉ nhận yêu cầu từ chính máy này, chặn trang web lạ gọi vào
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        if origin and urlparse(origin).netloc != host:
            self.send(403, {"error": "Từ chối"})
            return False
        return True

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if u.path == "/api/notes":
                return self.send(200, STORE.list())
            if u.path == "/api/info":
                return self.send(200, {"root": str(STORE.root), "folders": STORE.folders(), "drive": DRIVE,
                                       "export": str(export_dir(STORE.root)),
                                       "today": date.today().isoformat(), "version": local_version(), "auto_update": load_config().get("tu_cap_nhat") is not False,
                                       "update": UPD_STATE})
            if u.path == "/api/ai":
                return self.send(200, ai_status())
            if u.path == "/api/stamp":   # dấu thay đổi: giao diện tự tải lại khi AI hoặc Obsidian sửa file
                n, m = 0, 0.0
                for p, _ in STORE.md_files():
                    n += 1
                    m = max(m, p.stat().st_mtime)
                return self.send(200, {"stamp": f"{n}-{m:.3f}"})
            path = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (WEB_DIR / path).resolve()
            if WEB_DIR not in f.parents or not f.is_file():
                return self.send(404, {"error": "Không có"})
            ctype = {"html": "text/html; charset=utf-8", "js": "text/javascript", "css": "text/css"}.get(f.suffix[1:], "application/octet-stream")
            return self.send(200, f.read_bytes(), ctype)
        except Exception as e:
            return self.send(500, {"error": str(e)})

    def do_POST(self):
        global STORE
        if not self.guard():
            return
        u = urlparse(self.path)
        try:
            d = self.body_json()
            with LOCK:
                if u.path == "/api/notes":
                    return self.send(200, STORE.save(d))
                if u.path == "/api/export":
                    out = export_dir(STORE.root)
                    out.mkdir(parents=True, exist_ok=True)
                    f = out / f"bo-nao-{datetime.now().strftime('%Y-%m-%d_%H%M')}.zip"
                    f.write_bytes(STORE.export_zip())
                    return self.send(200, {"file": str(f), "size": f.stat().st_size})
                if u.path == "/api/import":
                    return self.send(200, STORE.import_files(d.get("files", []), d.get("target", "")))
                if u.path == "/api/ai":
                    return self.send(200, ai_action(d.get("action", "")))
                if u.path == "/api/update":
                    act = d.get("action", "check")
                    if act == "check":
                        return self.send(200, check_update(download=True))
                    if act == "restart":
                        if not (UPD_READY / "VERSION").is_file():
                            raise ValueError("Chưa có bản mới đã tải.")
                        self.send(200, {"ok": True})
                        def bye():
                            time.sleep(0.5)
                            relaunch(["--restart", "--no-browser"])   # bản mới tự chờ cổng trống
                            SERVER.server_close()
                            os._exit(0)
                        threading.Thread(target=bye, daemon=True).start()
                        return
                    if act in ("on", "off"):
                        cfg = load_config(); cfg["tu_cap_nhat"] = act == "on"; save_config(cfg)
                        return self.send(200, {"ok": True})
                    raise ValueError("Thao tác không hợp lệ")
                if u.path == "/api/root":
                    root = Path(d.get("root", "")).expanduser()
                    if not str(d.get("root", "")).strip():
                        raise ValueError("Thiếu đường dẫn")
                    check_root(d.get("root", ""))
                    prepare_root(root)
                    STORE = Store(root)
                    save_config({**load_config(), "root": str(STORE.root)})
                    return self.send(200, {"root": str(STORE.root)})
            return self.send(404, {"error": "Không có"})
        except ValueError as e:
            return self.send(400, {"error": str(e)})
        except Exception as e:
            return self.send(500, {"error": str(e)})

    def do_DELETE(self):
        if not self.guard():
            return
        u = urlparse(self.path)
        try:
            rid = parse_qs(u.query).get("id", [""])[0]
            with LOCK:
                STORE.delete(rid)
            return self.send(200, {"ok": True})
        except Exception as e:
            return self.send(400, {"error": str(e)})


def open_ui(url):
    """Mở giao diện thành cửa sổ riêng như phần mềm (không thanh địa chỉ, không tab).
    Dùng Edge (có sẵn trên Windows 10/11) hoặc Chrome ở chế độ --app; không có thì mở trình duyệt thường."""
    if os.name == "nt":
        cands = []
        for env in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA"):
            base = os.environ.get(env)
            if base:
                cands += [Path(base) / "Microsoft/Edge/Application/msedge.exe",
                          Path(base) / "Google/Chrome/Application/chrome.exe"]
        for exe in cands:
            if exe.is_file():
                try:
                    subprocess.Popen([str(exe), f"--app={url}", "--window-size=1400,900"],
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                    return
                except OSError:
                    pass
    webbrowser.open(url)


def main():
    global STORE, SERVER
    ap = argparse.ArgumentParser(description="Não thứ 2")
    ap.add_argument("--root", help="Thư mục lưu kiến thức, ví dụ D:\\BoNao")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--restart", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()

    if apply_staged():          # có bản mới đã tải sẵn -> thay vào rồi chạy mã mới
        relaunch(["--restart"] if a.restart else [])
        return

    if os.name == "nt" and PureWindowsPath(str(APP_DIR)).drive.upper() != DRIVE:
        print(f"Lưu ý: phần mềm đang nằm ở {APP_DIR}. Nên chép cả thư mục phần mềm sang ổ {DRIVE} (ví dụ {DRIVE}\\PhanMem).")
    root = a.root or load_config().get("root")
    if not root and APP_DIR.name.lower() == "phanmem":
        root = default_root()   # bản cài: F:\NaoThu2\DuLieu, không cần hỏi
    while True:
        if not root:
            d = default_root()
            try:
                ans = input(f"Chọn thư mục lưu kiến thức [Enter = {d}]: ").strip()
            except EOFError:
                ans = ""
            root = ans or d
        try:
            check_root(root)
            break
        except ValueError as e:
            print(e)
            if a.root:
                sys.exit(1)
            root = None
    root = Path(root).expanduser()
    prepare_root(root)
    STORE = Store(root)
    save_config({**load_config(), "root": str(STORE.root)})

    url = f"http://localhost:{a.port}"
    srv = None
    for _ in range(40 if a.restart else 1):   # khởi động lại: chờ bản cũ nhả cổng
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
            break
        except OSError:
            time.sleep(0.5)
    if srv is None:
        # Đã có một cửa sổ Não thứ 2 đang chạy: chỉ mở lại trình duyệt
        print(f"Não thứ 2 đang chạy sẵn. Mở {url}")
        if not a.no_browser:
            open_ui(url)
        return
    SERVER = srv
    UPD_STATE["current"] = local_version()
    threading.Thread(target=auto_update_loop, daemon=True).start()
    print(f"Não thứ 2 {local_version()} đang chạy: {url}\nThư mục lưu: {STORE.root}\nĐóng cửa sổ này là tắt Não thứ 2.")
    if not a.no_browser:
        threading.Timer(0.8, lambda: open_ui(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã tắt.")


if __name__ == "__main__":
    main()
