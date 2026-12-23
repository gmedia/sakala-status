#!/usr/bin/env bash
# Bangun halaman status dari kode Upptime yang sudah di-checkout.
# Pemakaian, dari akar repository: halaman/bangun.sh <folder upptime/status-page>
# Folder itu harus berada tepat di bawah akar repository, karena Upptime
# membaca ../.upptimerc.yml.
set -euo pipefail

halaman="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$1"

git apply "$halaman/sakala.patch"
cp "$halaman"/assets/* static/
# Versi paket mengikuti package-lock.json milik Upptime. Script instalasi
# paket tidak dijalankan.
npm ci --ignore-scripts --no-audit --no-fund --loglevel=error
npm run export

hasil=__sapper__/export
grep -q '<html lang=id-ID' "$hasil/index.html"
grep -q 'GMEDIA - PT Media Sarana Data' "$hasil/index.html"
test -s "$hasil/404.html"
test -f "$hasil/sakala.css"
