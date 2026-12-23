# Status Sakala

Pemantau dari luar dan halaman status publik untuk [Sakala](https://sakala.dev). Pemeriksaannya berjalan di GitHub Actions dan halamannya di GitHub Pages, jadi keduanya tetap hidup saat server Sakala mati.

- Halaman status: https://gmedia.github.io/sakala-status/ (nanti pindah ke `status.sakala.dev`)
- Catatan insiden: [issue berlabel `status`](https://github.com/gmedia/sakala-status/issues?q=label%3Astatus)
- Kontak: [info@sakala.dev](mailto:info@sakala.dev)

Sakala dikelola GMEDIA - PT Media Sarana Data.

## Cara kerjanya

[Upptime](https://upptime.js.org) memeriksa alamat di `.upptimerc.yml`. Satu alamat baru dianggap mati setelah gagal tiga kali dalam satu pemeriksaan, dengan jeda 2 dan 10 detik. Saat itu Upptime membuka issue berlabel `status`, dan menutupnya sendiri setelah layanan pulih.

| Workflow      | Kapan                                | Tugas                                              |
| ------------- | ------------------------------------ | -------------------------------------------------- |
| `pantau.yml`  | Dijadwalkan tiap 5 menit             | Memeriksa layanan, lalu mengabari Telegram         |
| `data.yml`    | Empat kali sehari                    | Mencatat waktu respons dan menghitung ketersediaan |
| `halaman.yml` | Saat konfigurasi atau tampilan ubah  | Membangun dan menerbitkan halaman status           |
| `ci.yml`      | Saat script alert atau workflow ubah | Menguji script Telegram                            |

Jadwal 5 menit itu permintaan, bukan jaminan. Pada 23 Desember 2026, 11 dari 14 repository Upptime lain yang kami ukur hanya diperiksa sekitar tiap 6,7 jam (median), dan jeda terpanjangnya sekitar 26 jam. Selama hanya mengandalkan jadwal GitHub, jangan menganggap repository ini sebagai alert cepat.

Supaya benar-benar tiap 5 menit, `pantau.yml` perlu dipicu dari luar lewat `workflow_dispatch`, dari tempat yang tidak ikut mati bersama server Sakala, misalnya Cloudflare Workers Cron. Pemicunya butuh fine-grained token yang hanya berlaku untuk repository ini dengan izin Actions: read and write. Pemicu ini belum dipasang.

Pemeriksaan tidak membangunkan proyek pengguna yang sedang tidur. Yang diperiksa hanya layanan Sakala sendiri.

## Mengumumkan pemeliharaan

Jalankan perintah ini dengan waktu mulai dan selesai yang sesuai. `expectedDown` berisi slug dari `.upptimerc.yml` yang memang akan mati, dipisah koma.

```bash
nomor=$(gh issue create --repo gmedia/sakala-status \
  --title "Pemeliharaan database" \
  --label maintenance \
  --body "<!--
start: 2027-01-10T22:00:00+07:00
end: 2027-01-10T23:00:00+07:00
expectedDown: api, console
-->" | grep -oE '[0-9]+$')
gh issue lock "$nomor" --repo gmedia/sakala-status
gh issue comment "$nomor" --repo gmedia/sakala-status \
  --body "Console dan API tidak bisa dibuka selama pemeliharaan. Proyek yang sudah berjalan tidak terpengaruh."
```

Penjelasan ditulis sebagai komentar karena halaman status tidak menampilkan isi issue. Komentar hanya tampil kalau issue sudah dikunci dan penulisnya pengelola repository, supaya orang luar tidak bisa menulis di halaman status.

Setelah waktu `end` lewat, issue ditutup otomatis. Kalau pemeliharaan molor, ubah `end` sebelum waktunya lewat. Layanan yang masih mati setelah `end` dicatat sebagai gangguan dan dikabarkan ke Telegram.

## Mengumumkan insiden

Untuk gangguan yang terdeteksi otomatis, tulis perkembangannya sebagai komentar di issue yang sudah dibuka Upptime. Issue itu sudah terkunci, jadi komentarnya langsung tampil.

Untuk gangguan yang tidak terdeteksi, misalnya deploy macet, buka issue sendiri:

```bash
nomor=$(gh issue create --repo gmedia/sakala-status \
  --title "Deploy tertunda" --label status --body "" | grep -oE '[0-9]+$')
gh issue lock "$nomor" --repo gmedia/sakala-status
gh issue comment "$nomor" --repo gmedia/sakala-status --body "Deploy baru menunggu lebih lama dari biasanya. Kami sedang memeriksa antreannya."
```

Tutup issue itu setelah selesai. Insiden yang dibuka manual tidak dikirim ke Telegram dan tidak mengurangi angka ketersediaan.

## Saat alert datang

1. Buka layanan yang disebut di pesan dari jaringan lain, misalnya data seluler. Kalau terbuka, gangguannya mungkin hanya di jalur dari GitHub ke Indonesia.
2. Kalau memang mati, tangani dulu gangguannya.
3. Tulis satu komentar di issue insiden: apa yang terdampak dan kapan kabar berikutnya. Jangan menulis alamat server, nama pengguna, atau isi log.
4. Setelah pulih, issue tertutup sendiri dan pesan pulih menyusul. Tulis penyebabnya sebagai komentar.

Kalau topik Telegram sepi tetapi layanan jelas mati, buka [run terakhir workflow Pantau](https://github.com/gmedia/sakala-status/actions/workflows/pantau.yml). Jadwal GitHub bisa tertunda berjam-jam, atau pengirimannya gagal. Pemeriksaan bisa dijalankan sekarang juga dengan `gh workflow run pantau.yml --repo gmedia/sakala-status`. Kabar yang gagal terkirim dicoba lagi di run berikutnya.

## Menambah pemantau

Tambahkan satu blok di `sites` pada `.upptimerc.yml` lewat PR. Isi semua kolom seperti contoh yang ada, terutama `slug` dan batas waktunya. Jangan mengganti `slug` yang sudah dipakai, karena riwayatnya tersimpan dengan nama itu.

Pilih alamat yang ringan dan tidak membangunkan proyek tidur. URL di file ini bisa dibaca siapa saja, jadi jangan memasukkan alamat internal.

### Proyek kenari

Pemantau untuk satu proyek yang di-host di Sakala belum aktif, karena proyeknya belum ada. Yang perlu dibuat adalah situs statis di workspace admin tersendiri dengan `serving_mode=files`, sehingga tidak pernah tidur. Alamat yang direncanakan `https://status-canary.sakala.app`. Setelah alamat itu menjawab 200, aktifkan blok yang sudah disiapkan di `.upptimerc.yml`.

## Telegram

Kabar dikirim `alert/kirim_telegram.py` ke satu topik di grup privat. Script sendiri diperlukan karena notifikasi bawaan Upptime tidak bisa memilih topik. Tanpa secret, pemeriksaan dan halaman tetap berjalan.

Pasang token bot dari terminal. Perintah ini meminta nilainya tanpa menampilkannya, jadi token tidak masuk riwayat shell:

```bash
gh secret set TELEGRAM_BOT_TOKEN --repo gmedia/sakala-status
```

Lalu kirim pesan uji:

```bash
gh workflow run pantau.yml --repo gmedia/sakala-status -f uji_telegram=true
```

Kalau mengubah `alert/kirim_telegram.py`, perbarui juga checksum di `pantau.yml`. CI menolak kalau keduanya tidak cocok.

## Menguji

```bash
python3 -m unittest discover -s alert
```

Uji ini memakai server GitHub dan Telegram tiruan, jadi tidak butuh token.

Untuk membangun halaman di komputer sendiri, dengan Node.js 24:

```bash
git clone https://github.com/upptime/status-page site
git -C site checkout 7a5549f935bf73be827fe42b9bfe3bd61101ebbb
halaman/bangun.sh site
```

Untuk menguji jalur penuh, tambahkan pemantau sementara ke alamat staging, matikan layanan staging itu, dan tunggu issue serta pesan Telegram. Hapus pemantaunya setelah selesai.

## Memasang status.sakala.dev

Lakukan berurutan. Kalau domain diaktifkan sebelum record DNS ada, alamat github.io ikut tidak bisa dibuka.

1. Kalau bisa, minta owner organisasi memverifikasi `sakala.dev` di pengaturan Pages milik organisasi. Tanpa itu, ada celah singkat di antara langkah 2 dan 3 saat pengguna GitHub lain bisa mengklaim nama tersebut.
2. Pasang record DNS: `status`, jenis `CNAME`, isi `gmedia.github.io`, tanpa proxy Cloudflare.
3. Segera isi domainnya: `gh api -X PUT repos/gmedia/sakala-status/pages -f cname=status.sakala.dev`.
4. Di `.upptimerc.yml`, hapus `baseUrl` dan aktifkan `cname`. Perbarui juga alamat di README ini.
5. Setelah sertifikat terbit: `gh api -X PUT repos/gmedia/sakala-status/pages -F https_enforced=true`.

## Perawatan

- Semua action dikunci ke SHA. Dependabot membuka PR bulanan untuk pembaruannya.
- Kode halaman dikunci di `halaman.yml`. Kalau SHA-nya dinaikkan, `halaman/sakala.patch` mungkin perlu disesuaikan.
- Jangan memakai workflow bawaan Upptime (`setup.yml`, `update-template.yml`). Keduanya menimpa workflow di sini dan butuh personal access token.
- Kalau jadwal pernah dimatikan GitHub karena repository dianggap tidak aktif: `gh workflow enable pantau.yml --repo gmedia/sakala-status`, begitu juga `data.yml`.

## English

This repository monitors Sakala from outside its own servers and publishes the public status page. Upptime runs on GitHub Actions, incidents are GitHub issues labelled `status`, and the page is served by GitHub Pages. To report a problem with Sakala, email [info@sakala.dev](mailto:info@sakala.dev). The code is MIT licensed.
