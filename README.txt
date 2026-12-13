INDODATA COLLECTOR V8.6 — TRUE INCREMENTAL CHECKPOINT

PERUBAHAN UTAMA
- Setiap sumber membaca checkpoint miliknya sendiri dari scraping_checkpoints.
- OpenAlex melanjutkan cursor API yang disimpan setelah batch berhasil disimpan.
- Crossref melanjutkan next-cursor API yang disimpan setelah batch berhasil disimpan.
- RSS menyimpan cursor item terakhir (link + tanggal) per feed dan melanjutkan setelah item tersebut pada sesi manual berikutnya.
- Checkpoint RSS tidak direset ke 0 ketika jendela feed habis.
- Sumber gagal tidak memajukan checkpoint; hanya dilewati untuk sesi berjalan.
- Checkpoint dan data diperbarui dalam transaksi penyimpanan yang sama.
- Batch default 200; OpenAlex mengambil dua halaman 100, Crossref meminta 200, RSS mengambil sampai 200 jika feed menyediakan.
- Anti-duplikat DOI/URL tetap aktif; data lama tidak dihapus.
- Tidak ada scheduler/background scraping; hanya tombol MULAI PENGAMBILAN.

BATASAN RSS YANG PERLU DIPAHAMI
RSS tidak memiliki standar pagination arsip yang berlaku untuk semua penerbit. V8.6 melanjutkan item berikutnya selama cursor terakhir masih ada di feed. Jika penerbit menggulung/menghapus item lama dari jendela RSS, V8.6 mencoba fallback berdasarkan tanggal. Jika item sudah hilang dan tidak memiliki tanggal, sumber akan menunggu/berhenti pada sesi itu daripada mengulang batch dari awal. Untuk mengambil arsip yang lebih tua, penerbit harus menyediakan endpoint arsip/API pagination.

PEMASANGAN
1. Backup database Neon.
2. Ekstrak ZIP dan ganti file proyek aplikasi dengan seluruh isi ZIP.
3. Pertahankan DATABASE_URL, OPENALEX_API_KEY, dan CROSSREF_MAILTO.
4. Pastikan app.py berada di root proyek, lalu commit/push dan reboot.
5. Klik Periksa / siapkan database. Migrasi aman; tidak ada DROP/TRUNCATE/reset checkpoint.
6. Jalankan manual melalui MULAI PENGAMBILAN.

CATATAN KOMPATIBILITAS
Tabel scraping_checkpoints V8.5 digunakan kembali. Checkpoint API lama tetap dipakai. Untuk RSS, cursor lama berupa '0' tidak dapat menunjukkan item terakhir yang pernah diproses; sesi pertama V8.6 dapat membaca jendela RSS saat ini sekali untuk membentuk cursor baru, lalu sesi berikutnya melanjutkan dari sana.
