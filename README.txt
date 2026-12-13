INDODATA COLLECTOR V8.7 — GDELT INCREMENTAL NEWS + 200 NEW PER SOURCE

PENTING
- Menggunakan DATABASE_URL Neon yang sudah ada. Jangan ganti URL database.
- Tidak menghapus data lama atau tabel checkpoint.
- Tidak ada scheduler/background job. Proses hanya berjalan setelah tombol MULAI PENGAMBILAN ditekan.
- Ukuran batch 200 adalah target 200 DATA BARU unik per sumber; duplikat dilewati dan sistem melanjutkan halaman berikutnya selama indeks menyediakan data.
- Tidak ada scraper yang dapat menjamin 200 data baru dari setiap penerbit pada setiap sesi. Jika sumber tidak memiliki 200 hasil baru yang tersedia, aplikasi melaporkan jumlah aktual dan mempertahankan checkpoint; data tidak dibuat-buat.

PERUBAHAN V8.7
1. Mengganti daftar RSS berita bermasalah/rolling-window dengan GDELT DOC ArtList per-domain.
2. 18 domain berita mempunyai checkpoint independen.
3. Cursor maju berdasarkan waktu artikel tertua/terbaru yang diproses; overflow respons disimpan sebagai pending di checkpoint agar tidak hilang.
4. Respons kosong tidak ditandai permanen DONE; sesi manual berikutnya mencoba lagi dari watermark.
5. Retry dan backoff untuk HTTP 429/kegagalan jaringan. Jeda minimum sekitar 5 detik antar permintaan GDELT untuk mengurangi risiko rate limit.
6. Tiap sumber berusaha mengumpulkan sampai 200 data baru unik, bukan hanya 200 kandidat.
7. Anti-duplikat DOI, URL ternormalisasi, URL tanpa tracking/query, dan hash identitas.
8. OpenAlex/Crossref tetap memakai checkpoint API sebelumnya.

PEMASANGAN
1. Backup Neon terlebih dahulu.
2. Ganti file proyek dengan seluruh isi ZIP ini.
3. Pertahankan DATABASE_URL. OPENALEX_API_KEY tetap diperlukan untuk OpenAlex.
4. Commit/push dan reboot aplikasi.
5. Tekan Periksa/siapkan database, lalu MULAI PENGAMBILAN.

BATASAN TEKNIS
GDELT mengembalikan metadata dan tautan artikel, bukan isi lengkap. Cakupan bergantung pada artikel yang berhasil diindeks GDELT; HTTP 429, perubahan API, atau artikel yang tidak terindeks tetap mungkin terjadi. CSV laporan adalah sumber kebenaran jumlah yang benar-benar tersimpan.
