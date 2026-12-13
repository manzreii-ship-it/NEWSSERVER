INDODATA COLLECTOR V8.9 — RSS INCREMENTAL + PERMANENT CHECKPOINT

Fokus perubahan
- NEWS 100% menggunakan RSS/Atom penerbit. GDELT, Google News, Bing News, dan API pencarian berita dihapus dari jalur NEWS.
- Endpoint RSS dikenal dicoba lebih dahulu; jika gagal, sistem membaca homepage penerbit dan mencari tag link rel=alternate bertipe RSS/Atom/XML.
- Setiap item RSS diproses berurutan. Duplikat tidak menghentikan pemindaian.
- Pagination rel=next diikuti jika penerbit menyediakannya. Halaman yang berulang dideteksi agar tidak terjadi pagination loop.
- Jika feed tidak menyediakan pagination, sistem mencatat akhir dari item yang tersedia; RSS tidak dianggap arsip lengkap.
- Setiap feed memiliki checkpoint JSON permanen dan independen. Pada setiap sesi manual checkpoint diposisikan kembali ke halaman pertama agar item terbaru ditemukan, lalu halaman/offset disimpan saat sesi berjalan.
- Checkpoint menyimpan feed URL, GUID terakhir, URL terakhir, tanggal publikasi terakhir, waktu fetch/commit, status, jumlah tersimpan, halaman, offset, dan halaman yang dikunjungi.
- Anti-duplikat: DOI, URL canonical/URL ternormalisasi, GUID + feed URL, lalu judul + tanggal sebagai fallback. Unique constraint database tetap menjadi pengaman terakhir.
- Insert data dan update checkpoint dilakukan dalam transaksi PostgreSQL yang sama.
- Dashboard menampilkan jumlah feed, feed berhasil/gagal, item diperiksa, data baru, duplikat, feed URL, dan posisi feed.

Bagian lain
- OpenAlex Sources, OpenAlex Works, Crossref, alur rotasi, target global, dan pengambilan manual dipertahankan.
- Tidak ada scheduler, background task, atau pengambilan otomatis.
- DATABASE_URL tetap menggunakan database lama. Migrasi hanya menambah kolom/index; tidak menghapus tabel atau data.

Pemasangan
1. Backup database sebagai tindakan pencegahan.
2. Ganti file aplikasi dengan isi ZIP ini.
3. Pertahankan DATABASE_URL dan OPENALEX_API_KEY yang sudah ada.
4. Deploy ulang. Saat tombol MULAI PENGAMBILAN ditekan, migrasi kolom/index aman dijalankan otomatis.
5. Uji target kecil terlebih dahulu. Periksa feed URL dan status di dashboard.

Batas teknis
- Tidak semua domain selalu menyediakan RSS aktif. Endpoint yang dikenal dan auto-discovery dapat gagal jika penerbit mengubah feed, memblokir hosting, atau tidak lagi menyediakan RSS.
- RSS tidak memiliki standar pagination universal. Hanya rel=next resmi yang dapat diikuti. Tanpa pagination, sistem tidak dapat mengambil arsip yang tidak ditampilkan feed.
- Target dihitung dari data baru unik yang berhasil disimpan, bukan jumlah item diperiksa. Tidak ada jaminan target besar dapat dipenuhi dari jendela RSS.


V8.9.1 IMPORT FIX
- app.py now loads database.py explicitly from the same directory as app.py.
- Validates all required database functions and reports the exact missing function.
- database.py resolves schema.sql relative to its own file path, not the process working directory.
- No database reset, deletion, scheduler, or background scraping added. RSS-only news behavior is unchanged.
