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

echo "== lxml"
# готовая lxml у Chaquopy тянет libxml2, которая не запускается на телефонах с 16-КБ страницами памяти
fetch https://ftp.gnu.org/pub/gnu/libiconv/libiconv-1.18.tar.gz 3b08f5f4f9b4eb82f151a7040bfd6fe6c6fb922efe4b1659c66ea933276965e8 "$work/libiconv.tar.gz"  # windows-1251 и другие старые кодировки
fetch https://download.gnome.org/sources/libxml2/2.14/libxml2-2.14.6.tar.xz 7ce458a0affeb83f0b55f1f4f9e0e55735dbfc1a9de124ee86fb4a66b597203a "$work/libxml2.tar.xz"
fetch https://download.gnome.org/sources/libxslt/1.1/libxslt-1.1.43.tar.xz 5a3d6b383ca5afc235b171118e90f5ff6aa27e9fea3303065231a6d403f0183a "$work/libxslt.tar.xz"
if [ ! -f "$work/xml/lib/libexslt.a" ]; then
    tar xf "$work/libiconv.tar.gz" -C "$work" && tar xf "$work/libxml2.tar.xz" -C "$work" && tar xf "$work/libxslt.tar.xz" -C "$work"
    export CC=$clang AR=$tools/llvm-ar RANLIB=$tools/llvm-ranlib STRIP=$tools/llvm-strip CFLAGS="-O2 -fPIC"
    (cd "$work/libiconv-1.18" && ./configure --host=aarch64-linux-android --prefix="$work/xml" --disable-shared --enable-static --with-pic --disable-nls \
        >/dev/null && make -j4 install >/dev/null)
    (cd "$work/libxml2-2.14.6" && ./configure --host=aarch64-linux-android --prefix="$work/xml" --disable-shared --with-pic \
        --without-python --without-lzma --with-iconv="$work/xml" --with-zlib --without-readline >/dev/null && make -j4 install >/dev/null)
    (cd "$work/libxslt-1.1.43" && ./configure --host=aarch64-linux-android --prefix="$work/xml" --disable-shared --with-pic \
        --without-python --without-crypto --without-plugins --with-libxml-prefix="$work/xml" >/dev/null && make -j4 install >/dev/null)
    # lxml ставит -liconv раньше -lxml2, и компоновщик её не находит: кладём таблицы внутрь libxml2
    (cd "$work/xml/lib" && printf 'create all.a\naddlib libxml2.a\naddlib libiconv.a\nsave\nend\n' | "$tools/llvm-ar" -M && mv all.a libxml2.a)
    unset CC AR RANLIB STRIP CFLAGS
fi
sdist lxml==6.2.1 "$work/lxml-6.2.1"
# сборщик притворяется Android, и оболочку иначе ищут в /system/bin/sh
grep -q 'executable="/bin/sh"' "$work/lxml-6.2.1/setupinfo.py" || sed -i.bak 's/shell=True/shell=True, executable="\/bin\/sh"/' "$work/lxml-6.2.1/setupinfo.py"
ANDROID_HOME=$work/sdk CIBW_ENVIRONMENT="XML2_CONFIG=$work/xml/bin/xml2-config XSLT_CONFIG=$work/xml/bin/xslt-config" wheel "$work/lxml-6.2.1"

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
