INDODATA COLLECTOR V8.9.2 — RSS INCREMENTAL + MULTI-IDENTITY DEDUP

NEWS 100% menggunakan RSS/Atom penerbit. Tidak memakai GDELT, Google News, Bing News, atau API pencarian berita.

Perbaikan V8.9.2:
- Anti-duplikat lintas versi lebih kuat: DOI, URL/canonical URL normalisasi, GUID+feed, dan judul+tanggal publikasi.
- Kolom identitas lama di-backfill tanpa menghapus data lama.
- Checkpoint dan insert artikel tetap disimpan dalam transaksi yang sama.
- Feed yang gagal mendapat satu retry tambahan dalam sesi manual.
- Scraping hanya berjalan saat tombol MULAI PENGAMBILAN ditekan.
- Tidak ada scheduler/background scraping.

Pemasangan:
1. Backup database Neon.
2. Upload/ganti file proyek dengan seluruh isi ZIP ini pada folder/repository yang sama.
3. Pertahankan DATABASE_URL, OPENALEX_API_KEY, dan CROSSREF_MAILTO (jika digunakan).
4. Deploy ulang.
5. Jalankan target kecil (100) untuk uji pertama.

Migrasi database otomatis menambah kolom dan index serta mengisi kunci identitas untuk data lama. Tidak menghapus tabel atau baris.

Batasan: RSS hanya menyediakan item yang dipublikasikan feed. Jika feed tidak menyediakan arsip/pagination, scraper tidak dapat mengambil artikel lama yang tidak ditampilkan. Target adalah jumlah INSERT baru unik, bukan jumlah item yang diperiksa.

Lihat AUDIT_V8_9_2.txt untuk cakupan pemeriksaan dan batas validasi.


MODE NEWS NEW-ONLY (V8.9.3)
- RSS item metadata tetap perlu dibaca untuk mengetahui item baru dari penerbit.
- Sebelum proses penyimpanan, setiap item dibandingkan dengan identitas permanen di database (DOI, URL, GUID+feed, title+date, dan fallback judul).
- Item yang sudah dikenal dilewati sebelum insert. Isi halaman artikel lama tidak diunduh oleh scraper RSS ini.
- Hanya artikel baru yang diteruskan ke penyimpanan; unique checks database tetap menjadi perlindungan terakhir.
- Batas berita mengikuti jumlah item yang benar-benar disediakan feed RSS penerbit.


V8.9.4 PATCH: PostgreSQL nullable parameter typing fixed with explicit ::text casts; Streamlit Secrets are bridged to environment variables before imports; legacy RSS GUID index is non-unique to prevent migration failure. Existing data is preserved.

PATCH V8.9.7:
Jika scan RSS sudah selesai, klik MULAI PENGAMBILAN pada sesi manual berikutnya akan memeriksa ulang halaman RSS terbaru untuk mendeteksi berita baru. Item lama tidak dimasukkan ulang karena pemeriksaan identitas database. RSS rolling window bukan arsip; tanpa pagination/arsip resmi, berita di luar jendela feed tidak dapat diambil.
Lihat CHANGELOG_V8_9_7.txt.
