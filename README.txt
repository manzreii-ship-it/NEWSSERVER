INDODATA COLLECTOR V8.8 — RSS CHECKPOINT REOPEN

Perubahan utama:
- Mengganti pengambilan berita GDELT karena CSV V8.7.3 menunjukkan kegagalan koneksi berulang ke api.gdeltproject.org.
- Sumber berita sekarang memakai Google News RSS per-domain (query site:domain).
- Jika Google News RSS gagal atau tidak memberi item, sistem mencoba Bing News RSS.
- 18 domain/penerbit tetap dipertahankan.
- Checkpoint berita memakai identitas sumber baru (News RSS — ...); checkpoint lama GDELT tidak dihapus.
- Data lama, tabel database, dan DATABASE_URL tetap dipertahankan.
- Anti-duplikat database tetap aktif. Judul, URL, dan DOI yang sudah tersimpan tidak dihitung sebagai data baru.
- Ketika jendela RSS habis, cursor RSS dikosongkan (bukan ditandai DONE permanen). Pada sesi manual berikutnya sumber yang sama memeriksa kembali jendela berita terbaru; anti-duplikat mencegah penyimpanan ulang.
- Checkpoint API jurnal/artikel tetap permanen. Checkpoint RSS bersifat rolling-window: dilanjutkan saat jendela tersedia dan dibuka ulang setelah jendela habis.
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

Catatan migrasi V8.8:
- Checkpoint berita lama yang bernilai DONE dari V8.7.4 otomatis diperlakukan sebagai cursor kosong saat sumber berita dipanggil lagi.
- Checkpoint jurnal dan artikel tidak di-reset.
- Tidak ada tabel atau data lama yang dihapus.


V8.8 NEWS FIX:
- GDELT memakai watermark waktu per domain; sumber tidak diberi status DONE permanen hanya karena indeks sedang kosong.
- Google dan Bing menyimpan cursor terpisah agar cursor dari satu provider tidak dipakai pada provider lain.
- RSS diperlakukan sebagai fallback discovery window, bukan arsip historis.
- Kegagalan GDELT tidak menghapus checkpoint dan akan mengaktifkan fallback RSS.
- Target tetap menghitung hanya record baru unik yang berhasil disimpan.
