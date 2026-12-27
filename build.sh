#!/usr/bin/env bash
# Đóng gói bản cài Não thứ 2 (Windows .exe) trên Linux hoặc GitHub Actions.
# Cần: python3, curl, tar, unzip, makensis (apt install nsis).
# Dùng:  ./build.sh 1.0.0      -> dist/NaoThu2-CaiDat-1.0.0.exe
set -euo pipefail
cd "$(dirname "$0")"

VERSION="${1:-1.0.0}"
PY_URL="https://releases.astral.sh/github/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
UV_VERSION="0.14.0"
MODEL="sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
B=build
mkdir -p "$B" dist

echo "== 1. Python 3.13 cho Windows (bản đầy đủ, có venv)"
if [ ! -f "$B/python/python.exe" ]; then
  curl -fsSL "$PY_URL" -o "$B/python.tar.gz"
  tar -xzf "$B/python.tar.gz" -C "$B"
  rm "$B/python.tar.gz"
fi

echo "== 2. uv $UV_VERSION cho Windows"
if [ ! -f "$B/uv/uv.exe" ]; then
  curl -fsSL "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-pc-windows-msvc.zip" -o "$B/uv.zip"
  mkdir -p "$B/uv" && unzip -o -q "$B/uv.zip" uv.exe -d "$B/uv" && rm "$B/uv.zip"
fi

echo "== 3. Công cụ đóng gói (chạy trên máy build)"
if [ ! -x "$B/venv/bin/python" ]; then
  python3 -m venv "$B/venv"
  "$B/venv/bin/pip" install -q --upgrade pip
  "$B/venv/bin/pip" install -q "uv==$UV_VERSION" fastembed
fi

echo "== 4. Danh sách gói cho Windows + tải đủ gói (offline)"
mkdir -p "$B/goi"
"$B/venv/bin/uv" pip compile installer/requirements.in \
  --python-platform x86_64-pc-windows-msvc --python-version 3.13 -q -o "$B/goi/requirements.txt"
"$B/venv/bin/pip" download -q --only-binary=:all: --no-deps --platform win_amd64 \
  --python-version 3.13 --implementation cp --abi cp313 --abi abi3 --abi none \
  -d "$B/goi" -r "$B/goi/requirements.txt"
"$B/venv/bin/python" - "$B/goi" <<'EOF'
import os, re, sys
d = sys.argv[1]
norm = lambda n: re.sub(r"[-_.]+", "-", n).lower()
req = {norm(l.split("==")[0]): l.split("==")[1].split()[0]
       for l in open(os.path.join(d, "requirements.txt")) if re.match(r"^[A-Za-z0-9]", l)}
have = {}
for f in os.listdir(d):
    if f.endswith(".whl"):
        n, v = f.split("-")[:2]
        have.setdefault(norm(n), set()).add(v)
for f in os.listdir(d):
    if f.endswith(".whl") and f.split("-")[1] != req.get(norm(f.split("-")[0])):
        os.remove(os.path.join(d, f))          # bỏ bản thừa
missing = [f"{k}=={v}" for k, v in req.items() if v not in have.get(k, set())]
if missing:
    sys.exit("THIẾU GÓI: " + ", ".join(missing))
print(f"Đủ {len(req)}/{len(req)} gói")
EOF

echo "== 5. Mô hình tìm theo ý nghĩa đa ngôn ngữ (Việt, Anh, Trung, Hàn, Nhật...)"
if [ ! -d "$B/fastembed_cache" ] || [ -z "$(ls -A "$B/fastembed_cache" 2>/dev/null)" ]; then
  "$B/venv/bin/python" -c "
from fastembed import TextEmbedding
TextEmbedding('$MODEL', cache_dir='$B/_fe')"
  # Windows không đọc symlink trong bản cài: chép thành file thật, bỏ thư mục blobs
  mkdir -p "$B/fastembed_cache"
  for m in "$B"/_fe/models--*multilingual-MiniLM*; do cp -rL "$m" "$B/fastembed_cache/"; done
  rm -rf "$B"/fastembed_cache/*/blobs   # đã có bản thật trong snapshots
  rm -rf "$B/_fe"
fi
# Kiểm tra: nạp được mô hình khi KHÔNG có mạng, từ bản đã chép
HF_HUB_OFFLINE=1 "$B/venv/bin/python" -c "
from fastembed import TextEmbedding
e = TextEmbedding('$MODEL', cache_dir='$B/fastembed_cache')
v = list(e.embed(['xin chào', 'hello', '你好', '안녕하세요', 'こんにちは']))
print('Mô hình OK (offline), số chiều', len(v[0]))"
if find "$B/fastembed_cache" -type l | grep -q .; then echo "LỖI: còn symlink"; exit 1; fi

echo "== 6. Biên dịch NaoThu2.exe và bản cài"
printf "%s\n" "$VERSION" > "$B/VERSION"
sed -i 's/\r*$/\r/' installer/cai-dat-ai.cmd   # file .cmd phải xuống dòng kiểu Windows (CRLF)
(cd installer && makensis -V2 -DBUILD="../$B" launcher.nsi)
(cd installer && makensis -V2 -DBUILD="../$B" -DAPP="../app" -DVERSION="$VERSION" NaoThu2.nsi)

echo "== 7. Gói cập nhật nhỏ (phần mềm tự tải khi có bản mới)"
U="$B/capnhat"; rm -rf "$U"; mkdir -p "$U/cai-dat"
cp app/bonao.py "$B/VERSION" "$U/"; cp -r app/web app/mau-thu-muc "$U/"
cp installer/cau_hinh_ai.py installer/cai-dat-ai.cmd "$U/cai-dat/"
find "$U" -name __pycache__ -prune -exec rm -rf {} +
Z="NaoThu2-CapNhat-$VERSION.zip"
(cd "$U" && rm -f "../$Z" && zip -qr -X "../$Z" .) && mv "$B/$Z" dist/
python3 - "$VERSION" "$Z" "$(tr -d ' \r\n' < installer/BAN-DAY-DU-TOI-THIEU)" <<'PY'
import hashlib, json, sys
v, z, mf = sys.argv[1:4]
h = hashlib.sha256(open("dist/" + z, "rb").read()).hexdigest()
json.dump({"version": v, "zip": z, "sha256": h, "min_full": mf}, open("dist/capnhat.json", "w"), indent=2)
print("capnhat.json:", v, z, h[:12], "min_full", mf)
PY

ls -lh "dist/NaoThu2-CaiDat-$VERSION.exe" "dist/$Z"
sha256sum "dist/NaoThu2-CaiDat-$VERSION.exe" | tee "dist/NaoThu2-CaiDat-$VERSION.sha256"
