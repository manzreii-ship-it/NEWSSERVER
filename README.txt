INDODATA COLLECTOR V8.3
Tiga feed ANTARA yang berulang kali berstatus Habis dihapus. Total feed berita yang diharapkan: 32.

INDODATA COLLECTOR V8.2 — RUNTIME SOURCE DIAGNOSTIC

ISI ZIP INI SUDAH DIRATAKAN: app.py, scraper.py, database.py, requirements.txt,
schema.sql dan NEWS_SOURCES.txt berada langsung di ROOT ZIP. Jangan upload folder
pembungkus tambahan.

TEMUAN DARI ZIP V8.1 YANG DIUNGGAH
- scraper.py di ZIP tersebut berisi 32 entri NEWS_FEEDS setelah menghapus tiga feed ANTARA yang selalu habis.
- source_plan() membangun daftar berita dari NEWS_FEEDS.
- Karena itu, screenshot runtime yang menyatakan 3 feed berarti Streamlit mengimpor
  scraper.py LAIN atau deployment menunjuk repository/branch/folder yang berbeda.
- V8.2 menampilkan path file scraper.py yang benar-benar dimuat, jumlah feed, dan
  fingerprint SHA256 singkat untuk membantu menemukan file yang salah.

PEMASANGAN
1. Backup database Neon.
2. Ekstrak ZIP ini.
3. Salin SEMUA ISI ZIP langsung ke ROOT repository GitHub yang dipakai Streamlit.
   Jangan masukkan folder pembungkus dan jangan hanya mengganti app.py.
4. Pastikan app.py, scraper.py, database.py, schema.sql berada berdampingan di root.
5. Streamlit Settings > General: periksa repository dan branch yang benar.
6. Main file path harus app.py (root), bukan file app.py di subfolder lain.
7. Commit dan push semua file, lalu reboot app.
8. Di aplikasi, periksa baris "Runtime scraper: ...". Path harus menunjuk scraper.py
   yang baru dipasang dan jumlah feed harus 32.

DATABASE
- Tetap gunakan DATABASE_URL yang sudah ada.
- Jangan hapus tabel, jangan reset checkpoint.
- Simpan API key hanya di Streamlit Secrets; jangan kirim ke chat.

PENGAMBILAN
- Tetap manual: hanya berjalan setelah tombol MULAI.
- Setiap RSS feed diperiksa bergantian; RSS adalah jendela berita terbaru, bukan arsip.
- Feed yang tidak valid/gagal akan dicatat; jangan menganggap feed gagal sebagai habis.
