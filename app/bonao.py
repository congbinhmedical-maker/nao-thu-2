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
            ntype = "dna" if (folder.startswith(DNA_DIR) or ("dna" in name.lower() and folder == INBOX)) else "kien-thuc"
            if ntype == "dna" and folder == INBOX:
                folder = DNA_DIR
            self.save({"title": title, "type": ntype, "tags": [Path(name).suffix.lstrip(".").lower()],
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
                               "folder": n.get("folder") or INBOX})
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
                                       "today": date.today().isoformat()})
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
                if u.path == "/api/root":
                    root = Path(d.get("root", "")).expanduser()
                    if not str(d.get("root", "")).strip():
                        raise ValueError("Thiếu đường dẫn")
                    check_root(d.get("root", ""))
                    prepare_root(root)
                    STORE = Store(root)
                    save_config({"root": str(STORE.root)})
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
    global STORE
    ap = argparse.ArgumentParser(description="Não thứ 2")
    ap.add_argument("--root", help="Thư mục lưu kiến thức, ví dụ D:\\BoNao")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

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
    save_config({"root": str(STORE.root)})

    url = f"http://localhost:{a.port}"
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        # Đã có một cửa sổ Não thứ 2 đang chạy: chỉ mở lại trình duyệt
        print(f"Não thứ 2 đang chạy sẵn. Mở {url}")
        if not a.no_browser:
            open_ui(url)
        return
    print(f"Não thứ 2 đang chạy: {url}\nThư mục lưu: {STORE.root}\nBấm Ctrl+C để tắt.")
    if not a.no_browser:
        threading.Timer(0.8, lambda: open_ui(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã tắt.")


if __name__ == "__main__":
    main()
