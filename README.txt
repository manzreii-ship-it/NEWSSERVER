INDODATA COLLECTOR V8.1 — DEPLOYMENT FIX

PENTING: Paket ini sengaja menempatkan app.py, scraper.py, database.py, dan requirements.txt langsung di ROOT ZIP agar tidak keliru memilih file utama di folder bertingkat.

TEMUAN PEMERIKSAAN ZIP V8 YANG DIKIRIM
- scraper.py berisi tepat 35 entri NEWS_FEEDS.
- source_plan() membangun daftar berita dari NEWS_FEEDS.
- app.py menampilkan len(news_plan), jadi dengan kedua file ini dipasang bersama harus tampil 35 feed.
- Screenshot aplikasi yang hanya menampilkan 3 feed tidak berasal dari pasangan app.py + scraper.py di ZIP ini; kemungkinan deployment memakai file/folder/branch lain atau hanya sebagian file diganti.

PEMASANGAN
1. Backup database Neon.
2. Ekstrak ZIP ini.
3. Salin SEMUA file di dalam folder hasil ekstrak langsung ke ROOT repository GitHub yang dipakai Streamlit (bukan ke subfolder baru).
4. Pastikan app utama Streamlit adalah app.py di root repository.
5. Pastikan scraper.py dan database.py di root juga diganti dari ZIP yang sama. Jangan campur versi.
6. Commit dan push seluruh perubahan.
7. Di pengaturan Streamlit, periksa repository, branch, dan Main file path; gunakan app.py (root).
8. Restart/reboot app.
9. Pastikan judul menunjukkan V8.1 — Deployment Fix, build V8.1-35FEED-ROOT-20261213, dan daftar sumber menampilkan 35 feed.

DATABASE
- database.py dan schema.sql tetap disertakan.
- DATABASE_URL lama tetap digunakan; jangan jalankan penghapusan tabel. Backup tetap disarankan.
- Pertahankan Secrets secara aman. Jangan membagikan DATABASE_URL atau API key.

CATATAN
Paket ini memperbaiki kemasan/deployment dan menambahkan pemeriksaan agar konfigurasi 3-feed tidak terlihat seolah-olah 35-feed. Ini tidak menjamin semua endpoint RSS aktif; status koneksi hanya diketahui saat pengambilan manual. Pengambilan tetap hanya berjalan setelah tombol MULAI ditekan.
