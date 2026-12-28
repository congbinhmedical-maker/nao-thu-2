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
LOCK = threading.Lock()          # ghi chú
UPD_LOCK = threading.Lock()      # cập nhật (tách riêng để kiểm tra cập nhật không chặn việc lưu ghi chú)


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


SKIP_DIRS = {"phanmem", "hethong", "ketnoiai", "xuat", "python", "site-packages", "node_modules"}
PARA_DIRS = ["0-Hop-thu", "1-Du-an", "2-Mang-phu-trach", "3-Tham-khao", "4-Luu-tru", "_Tep-goc"]


def sanitize_root(root):
    """Bản cài: kho kiến thức LUÔN là F:\\NaoThu2\\DuLieu, không bao giờ là thư mục chứa phần mềm."""
    r = Path(root).expanduser()
    if not GOC:
        if (r / "PhanMem").is_dir() or (r / "bonao.py").exists():
            raise ValueError("Không chọn thư mục chứa phần mềm làm nơi lưu. Hãy chọn thư mục DuLieu.")
        return r
    data = GOC / "DuLieu"
    try:
        rr, g, dd = r.resolve(), GOC.resolve(), data.resolve()
    except OSError:
        return data
    if rr == dd or dd in rr.parents:      # trong DuLieu: đúng
        return r
    if rr == g or g in rr.parents or rr in g.parents or (rr / "PhanMem").is_dir():
        return data                        # thư mục phần mềm, thư mục con khác, hoặc cả ổ: về DuLieu
    return r


def merge_move(src: Path, dst: Path):
    """Chuyển src vào dst, không ghi đè: trùng tên khác nội dung thì thêm -2, -3..."""
    for f in sorted(src.rglob("*")):
        if not f.is_file():
            continue
        t = dst / f.relative_to(src)
        t.parent.mkdir(parents=True, exist_ok=True)
        if t.exists():
            if t.read_bytes() == f.read_bytes():
                f.unlink()
                continue
            i = 2
            while (t.with_name(f"{t.stem}-{i}{t.suffix}")).exists():
                i += 1
            t = t.with_name(f"{t.stem}-{i}{t.suffix}")
        shutil.move(str(f), str(t))
    shutil.rmtree(src, ignore_errors=True)


def migrate_stray():
    """Sửa hậu quả của việc từng lấy F:\\NaoThu2 làm kho: gom ghi chú về DuLieu, file xuất về Xuat."""
    if not GOC:
        return
    data, moved = GOC / "DuLieu", []
    # MỌI thư mục người dùng tạo trong F:\\NaoThu2 (vd Kho-2160) đều là dữ liệu: gom hết vào DuLieu, không bỏ sót
    sys_dirs = {"phanmem", "hethong", "ketnoiai", "xuat", "dulieu", "$pluginsdir"}
    stray_dirs = [d for d in sorted(GOC.iterdir()) if d.is_dir() and d.name.lower() not in sys_dirs
                  and not d.name.startswith(".") and any(x.is_file() for x in d.rglob("*"))]
    loose = [f for f in GOC.glob("*.md") if f.name.upper() not in ("HUONG-DAN.MD", "README.MD")]
    if stray_dirs or loose:   # sao lưu nguyên trạng TRƯỚC khi gom, lỗi thì không gom (không mất nội dung gốc)
        try:
            dst = GOC / "Xuat" / "_SaoLuu"
            dst.mkdir(parents=True, exist_ok=True)
            f = dst / f"truoc-gom_{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
            with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
                for sd in stray_dirs:
                    for p in sd.rglob("*"):
                        if p.is_file() and p.suffix.lower() not in (".tmp", ".tam"):
                            z.write(p, p.relative_to(GOC).as_posix())
                for p in loose:
                    z.write(p, p.name)
            with zipfile.ZipFile(f) as z:
                if z.testzip() is not None:
                    raise IOError("file sao lưu hỏng")
            print("Đã sao lưu ghi chú lạc chỗ trước khi gom:", f)
        except Exception as e:
            print("Chưa gom ghi chú lạc chỗ vì chưa sao lưu được:", e)
            return
    for sd in stray_dirs:
        merge_move(sd, data / sd.name)
        moved.append(sd.name)
    for f in loose:
        tmpd = GOC / "_gom_tam"
        tmpd.mkdir(exist_ok=True)
        shutil.move(str(f), str(tmpd / f.name))
        merge_move(tmpd, data / INBOX)
        moved.append(f.name)
    stray = GOC.parent / (GOC.name + "-Xuat")
    if stray.is_dir():
        merge_move(stray, GOC / "Xuat")
        moved.append(str(stray))
    if moved:
        print("Đã gom về đúng chỗ:", ", ".join(moved))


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
    if GOC:
        return GOC / "Xuat"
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
            last = (r.stderr.decode("utf-8", "replace").strip().splitlines() or ["lỗi chuyển đổi"])[-1]
            raise ValueError(f"không chuyển được ({last[:160]}). File có thể bị khóa mật khẩu hoặc hỏng.")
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
                    meta[key] = [(dq.replace('\\"', '"') if dq or sq == "" and not pl else sq or pl.strip())
                                 for dq, sq, pl in re.findall(r'\s*(?:"((?:[^"\\]|\\.)*)"|\'([^\']*)\'|([^,]+))\s*(?:,|$)', val[1:-1])
                                 if (dq or sq or pl.strip())]
                elif val == "":
                    meta[key] = []
                else:
                    meta[key] = _scalar(val)
    return meta, body.lstrip("\n")


