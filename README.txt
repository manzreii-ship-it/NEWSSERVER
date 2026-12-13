INDODATA COLLECTOR V8.5 — BATCH 200 & DEDUP FIX

PERBAIKAN
- Batch default 200 kandidat per sumber pada setiap putaran.
- OpenAlex mengambil beberapa halaman API (maksimal 100 per halaman) agar batch 200 benar-benar dapat dipenuhi dalam satu giliran sumber.
- Crossref dapat meminta hingga 200 record per giliran.
- RSS mengambil sampai 200 item jika feed memang menyediakan sebanyak itu; RSS tidak menjamin 200 item atau arsip lama.
- Dedup menggunakan DOI dan URL kanonis. Judul saja tidak lagi menolak record yang mempunyai URL/DOI berbeda, untuk mengurangi false-positive pada judul yang kebetulan sama.
- Duplikat URL/DOI tetap dilewati; data lama tidak dihapus.
- Database Neon lama tetap dipakai. Tidak ada DROP TABLE, TRUNCATE, penghapusan data, atau reset massal checkpoint.
- Pengambilan tetap manual melalui tombol MULAI PENGAMBILAN; tidak ada scheduler/background task.

CATATAN HASIL CSV V8.4
- Jurnal: 200 diperiksa, 199 baru, 1 duplikat.
- Artikel: 200 diperiksa, 195 baru, 5 duplikat.
- Berita: 1.078 diperiksa, 3 baru, 1.075 duplikat.
- Artinya bottleneck utama pada sesi tersebut adalah feed berita yang hampir seluruh item-nya sudah tercatat di database atau terdeteksi sama berdasarkan URL. Batch 200 meningkatkan jumlah kandidat yang diminta, tetapi tidak dapat menciptakan berita baru jika feed hanya menyajikan item lama/terbatas.

PEMASANGAN
1. Backup database Neon.
2. Ekstrak ZIP; semua file berada langsung di root ZIP.
3. Ganti file proyek aplikasi dengan seluruh isi ZIP.
4. Pastikan Main file path adalah app.py di root dan branch/repository benar.
5. Pertahankan DATABASE_URL Neon yang sekarang, OPENALEX_API_KEY, dan CROSSREF_MAILTO (jika digunakan).
6. Commit/push lalu reboot aplikasi.
7. Klik Periksa / siapkan database. Migrasi aman mempertahankan data lama.
8. Jalankan pengambilan manual.

FILE: app.py, scraper.py, database.py, requirements.txt, schema.sql, NEWS_SOURCES.txt
