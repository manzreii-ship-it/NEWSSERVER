INDODATA COLLECTOR V8.4 — IMPROVED DEDUP & RSS RETRY

PERBAIKAN
- DATABASE_URL Neon lama tetap digunakan.
- Tidak ada DROP TABLE, TRUNCATE, penghapusan data, atau reset massal checkpoint.
- Normalisasi URL mengabaikan fragment dan parameter pelacakan umum (utm_*, fbclid, gclid, dll.).
- DOI dinormalisasi; dedup judul ditambahkan dalam kategori yang sama.
- RSS adalah snapshot berjalan: diperiksa sekali per sesi manual, dicoba lagi pada sesi manual berikutnya.
- Error sumber hanya dilewati untuk sesi saat ini; tidak diberi checkpoint DONE sehingga dicoba ulang pada sesi berikutnya.
- Pengambilan hanya berjalan setelah tombol MULAI PENGAMBILAN ditekan. Tidak ada scheduler/background task.

BATAS TARGET
Target menghitung data baru yang berhasil disimpan pada sesi itu. RSS bukan arsip lengkap; sumber yang hanya menyediakan jendela terbaru tidak menjamin 15.000 data. Sistem melaporkan hasil aktual, bukan membuat data palsu.

PEMASANGAN
1. Backup database Neon.
2. Ekstrak ZIP; semua file berada langsung di root ZIP.
3. Ganti file proyek GitHub yang dipakai Streamlit dengan seluruh isi ZIP.
4. Pastikan Main file path app.py di root dan branch/repository benar.
5. Pertahankan DATABASE_URL Neon yang sekarang; jangan buat database baru.
6. Pertahankan OPENALEX_API_KEY dan CROSSREF_MAILTO (jika digunakan) di Streamlit Secrets.
7. Commit/push lalu reboot aplikasi.
8. Klik Periksa / siapkan database. Migrasi hanya menambah indeks aman dan mempertahankan data lama.
9. Jalankan pengambilan manual.

FILE: app.py, scraper.py, database.py, requirements.txt, schema.sql, NEWS_SOURCES.txt
