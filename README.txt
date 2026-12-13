INDODATA COLLECTOR V8.7.4 — RSS NETWORK FAILOVER

Perubahan utama:
- Mengganti pengambilan berita GDELT karena CSV V8.7.3 menunjukkan kegagalan koneksi berulang ke api.gdeltproject.org.
- Sumber berita sekarang memakai Google News RSS per-domain (query site:domain).
- Jika Google News RSS gagal atau tidak memberi item, sistem mencoba Bing News RSS.
- 18 domain/penerbit tetap dipertahankan.
- Checkpoint berita memakai identitas sumber baru (News RSS — ...); checkpoint lama GDELT tidak dihapus.
- Data lama, tabel database, dan DATABASE_URL tetap dipertahankan.
- Anti-duplikat database tetap aktif. Judul, URL, dan DOI yang sudah tersimpan tidak dihitung sebagai data baru.
- Jika item terakhir sudah keluar dari jendela RSS, sistem mencari item yang lebih baru dari watermark; tumpang tindih tetap ditangani anti-duplikat.
- Pengambilan tetap MANUAL melalui tombol MULAI PENGAMBILAN. Tidak ada scheduler, background task, Cloud Function, atau server tambahan.

Catatan:
- Google/Bing RSS adalah indeks berita, bukan arsip lengkap seluruh artikel. Jumlah hasil per feed dibatasi penyedia; target batch adalah target data baru, bukan jaminan.
- RSS biasanya memberikan judul, tautan, tanggal, dan ringkasan. Sistem tidak mengunduh isi penuh artikel.
- Jika kedua penyedia tidak dapat diakses dari hosting, log akan menampilkan kedua error sehingga masalah jaringan/hosting dapat dibedakan.
- Karena sumber berita berganti, checkpoint baru dimulai dari feed RSS. Data yang sudah ada tetap aman dan anti-duplikat mencegah penyimpanan ulang.

Pemasangan:
1. Unduh ZIP ini dan ganti file proyek dengan isinya.
2. Pertahankan DATABASE_URL dan secrets yang sudah ada.
3. Deploy ulang, lalu tekan MULAI PENGAMBILAN secara manual.
