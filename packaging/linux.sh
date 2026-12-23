#!/bin/sh
# dist/Lohvizor -> dist/Lohvizor-x86_64.AppImage. Нужен appimagetool в PATH.
set -eu
cd "$(dirname "$0")/.."
D=build/AppDir
rm -rf "$D"
mkdir -p "$D/usr"
cp -a dist/Lohvizor "$D/usr/lohvizor"
PYTHONPATH=src python -c "from lohvizor import icon; open('$D/lohvizor.png', 'wb').write(icon.png(256))"
printf '[Desktop Entry]\nType=Application\nName=Lot(h)vizor\nExec=Lohvizor\nIcon=lohvizor\nCategories=Utility;\n' > "$D/lohvizor.desktop"
printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lohvizor/Lohvizor" "$@"\n' > "$D/AppRun"
chmod +x "$D/AppRun"
ARCH=x86_64 appimagetool "$D" dist/Lohvizor-x86_64.AppImage
