#!/bin/bash
# Собирает под Android (arm64, Python 3.13) библиотеки, которых нет готовыми ни на PyPI, ни у Chaquopy.
# Нужны: macOS или Linux, Android SDK с NDK, uv, python3.13, rustup. Готовое кладёт в wheels/ready/.
set -euo pipefail
cd "$(dirname "$0")"
work=$PWD/work ready=$PWD/ready
: "${ANDROID_HOME:?укажи папку Android SDK}"
ndk=$ANDROID_HOME/ndk/${NDK_VERSION:-27.1.12297006}
tools=$(echo "$ndk"/toolchains/llvm/prebuilt/*/bin)
clang=$tools/aarch64-linux-android24-clang
python_url=https://repo.maven.apache.org/maven2/com/chaquo/python/python/3.13.15/python-3.13.15-aarch64-linux-android.tar.gz
python_sha=a51d1e153f68f1c40f612a5431e9f79870d993da795173b3d27564e42b056271
libffi=3.5.2
libffi_sha=f3a3082a23b37c293a4fcd1053147b371f2ff91fa7ea1b2a52e335676bac82dc
export CIBW_CACHE_PATH=$work/cache CIBW_TEST_SKIP='*'

fetch() {  # адрес, сумма, файл
    [ -f "$3" ] || curl -fsSL -o "$3" "$1"
    echo "$2  $3" | shasum -a 256 -c - >/dev/null
}
sdist() {  # пакет==версия, папка
    [ -d "$2" ] || python3.13 -I - "$1" "$work" <<'PY'
import hashlib, json, sys, tarfile, urllib.request
name, version = sys.argv[1].split("==")
info = json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{version}/json", timeout=60))
file = next(f for f in info["urls"] if f["packagetype"] == "sdist")
path = f"{sys.argv[2]}/{file['filename']}"
urllib.request.urlretrieve(file["url"], path)
if hashlib.sha256(open(path, "rb").read()).hexdigest() != file["digests"]["sha256"]:
    raise SystemExit(f"{name}: сумма не сошлась")
tarfile.open(path).extractall(sys.argv[2], filter="data")
PY
}
wheel() { uv tool run --python 3.12 cibuildwheel "$1" --only cp313-android_arm64_v8a --output-dir "$ready"; }

mkdir -p "$work/sdk/ndk" "$ready"
# cibuildwheel требует свою версию NDK и ставит её сам; подставляем ту, что уже есть
ln -sfn "$ndk" "$work/sdk/ndk/27.3.13750724"
sdk=$ANDROID_HOME

echo "== libffi"
fetch "https://github.com/libffi/libffi/releases/download/v$libffi/libffi-$libffi.tar.gz" "$libffi_sha" "$work/libffi.tar.gz"
if [ ! -f "$work/libffi/lib/libffi.a" ]; then
    tar xzf "$work/libffi.tar.gz" -C "$work"
    (cd "$work/libffi-$libffi" && CC=$clang AR=$tools/llvm-ar RANLIB=$tools/llvm-ranlib ./configure --host=aarch64-linux-android \
        --prefix="$work/libffi" --disable-shared --with-pic --disable-docs --disable-exec-static-tramp >/dev/null && make -j4 install >/dev/null)
fi

echo "== cffi"
sdist cffi==2.1.1 "$work/cffi-2.1.1"
ANDROID_HOME=$work/sdk CIBW_ENVIRONMENT="PKG_CONFIG_PATH=$work/libffi/lib/pkgconfig" wheel "$work/cffi-2.1.1"

echo "== rapidfuzz"
sdist rapidfuzz==4.0.1 "$work/rapidfuzz-4.0.1"
# с этой оптимизацией CMake зовёт компоновщик gold, которого в NDK больше нет
sed -i.bak 's/^set(CMAKE_INTERPROCEDURAL_OPTIMIZATION TRUE)/set(CMAKE_INTERPROCEDURAL_OPTIMIZATION FALSE)/' "$work/rapidfuzz-4.0.1/CMakeLists.txt"
ANDROID_HOME=$work/sdk wheel "$work/rapidfuzz-4.0.1"

echo "== pydantic-core"
sdist pydantic-core==2.50.5 "$work/pydantic_core-2.50.5"
fetch "$python_url" "$python_sha" "$work/python.tar.gz"
mkdir -p "$work/python" && tar xzf "$work/python.tar.gz" -C "$work/python"
rustup target add aarch64-linux-android
(cd "$work/pydantic_core-2.50.5" && ANDROID_HOME=$sdk ANDROID_API_LEVEL=24 PYO3_CROSS_LIB_DIR=$work/python/prefix/lib \
    CARGO_TARGET_AARCH64_LINUX_ANDROID_LINKER=$clang CC_aarch64_linux_android=$clang AR_aarch64_linux_android=$tools/llvm-ar \
    RUSTFLAGS="-C link-arg=-Wl,-z,max-page-size=16384" \
    uv tool run maturin build --release --target aarch64-linux-android -i python3.13 -o "$ready")
ls "$ready"