def _yaml_val(v):
    if isinstance(v, list):
        q = lambda x: '"' + str(x).replace('"', '\\"') + '"' if re.search(r"[,\[\]:#'\"{}]|^\s|\s$", str(x)) else str(x)
        return "[" + ", ".join(q(x) for x in v) + "]"
    s = str(v)
    if s == "" or re.search(r"[:#\[\]{}]|^[\s'\"-]", s):
        return '"' + s.replace('"', '\\"') + '"'
    return s


def dump_note(meta, body):
    keys = [k for k in KNOWN if k in meta] + [k for k in meta if k not in KNOWN]
    lines = [f"{k}: {_yaml_val(meta[k])}" for k in keys if meta[k] not in (None, "") or k == "tags"]
    return "---\n" + "\n".join(lines) + "\n---\n\n" + body.strip() + "\n"


def write_atomic(p: Path, text: str):
    """Ghi an toàn: ghi ra file tạm rồi thay một lần (mất điện giữa chừng không làm hỏng ghi chú). Luôn xuống dòng kiểu \\n."""
    tmp = p.with_name(f".{p.name}.{os.getpid()}.tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace("\r\n", "\n"))
    os.replace(tmp, p)


def patch_frontmatter(text: str, updates: dict) -> str:
    """Chỉ thay đúng các khóa được sửa; mọi dòng khác ở phần đầu (của Obsidian, basic-memory, AI...) giữ nguyên."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*(?:\n|$)", text, re.S)
    if not m:
        return None
    lines = m.group(1).split("\n")
    for k, v in updates.items():
        new = f"{k}: {_yaml_val(v)}" if v not in (None, "") or k == "tags" else None
        i = next((j for j, l in enumerate(lines) if re.match(rf"^{re.escape(k)}:(\s|$)", l)), None)
        if i is None:
            if new:
                lines.append(new)
            continue
        e = i + 1
        while e < len(lines) and (lines[e].startswith((" ", "\t")) or re.match(r"^-\s", lines[e])):
            e += 1
        lines[i:e] = [new] if new else []
    return "---\n" + "\n".join(lines) + "\n---\n"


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


_NOTE_CACHE = {}


class ConflictError(Exception):
    pass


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
            if any(part.startswith((".", "_")) or part.lower() in SKIP_DIRS for part in rel.parts):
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
        st = p.stat()
        key = (str(p), st.st_mtime_ns, st.st_size)
        hit = _NOTE_CACHE.get(str(p))
        if hit and hit[0] == key:                  # file không đổi: dùng lại, khỏi đọc ổ cứng
            return hit[1]
        out = self._to_json(p, rel, st)
        _NOTE_CACHE[str(p)] = (key, out)
        return out

    def _to_json(self, p, rel, st):
        text = p.read_text("utf-8", errors="replace")
        meta, body = parse_note(text)
        tags = meta.get("tags", [])
        if isinstance(tags, str):
            tags = [t.strip() for t in tags.split(",") if t.strip()]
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
        if any(x.startswith((".", "_")) for x in folder.split("/") if x):
            raise ValueError("Thư mục không hợp lệ")
        self.safe(folder).mkdir(parents=True, exist_ok=True)
        old, text = None, None
        if d.get("id"):
            if not str(d["id"]).lower().endswith(".md") or any(
                    x.startswith((".", "_")) for x in str(d["id"]).split("/")):
                raise ValueError("Chỉ sửa được ghi chú .md")
            old = self.safe(d["id"])
            if old.exists():
                # Chống ghi đè: nếu AI/Obsidian vừa sửa file sau lúc anh mở thì không ghi đè
                base = d.get("base")
                if base:
                    cur = datetime.fromtimestamp(old.stat().st_mtime).isoformat(timespec="seconds")
                    if cur > str(base):
                        raise ConflictError("Ghi chú vừa được AI hoặc Obsidian sửa. Hãy tải lại rồi sửa tiếp, để không mất nội dung mới.")
                text = old.read_text("utf-8", errors="replace").replace("\r\n", "\n")
                if d.get("review_only"):   # nút ôn tập: chỉ đổi lịch ôn, không đụng nội dung
                    upd = {"due": d.get("due", ""), "ivl": int(d.get("ivl") or 1)}
                    head = patch_frontmatter(text, upd)
                    if head is None:
                        write_atomic(old, dump_note(upd, text))
                    else:
                        m = re.match(r"^---\s*\n.*?\n---\s*(?:\n|$)", text, re.S)
                        write_atomic(old, head + text[m.end():])
                    return self.to_json(old, old.relative_to(self.root))
                if old.name == "SKILL.md":
                    # Giữ nguyên phần đầu của skill để AI vẫn nạp được, chỉ thay nội dung
                    m = re.match(r"^---\s*\n.*?\n---\s*\n", text, re.S)
                    head = m.group(0) if m else ""
                    write_atomic(old, head.rstrip("\n") + "\n\n" + d.get("body", "").strip() + "\n")
                    return self.to_json(old, old.relative_to(self.root))
        upd = {
            "title": title,
            "type": d.get("type") or "kien-thuc",
            "tags": [str(t).strip().lstrip("#") for t in d.get("tags", []) if str(t).strip()],
            "nguon": d.get("source", ""),
            "cap-nhat": date.today().isoformat(),
        }
        if d.get("due"):
            upd["due"] = d["due"]
        if d.get("ivl"):
            upd["ivl"] = int(d["ivl"])
        body = str(d.get("body", "")).replace("\r\n", "\n")
        head = patch_frontmatter(text, upd) if text else None
        out = (head + "\n" + body.strip() + "\n") if head else dump_note(upd, body)
        if old and old.exists() and old.parent == self.safe(folder):
            target = old
        else:
            target = self.unique(folder, slug(title))
        write_atomic(target, out)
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
        dest, i = trash / p.name, 2
        while dest.exists():
            dest = trash / f"{p.stem}-{i}{p.suffix}"
            i += 1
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
        rest, skill_dirs = [], {}
        for f in files:
            pth = str(f.get("path") or f.get("name") or "").replace("\\", "/")
            root = max((r for r in roots if r == "" or pth.startswith(r + "/")), key=len, default=None)
            if root is None:
                rest.append(f)
                continue
            if root not in skill_dirs:
                if root:
                    nm = slug(root.split("/")[-1])
                else:
                    c = str(f.get("content", ""))
                    mm = re.search(r"^name:\s*(.+)$", c, re.M)
                    nm = slug(_scalar(mm.group(1))) if mm else "skill-" + date.today().isoformat()
                cand, i = nm, 2
                while self.safe(f"{SKILL_DIR}/{cand}").exists():
                    cand = f"{nm}-{i}"; i += 1
                skill_dirs[root] = cand
            skill_name = skill_dirs[root]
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
            title = Path(name).stem
            if title.lower() in have:
                skipped += 1
                continue
            keep, i = self.safe(f"_Tep-goc/{date.today().isoformat()}/{name}"), 2
            while keep.exists():
                keep = keep.with_name(f"{Path(name).stem}-{i}{Path(name).suffix}"); i += 1
            keep.parent.mkdir(parents=True, exist_ok=True)
            keep.write_bytes(data)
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
            name, content = str(f.get("name", "")), str(f.get("content", "")).replace("\r\n", "\n")
            if name.lower().endswith(".json"):
                try:
                    data = json.loads(content)
                    notes = data if isinstance(data, list) else data.get("notes", [])
                except Exception:
                    continue
                for n in notes:
                    if not isinstance(n, dict):
                        skipped += 1
                        continue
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

    def export_zip(self, f: Path):
        tmp = f.with_name(f.name + ".tam")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
                for p in self.root.rglob("*"):
                    if p.is_file() and not p.name.endswith(".tmp"):
                        z.write(p, p.relative_to(self.root).as_posix())
            os.replace(tmp, f)
        finally:
            tmp.unlink(missing_ok=True)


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


_AI_CACHE = {"t": 0.0, "v": None}


def ai_status_cached(ttl=30):
    if _AI_CACHE["v"] is None or time.time() - _AI_CACHE["t"] > ttl:
        _AI_CACHE["v"], _AI_CACHE["t"] = ai_status(), time.time()
    return _AI_CACHE["v"]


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
    if action in ("data", "export"):
        d = GOC / ("DuLieu" if action == "data" else "Xuat")
        d.mkdir(parents=True, exist_ok=True)
        if os.name == "nt":
            os.startfile(str(d))
        return {"ok": True, "msg": "Đã mở thư mục " + str(d)}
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
        root = sanitize_root(load_config().get("root") or default_root())
        if not root.is_dir():
            return True   # chưa có dữ liệu thì không có gì để mất
        dst = export_dir(root) / "_SaoLuu"
        dst.mkdir(parents=True, exist_ok=True)
        f = dst / f"truoc-cap-nhat_{local_version()}_{datetime.now().strftime('%Y%m%d-%H%M%S')}.zip"
        zip_folder(root, f)
        for old in dst.glob("truoc-cap-nhat_*.zip"):   # bản sao lưu cũ lỡ chứa cả phần mềm: bỏ cho nhẹ ổ
            if old != f:
                try:
                    with zipfile.ZipFile(old) as z:
                        if any(n.startswith(("PhanMem/", "HeThong/")) for n in z.namelist()):
                            old.unlink()
                except Exception:
                    pass
        others = sorted((x for x in dst.glob("truoc-cap-nhat_*.zip") if x != f),
                        key=lambda x: x.stat().st_mtime, reverse=True)
        for old in others[keep - 1:]:          # giữ bản vừa làm + (keep-1) bản mới nhất trước đó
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
    staged = (UPD_READY / "VERSION").read_text("utf-8").strip()
    if vtuple(staged) <= vtuple(local_version()):   # bản tải sẵn cũ hơn bản đang chạy: bỏ, không hạ cấp
        shutil.rmtree(UPD_DIR, ignore_errors=True)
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


def zip_folder(root: Path, f: Path):
    """Nén thư mục dữ liệu ra 1 file zip. File tạm đang bị khóa thì bỏ qua; ghi chú thật bị khóa thì thử lại, vẫn lỗi mới dừng."""
    tmp = f.with_name(f.name + ".tam")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as z:
            for p in root.rglob("*"):
                rel = p.relative_to(root)
                if not p.is_file() or "_tam" in rel.parts or p.suffix.lower() in (".tmp", ".tam", ".lock"):
                    continue
                for k in range(4):
                    try:
                        z.write(p, rel.as_posix())
                        break
                    except PermissionError:
                        if k == 3:
                            raise
                        time.sleep(0.5)
        with zipfile.ZipFile(tmp) as z:
            if z.testzip() is not None:
                raise IOError("file sao lưu hỏng")
        os.replace(tmp, f)
    finally:
        tmp.unlink(missing_ok=True)


def daily_backup(keep=3):
    """Mỗi ngày tự sao lưu toàn bộ ghi chú (giữ 3 bản gần nhất) trong F:\\NaoThu2\\Xuat\\_SaoLuu."""
    try:
        dst = export_dir(STORE.root) / "_SaoLuu"
        dst.mkdir(parents=True, exist_ok=True)
        old = sorted(dst.glob("hang-ngay_*.zip"), key=lambda x: x.stat().st_mtime)
        if old and time.time() - old[-1].stat().st_mtime < 20 * 3600:
            return
        f = dst / f"hang-ngay_{datetime.now().strftime('%Y%m%d-%H%M')}.zip"
        zip_folder(STORE.root, f)
        for x in sorted(dst.glob("hang-ngay_*.zip"), key=lambda x: x.stat().st_mtime)[:-keep]:
            x.unlink()
        print("Đã sao lưu hằng ngày:", f, flush=True)
    except Exception as e:
        print("Lỗi sao lưu hằng ngày:", e, flush=True)


def daily_loop():
    time.sleep(60)
    while True:
        daily_backup()
        time.sleep(3600)


RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def pythonw():
    exe = Path(sys.executable)
    w = exe.with_name("pythonw.exe")
    return w if w.is_file() else exe


def autostart(on=None):
    """Bật/tắt/xem chế độ tự chạy ẩn cùng Windows (chỉ ghi 1 dòng khởi động của tài khoản này)."""
    if os.name != "nt" or not GOC:
        return False
    import winreg
    cmd = f'"{pythonw()}" "{APP_DIR / "bonao.py"}" --no-browser'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_READ | winreg.KEY_SET_VALUE) as k:
        if on is True:
            winreg.SetValueEx(k, "NaoThu2", 0, winreg.REG_SZ, cmd)
        elif on is False:
            try:
                winreg.DeleteValue(k, "NaoThu2")
            except FileNotFoundError:
                pass
        try:
            return winreg.QueryValueEx(k, "NaoThu2")[0] == cmd
        except FileNotFoundError:
            return False


def go_hidden():
    """Windows: đang chạy kèm cửa sổ đen thì mở lại bằng pythonw (chạy ẩn) rồi thoát cửa sổ đen."""
    if os.name != "nt" or not GOC or Path(sys.executable).name.lower() != "python.exe" or os.environ.get("NAOTHU2_HIEN"):
        return False
    w = pythonw()
    if w.name.lower() != "pythonw.exe":
        return False
    subprocess.Popen([str(w), str(APP_DIR / "bonao.py")] + sys.argv[1:],
                     creationflags=getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
                     close_fds=True)
    return True


def setup_log():
    """Chạy ẩn thì không có cửa sổ: ghi nhật ký vào F:\\NaoThu2\\HeThong\\nhat-ky.txt (tối đa ~1 MB)."""
    if sys.stdout is not None and sys.stderr is not None:
        return
    base = (GOC / "HeThong") if GOC else APP_DIR
    base.mkdir(parents=True, exist_ok=True)
    log = base / "nhat-ky.txt"
    if log.exists() and log.stat().st_size > 1_000_000:
        log.replace(base / "nhat-ky-cu.txt")
    fh = open(log, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = fh
    print(f"\n==== {datetime.now():%Y-%m-%d %H:%M:%S} ====")


def relaunch(extra=()):
    """Mở lại Não thứ 2 bằng mã mới, dùng chung cửa sổ đen hiện tại."""
    args = [a for a in sys.argv[1:] if a != "--restart"] + list(extra)
    subprocess.Popen([sys.executable, str(APP_DIR / "bonao.py")] + args)


def auto_update_loop():
    if not GOC or load_config().get("tu_cap_nhat") is False:
        return
    time.sleep(5)
    while True:
        with UPD_LOCK:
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
        # Chỉ nhận yêu cầu từ chính máy này, chặn trang web lạ gọi vào (kể cả kiểu DNS rebinding)
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "")
        port = self.server.server_address[1]
        if host not in (f"127.0.0.1:{port}", f"localhost:{port}") or (origin and urlparse(origin).netloc != host):
            self.send(403, {"error": "Từ chối"})
            return False
        return True

    def do_GET(self):
        if not self.guard():
            return
        u = urlparse(self.path)
        try:
            if u.path == "/api/notes":
                return self.send(200, STORE.list())
            if u.path == "/api/info":
                return self.send(200, {"root": str(STORE.root), "folders": STORE.folders(), "drive": DRIVE,
                                       "export": str(export_dir(STORE.root)),
                                       "today": date.today().isoformat(), "fixed": bool(GOC), "autostart": bool(load_config().get("cung_windows")) if GOC else None, "version": local_version(), "auto_update": load_config().get("tu_cap_nhat") is not False,
                                       "update": UPD_STATE})
            if u.path == "/api/ai":
                return self.send(200, ai_status_cached())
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
            if u.path == "/api/ai":
                _AI_CACHE["v"] = None
                return self.send(200, ai_action(d.get("action", "")))
            if u.path == "/api/update":
                act = d.get("action", "check")
                if act == "check":
                    if not UPD_LOCK.acquire(blocking=False):
                        return self.send(200, UPD_STATE)
                    try:
                        return self.send(200, check_update(download=True))
                    finally:
                        UPD_LOCK.release()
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
                if act == "quit":
                    self.send(200, {"ok": True})
                    threading.Thread(target=lambda: (time.sleep(0.4), SERVER.server_close(), os._exit(0)), daemon=True).start()
                    return
                if act in ("start-on", "start-off"):
                    on = act == "start-on"
                    autostart(on)
                    save_config({**load_config(), "cung_windows": on})
                    return self.send(200, {"ok": True})
                if act in ("on", "off"):
                    cfg = load_config(); cfg["tu_cap_nhat"] = act == "on"; save_config(cfg)
                    return self.send(200, {"ok": True})
                raise ValueError("Thao tác không hợp lệ")
            with LOCK:
                if u.path == "/api/notes":
                    return self.send(200, STORE.save(d))
                if u.path == "/api/export":
                    out = export_dir(STORE.root)
                    out.mkdir(parents=True, exist_ok=True)
                    f = out / f"bo-nao-{datetime.now().strftime('%Y-%m-%d_%H%M')}.zip"
                    STORE.export_zip(f)
                    return self.send(200, {"file": str(f), "size": f.stat().st_size})
                if u.path == "/api/import":
                    return self.send(200, STORE.import_files(d.get("files", []), d.get("target", "")))
                if u.path == "/api/root":
                    root = Path(d.get("root", "")).expanduser()
                    if not str(d.get("root", "")).strip():
                        raise ValueError("Thiếu đường dẫn")
                    check_root(d.get("root", ""))
                    if GOC and root.resolve() != (GOC / "DuLieu").resolve() and (GOC / "DuLieu").resolve() not in root.resolve().parents:
                        raise ValueError(f"Chỉ được lưu trong {GOC / 'DuLieu'} (một chỗ duy nhất trên ổ {DRIVE}).")
                    root = sanitize_root(root)
                    prepare_root(root)
                    STORE = Store(root)
                    save_config({**load_config(), "root": str(STORE.root)})
                    return self.send(200, {"root": str(STORE.root)})
            return self.send(404, {"error": "Không có"})
        except ConflictError as e:
            return self.send(409, {"error": str(e)})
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


def take_over_old(port):
    """Cổng đang bị một Não thứ 2 BẢN CŨ chiếm (vd bản 1.0.3 còn chạy sau khi cài đè):
    tắt bản cũ để bản mới chạy. Chỉ tắt đúng tiến trình Python nằm trong thư mục phần mềm này."""
    import urllib.request
    base = f"http://127.0.0.1:{port}"
    try:
        with urllib.request.urlopen(base + "/api/info", timeout=3) as r:
            old = json.loads(r.read()).get("version") or "0"
    except Exception:
        return False                      # không phải Não thứ 2, hoặc không trả lời: không đụng vào
    if vtuple(old) >= vtuple(local_version()):
        return False                      # bản đang chạy mới bằng/hơn: giữ nguyên
    print(f"Đang có bản cũ {old} chạy, tắt để dùng bản {local_version()}...")
    try:                                  # bản >= 1.0.7 tự tắt khi được nhờ
        req = urllib.request.Request(base + "/api/update", data=b'{"action":"quit"}',
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=3).read()
    except Exception:
        pass
    time.sleep(2)
    if os.name == "nt":                   # bản cũ hơn không có lệnh tắt: tìm tiến trình giữ cổng
        try:
            out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                                 creationflags=0x08000000).stdout
            pids = {l.split()[-1] for l in out.splitlines()
                    if f"127.0.0.1:{port} " in l and "LISTENING" in l.upper()}
            home = str(APP_DIR.resolve()).lower()
            for pid in pids:
                q = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {int(pid)}).Path"],
                                   capture_output=True, text=True, creationflags=0x08000000).stdout.strip().lower()
                if q.startswith(home):    # đúng Python của Não thứ 2 trên ổ F
                    subprocess.run(["taskkill", "/PID", str(int(pid)), "/F"], capture_output=True,
                                   creationflags=0x08000000)
        except Exception as e:
            print("Không tắt được bản cũ:", e)
    return True


def main():
    global STORE, SERVER
    ap = argparse.ArgumentParser(description="Não thứ 2")
    ap.add_argument("--root", help="Thư mục lưu kiến thức, ví dụ D:\\BoNao")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--restart", action="store_true", help=argparse.SUPPRESS)
    a = ap.parse_args()
    setup_log()
    if GOC:
        tam = GOC / "HeThong" / "tam"
        tam.mkdir(parents=True, exist_ok=True)
        os.environ.update(PYTHONUTF8="1", TEMP=str(tam), TMP=str(tam))
    if go_hidden():             # bỏ cửa sổ đen: chạy ẩn
        return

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
    root = sanitize_root(root)
    migrate_stray()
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
    if srv is None and take_over_old(a.port):   # bản cũ đang giữ cổng: đã tắt, chờ cổng trống
        for _ in range(20):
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
    cfg = load_config()
    if GOC and "cung_windows" not in cfg:     # lần đầu: bật chạy ẩn cùng Windows
        try:
            autostart(True)
        except Exception as e:
            print("Không bật được chạy cùng Windows:", e)
        save_config({**cfg, "cung_windows": True})
    elif GOC and cfg.get("cung_windows"):
        try:
            autostart(True)                    # giữ đường dẫn đúng nếu thư mục đổi
        except Exception:
            pass
    threading.Thread(target=daily_loop, daemon=True).start()
    threading.Thread(target=auto_update_loop, daemon=True).start()
    print(f"Não thứ 2 {local_version()} đang chạy: {url}\nThư mục lưu: {STORE.root}", flush=True)
    if not a.no_browser:
        threading.Timer(0.8, lambda: open_ui(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã tắt.")


if __name__ == "__main__":
    main()
