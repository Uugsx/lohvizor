#!/usr/bin/env bash
# Собрать файлы релиза: по одному каждого вида. Чего-то нет: релиза не будет, неполный хуже позднего.
set -euo pipefail
parts=$1 out=$2
mkdir -p "$out"
for file in Lohvizor-Setup.exe Lohvizor-Apple-Silicon.dmg Lohvizor-Intel.dmg Lohvizor-x86_64.AppImage; do
  found=$(find "$parts" -type f -name "$file" -size +1M | sort -r | head -n 1)
  if [ -z "$found" ]; then echo "нет файла $file"; exit 1; fi
  cp "$found" "$out/$file"
done
