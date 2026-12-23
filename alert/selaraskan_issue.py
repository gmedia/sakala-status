#!/usr/bin/env python3
"""Samakan issue gangguan dengan status terakhir di folder history/.

Upptime hanya membuka atau menutup issue saat status berubah. Kalau langkah itu
gagal, atau perubahan terjadi selama pemeliharaan, issue-nya tidak pernah
menyusul. Tanpa issue, tidak ada kabar Telegram. Script ini dijalankan setelah
Upptime dan memperbaiki selisihnya.
"""

import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from kirim_telegram import GitHub, minta, waktu  # noqa: E402

JUDUL = {"down": "🛑 {} is down", "degraded": "⚠️ {} has degraded performance"}
KOLOM_PEMELIHARAAN = {"down": "expectedDown", "degraded": "expectedDegraded"}


def baca_status(folder):
    """Hanya layanan yang masih dipantau, sesuai summary.json dari Upptime."""
    ringkasan = folder / "summary.json"
    if not ringkasan.exists():
        return
    for situs in json.loads(ringkasan.read_text(encoding="utf-8")):
        berkas = folder / f"{situs['slug']}.yml"
        if not berkas.exists():
            continue
        cocok = re.search(r"^status: (\w+)$", berkas.read_text(encoding="utf-8"), re.M)
        if cocok:
            yield situs["slug"], situs["name"], cocok[1]


def waktu_pemeliharaan(teks):
    """Tanpa zona waktu dibaca sebagai UTC, sama seperti Upptime di GitHub."""
    hasil = waktu(teks)
    return hasil if hasil.tzinfo else hasil.replace(tzinfo=timezone.utc)


def sedang_dipelihara(isi, status, slug, sekarang):
    """Baca metadata pemeliharaan dengan format yang sama seperti Upptime."""
    blok = re.search(r"<!--(.*?)-->", isi or "", re.S)
    if not blok:
        return False
    data = dict(re.findall(r"^\s*(\w+):[ \t]*(\S.*?)\s*$", blok[1], re.M))
    try:
        mulai, selesai = (waktu_pemeliharaan(data[kunci]) for kunci in ("start", "end"))
    except (KeyError, ValueError):
        return False
    return mulai <= sekarang <= selesai and slug in re.split(r"\s*,\s*", data.get(KOLOM_PEMELIHARAAN[status], ""))


def selaraskan(github, folder, sekarang):
    pemeliharaan = minta(
        f"{github.akar}?labels=maintenance&state=open&per_page=100", headers=github.headers
    )
    terbuka = github.gangguan("state=open")
    for slug, nama, status in baca_status(folder):
        cocok = [i for i in terbuka if slug in {label["name"] for label in i["labels"]}]
        if status in JUDUL and not cocok:
            if any(sedang_dipelihara(i["body"], status, slug, sekarang) for i in pemeliharaan):
                continue
            issue = minta(
                github.akar,
                {
                    "title": JUDUL[status].format(nama),
                    "body": "Status terakhir tercatat bermasalah, tetapi catatan insidennya belum ada.",
                    "labels": ["status", slug],
                },
                github.headers,
            )
            cocok = [issue]
            print(f"::warning::{nama}: issue #{issue['number']} dibuka menyusul.")
        for issue in cocok:
            alamat = f"{github.akar}/{issue['number']}"
            if not issue["locked"]:
                minta(f"{alamat}/lock", {}, github.headers, "PUT")
            if status == "up":
                minta(alamat, {"state": "closed"}, github.headers, "PATCH")
                print(f"::warning::{nama}: issue #{issue['number']} ditutup menyusul.")


def main():
    github = GitHub(
        os.environ["GITHUB_REPOSITORY"],
        os.environ["GH_TOKEN"],
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
    selaraskan(github, Path("history"), datetime.now(timezone.utc))


if __name__ == "__main__":
    main()
