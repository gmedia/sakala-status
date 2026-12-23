"""Uji script lewat server HTTP tiruan untuk GitHub dan Telegram."""

import json
import os
import subprocess
import sys
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

SCRIPT = Path(__file__).with_name("kirim_telegram.py")
TOKEN = "123456:" + "contoh-token-palsu-untuk-pengujian"


def issue(nomor, judul="🛑 Console is down", label=(), tutup=None, pembuat="github-actions[bot]"):
    mulai = datetime.now(timezone.utc) - timedelta(minutes=30)
    if tutup:
        mulai = tutup - timedelta(minutes=12)
    bentuk = "%Y-%m-%dT%H:%M:%SZ"
    return {
        "number": nomor,
        "title": judul,
        "html_url": f"https://github.com/gmedia/sakala-status/issues/{nomor}",
        "user": {"login": pembuat},
        "labels": [{"name": n} for n in ("status", *label)],
        "created_at": mulai.strftime(bentuk),
        "closed_at": tutup.strftime(bentuk) if tutup else None,
        "state": "closed" if tutup else "open",
    }


class Tiruan(BaseHTTPRequestHandler):
    def balas(self, kode, isi):
        data = json.dumps(isi).encode()
        self.send_response(kode)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        keadaan = parse_qs(urlparse(self.path).query)["state"][0]
        self.balas(200, [i for i in self.server.issues if i["state"] == keadaan])

    def do_POST(self):
        isi = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path.endswith("/sendMessage"):
            self.server.jalur.append(self.path)
            self.server.percobaan += 1
            if self.server.kode_telegram:
                kode = self.server.kode_telegram.pop(0)
                if kode != 200:
                    return self.balas(kode, {"ok": False, "description": "ditolak"})
            self.server.terkirim.append(isi)
            return self.balas(200, {"ok": True})
        nomor = int(self.path.split("/")[-2])
        target = next(i for i in self.server.issues if i["number"] == nomor)
        target["labels"] += [{"name": n} for n in isi["labels"]]
        self.balas(200, target["labels"])

    def log_message(self, *_):
        pass


class UjiKirim(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Tiruan)
        self.server.issues, self.server.terkirim, self.server.kode_telegram = [], [], []
        self.server.jalur, self.server.percobaan = [], 0
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def jalankan(self, token=TOKEN, **env):
        alamat = f"http://127.0.0.1:{self.server.server_port}"
        hasil = subprocess.run(
            [sys.executable, str(SCRIPT)],
            env={
                "PATH": os.environ["PATH"],
                "PYTHONIOENCODING": "utf-8",
                "GITHUB_REPOSITORY": "gmedia/sakala-status",
                "GH_TOKEN": "x",
                "GITHUB_API_URL": alamat,
                "TELEGRAM_API_URL": alamat,
                "TELEGRAM_CHAT_ID": "-100123",
                "TELEGRAM_TOPIC_ID": "6",
                "TELEGRAM_BOT_TOKEN": token,
                **env,
            },
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        keluaran = hasil.stdout + hasil.stderr
        self.assertNotIn(TOKEN, keluaran)
        self.assertNotIn(TOKEN.split(":")[1], keluaran)
        return hasil.returncode, keluaran

    def test_gangguan_dikirim_sekali_ke_topik(self):
        self.server.issues = [issue(1)]
        self.assertEqual(self.jalankan()[0], 0)
        self.assertEqual(self.jalankan()[0], 0)
        self.assertEqual(len(self.server.terkirim), 1)
        pesan = self.server.terkirim[0]
        self.assertEqual((pesan["chat_id"], pesan["message_thread_id"]), ("-100123", 6))
        self.assertIn("<b>Console</b> tidak bisa diakses", pesan["text"])
        self.assertEqual(self.server.jalur, [f"/bot{TOKEN}/sendMessage"])

    def test_pulih_dikirim_sekali(self):
        self.server.issues = [
            issue(1, label=["telegram-mulai"], tutup=datetime.now(timezone.utc) - timedelta(minutes=3))
        ]
        self.jalankan()
        self.jalankan()
        self.assertEqual(len(self.server.terkirim), 1)
        self.assertIn("pulih setelah sekitar 12 menit", self.server.terkirim[0]["text"])

    def test_gangguan_lama_tidak_dikirim(self):
        self.server.issues = [issue(1, tutup=datetime.now(timezone.utc) - timedelta(days=2))]
        self.jalankan()
        self.assertEqual(self.server.terkirim, [])

    def test_issue_orang_lain_diabaikan(self):
        self.server.issues = [issue(1, judul="🛑 <b>Palsu</b> is down", pembuat="orang-lain")]
        self.jalankan()
        self.assertEqual(self.server.terkirim, [])

    def test_nama_di_escape(self):
        self.server.issues = [issue(1, judul="⚠️ A<b>&B has degraded performance")]
        self.jalankan()
        self.assertIn("<b>A&lt;b&gt;&amp;B</b> melambat", self.server.terkirim[0]["text"])

    def test_gagal_dicoba_lagi_di_run_berikutnya(self):
        self.server.issues = [issue(1), issue(2, judul="🛑 API is down")]
        self.server.kode_telegram = [400]
        kode, keluaran = self.jalankan()
        self.assertEqual(kode, 1)
        self.assertIn("Issue #1 gagal", keluaran)
        self.assertEqual(self.jalankan()[0], 0)
        self.assertEqual(len(self.server.terkirim), 2)

    def test_galat_server_dicoba_ulang(self):
        self.server.issues = [issue(1)]
        self.server.kode_telegram = [502]
        self.assertEqual(self.jalankan()[0], 0)
        self.assertEqual(self.server.percobaan, 2)

    def test_tanpa_secret_tetap_sukses(self):
        self.server.issues = [issue(1)]
        self.assertEqual(self.jalankan(token="")[0], 0)
        self.assertEqual(self.server.percobaan, 0)

    def test_token_rusak_ditolak_tanpa_dicetak(self):
        kode, keluaran = self.jalankan(token=TOKEN + "\n rusak")
        self.assertEqual(kode, 1)
        self.assertNotIn("rusak", keluaran)

    def test_spasi_di_ujung_token_dibuang(self):
        self.server.issues = [issue(1)]
        self.assertEqual(self.jalankan(token=TOKEN + "\n")[0], 0)

    def test_pesan_uji(self):
        self.assertEqual(self.jalankan(KIRIM_UJI="true")[0], 0)
        self.assertIn("Uji jalur", self.server.terkirim[0]["text"])


if __name__ == "__main__":
    unittest.main()
