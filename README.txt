INDODATA COLLECTOR V6

PENTING: backup Neon sebelum mengganti deployment. V6 tidak menghapus tabel/data lama.

FILE:
- app.py: antarmuka Streamlit; proses hanya berjalan setelah tombol MULAI.
- scraper.py: adapter OpenAlex, Crossref, ANTARA RSS.
- database.py: penyimpanan batch, anti-duplikat, checkpoint, migrasi aman.
- schema.sql: tabel dan indeks.
- requirements.txt: dependensi.

STREAMLIT SECRETS (format TOML):
DATABASE_URL = "postgresql://..."
OPENALEX_API_KEY = "API_KEY_BARU"
CROSSREF_MAILTO = "email-operator@example.com" # opsional

KEAMANAN:
API key OpenAlex yang pernah tampak di screenshot harus dicabut/revoke. Buat key baru dan simpan hanya di Secrets. Jangan tempel key ke source code atau chat.

INSTALASI:
1. Backup database Neon.
2. Ganti file aplikasi deployment dengan SELURUH file V6 (jangan campur app.py/database.py/scraper.py antar versi).
3. Pastikan working directory berisi schema.sql.
4. Pertahankan DATABASE_URL lama. Tambahkan OPENALEX_API_KEY baru. CROSSREF_MAILTO opsional.
5. Restart/reboot aplikasi, lalu klik 'Periksa / siapkan database'.
6. Tes target 100 dahulu. Periksa Detail kegagalan bila ada sumber merah.

PERILAKU:
- Tidak ada scheduler, background task, atau pengambilan terjadwal.
- Klik MULAI menjalankan rotasi sumber sampai target data baru tercapai atau semua sumber pada sesi itu gagal/habis.
- Duplikat DOI/URL/hash dilewati dan tidak dihitung.
- Checkpoint hanya diperbarui setelah fetch dan penyimpanan berhasil.
- Sumber gagal dilewati untuk sesi berjalan dan dicoba lagi pada klik MULAI berikutnya.
- ANTARA RSS adalah feed bergulir, bukan arsip lengkap; data lama dideduplikasi.
- OpenAlex Sources menghasilkan metadata jurnal, bukan artikel jurnal. OpenAlex Works dan Crossref menghasilkan metadata karya/artikel.

BATASAN:
V6 belum dapat menjamin 15.000 data baru selalu tersedia. Hasil bergantung pada kuota, akses API, isi feed, checkpoint, dan jumlah rekaman unik yang tersedia. Tes nyata di deployment dan Neon tetap diperlukan.
