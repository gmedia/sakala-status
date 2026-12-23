#!/usr/bin/env python3
"""Kirim kabar gangguan ke topik Telegram.

Upptime punya notifikasi Telegram sendiri, tetapi tidak bisa mengirim ke topik
grup. Script ini membaca issue gangguan yang dibuat Upptime, mengirim kabar,
lalu menandai issue itu dengan label. Kalau pengiriman gagal, labelnya tidak
dipasang, jadi run berikutnya mencoba lagi.

Hanya issue buatan github-actions[bot] yang dibaca. Isi issue lain tidak pernah
ikut terkirim.
"""

import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

PEMBUAT = "github-actions[bot]"
LABEL_MULAI = "telegram-mulai"
LABEL_SELESAI = "telegram-selesai"
WIB = timezone(timedelta(hours=7), "WIB")
JENDELA_SELESAI = timedelta(hours=24)
POLA_TOKEN = re.compile(r"\d+:[A-Za-z0-9_-]{30,}")
POLA_JUDUL = re.compile(r"^\S+ (?P<nama>.+) (?P<jenis>is down|has degraded performance)$")
PERCOBAAN = 3


class KirimGagal(Exception):
    """Pesannya aman dicetak: tidak memuat token atau URL."""


def minta(url, data=None, headers=None, metode=None):
    isi = None if data is None else json.dumps(data).encode()
    permintaan = urllib.request.Request(
        url,
        data=isi,
        headers={"Content-Type": "application/json", **(headers or {})},
        method=metode,
    )
    with urllib.request.urlopen(permintaan, timeout=15) as jawaban:
        teks = jawaban.read()
        return json.loads(teks) if teks else None


class GitHub:
    def __init__(self, repo, token, base):
        self.akar = f"{base}/repos/{repo}/issues"
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "sakala-status",
        }

    def gangguan(self, kueri):
        issues = minta(f"{self.akar}?labels=status&per_page=100&{kueri}", headers=self.headers)
        return [i for i in issues if i["user"]["login"] == PEMBUAT and "pull_request" not in i]

    def tandai(self, nomor, label):
        """Dicoba ulang, karena tanpa label ini kabar yang sama terkirim lagi."""
        for ke in range(1, PERCOBAAN + 1):
            try:
                minta(f"{self.akar}/{nomor}/labels", {"labels": [label]}, self.headers)
                return
            except OSError:
                if ke == PERCOBAAN:
                    raise
                time.sleep(2**ke)


class Telegram:
    def __init__(self, token, chat_id, topik, base):
        self.url = f"{base}/bot{token}/sendMessage"
        self.tujuan = {"chat_id": chat_id, "message_thread_id": int(topik)}

    def kirim(self, teks):
        pesan = {
            **self.tujuan,
            "text": teks,
            "parse_mode": "HTML",
            "link_preview_options": {"is_disabled": True},
        }
        for ke in range(1, PERCOBAAN + 1):
            try:
                minta(self.url, pesan)
                return
            except urllib.error.HTTPError as galat:
                alasan = f"HTTP {galat.code}"
                try:
                    alasan += f": {json.load(galat).get('description', '')}"
                except ValueError:
                    pass
                if galat.code < 500 and galat.code != 429:
                    break
            except (OSError, ValueError) as galat:
                alasan = type(galat).__name__
            if ke < PERCOBAAN:
                time.sleep(2**ke)
        raise KirimGagal(alasan)


def waktu(teks):
    return datetime.fromisoformat(teks.replace("Z", "+00:00"))


def lama(durasi):
    menit = max(1, round(durasi.total_seconds() / 60))
    jam, menit = divmod(menit, 60)
    return " ".join(b for b in (f"{jam} jam" if jam else "", f"{menit} menit" if menit else "") if b)


def nama_layanan(issue):
    cocok = POLA_JUDUL.match(issue["title"])
    return (cocok["nama"], cocok["jenis"]) if cocok else (issue["title"], "is down")


def pesan_mulai(issue):
    nama, jenis = nama_layanan(issue)
    simbol, keadaan = ("🔴", "tidak bisa diakses") if jenis == "is down" else ("🟡", "melambat")
    mulai = waktu(issue["created_at"]).astimezone(WIB)
    return (
        f"{simbol} <b>{html.escape(nama)}</b> {keadaan} dari luar.\n"
        f"Tercatat {mulai:%d-%m-%Y %H.%M} WIB setelah tiga percobaan gagal.\n"
        f"Catatan insiden: {html.escape(issue['html_url'])}"
    )


def pesan_selesai(issue):
    nama, _ = nama_layanan(issue)
    durasi = waktu(issue["closed_at"]) - waktu(issue["created_at"])
    return (
        f"🟢 <b>{html.escape(nama)}</b> sudah pulih setelah sekitar {lama(durasi)}.\n"
        f"Catatan insiden: {html.escape(issue['html_url'])}"
    )


def belum(issue, label):
    return label not in {item["name"] for item in issue["labels"]}


def proses(github, telegram, sekarang):
    """Kirim semua kabar yang belum terkirim. Mengembalikan jumlah kegagalan."""
    batas = sekarang - JENDELA_SELESAI
    antrean = [
        (issue, LABEL_MULAI, pesan_mulai)
        for issue in github.gangguan("state=open")
        if belum(issue, LABEL_MULAI)
    ]
    antrean += [
        (issue, LABEL_SELESAI, pesan_selesai)
        for issue in github.gangguan(f"state=closed&since={batas:%Y-%m-%dT%H:%M:%SZ}")
        if belum(issue, LABEL_SELESAI) and waktu(issue["closed_at"]) >= batas
    ]
    gagal = 0
    for issue, label, susun in antrean:
        try:
            telegram.kirim(susun(issue))
        except KirimGagal as galat:
            gagal += 1
            print(f"::error::Issue #{issue['number']} gagal dikirim ke Telegram ({galat})")
            continue
        try:
            github.tandai(issue["number"], label)
        except OSError as galat:
            gagal += 1
            print(f"::error::Issue #{issue['number']} terkirim, tetapi gagal ditandai ({galat})")
            continue
        print(f"Issue #{issue['number']}: {label}")
    if not antrean:
        print("Tidak ada kabar baru.")
    return gagal


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not token:
        print("::notice::Secret TELEGRAM_BOT_TOKEN belum dipasang, kabar Telegram dilewati.")
        return 0
    if not POLA_TOKEN.fullmatch(token):
        print("::error::Bentuk TELEGRAM_BOT_TOKEN tidak seperti token bot. Pasang ulang secretnya.")
        return 1
    telegram = Telegram(
        token,
        os.environ["TELEGRAM_CHAT_ID"],
        os.environ["TELEGRAM_TOPIC_ID"],
        os.environ.get("TELEGRAM_API_URL", "https://api.telegram.org"),
    )
    if os.environ.get("KIRIM_UJI") == "true":
        try:
            telegram.kirim("🔵 Uji jalur kabar status Sakala. Tidak ada gangguan.")
        except KirimGagal as galat:
            print(f"::error::Pesan uji gagal dikirim ({galat})")
            return 1
        print("Pesan uji terkirim.")
    github = GitHub(
        os.environ["GITHUB_REPOSITORY"],
        os.environ["GH_TOKEN"],
        os.environ.get("GITHUB_API_URL", "https://api.github.com"),
    )
    return 1 if proses(github, telegram, datetime.now(timezone.utc)) else 0


if __name__ == "__main__":
    sys.exit(main())
