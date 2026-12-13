INDODATA COLLECTOR V7

Perubahan utama:
- Menambahkan 35 feed berita dari penerbit Indonesia.
- Semua feed berita dicoba dalam satu sesi manual; kegagalan satu feed tidak menghentikan feed berikutnya.
- Memperbaiki pembacaan RSS: tidak memakai offset indeks yang rawan melewatkan berita saat feed bergeser.
- Setiap sesi membaca jendela terbaru RSS; anti-duplikat database mencegah data lama dihitung ulang.
- Respons HTML/non-RSS tidak lagi dianggap sebagai feed kosong; ditampilkan sebagai error.
- Metadata feed mendukung summary, description, content, link, dan id.
- Tetap mempertahankan PostgreSQL, data lama, checkpoint, dan perhitungan target berdasarkan data unik yang berhasil disimpan.
- Tetap manual-only: tidak ada scheduler atau background collection.

Pemasangan:
1. Backup database Neon.
2. Ganti seluruh file aplikasi dengan isi folder ini; jangan mencampur file versi lama.
3. Pertahankan DATABASE_URL dan OPENALEX_API_KEY di Streamlit Secrets.
4. Jalankan aplikasi, tekan Periksa / siapkan database, lalu tes target 100.

PENTING:
- RSS adalah feed berita terbaru dengan jumlah entri terbatas, bukan arsip lengkap. Menambahkan banyak feed memperluas cakupan, tetapi tidak menjamin target besar tercapai hanya dari RSS.
- Beberapa penerbit dapat mengubah atau menonaktifkan URL feed sewaktu-waktu. Status dan pesan error tiap feed ditampilkan dalam laporan.
- Feed yang berhasil diparse tetapi kosong ditandai Habis untuk sesi tersebut. Feed yang gagal diakses dicatat Gagal dan akan dicoba lagi saat pengguna menekan MULAI pada sesi berikutnya.
- Belum dilakukan uji koneksi live terhadap deployment Streamlit atau database Neon pengguna. Uji sintaks Python dilakukan sebelum distribusi.
