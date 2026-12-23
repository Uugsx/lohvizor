#!/bin/sh
# dist/Lotvizor -> dist/Lotvizor-x86_64.AppImage. Нужен appimagetool в PATH.
set -eu
cd "$(dirname "$0")/.."
D=build/AppDir
rm -rf "$D"
mkdir -p "$D/usr"
cp -a dist/Lotvizor "$D/usr/lotvizor"
PYTHONPATH=src python -c "from lotvizor import icon; open('$D/lotvizor.png', 'wb').write(icon.png(256))"
printf '[Desktop Entry]\nType=Application\nName=Lotvizor\nExec=Lotvizor\nIcon=lotvizor\nCategories=Utility;\n' > "$D/lotvizor.desktop"
printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/usr/lotvizor/Lotvizor" "$@"\n' > "$D/AppRun"
chmod +x "$D/AppRun"
ARCH=x86_64 appimagetool "$D" dist/Lotvizor-x86_64.AppImage
