INDODATA COLLECTOR V5

CARA PEMASANGAN
1. Backup database Neon terlebih dahulu.
2. Ganti source code aplikasi dengan isi folder ini.
3. Pertahankan DATABASE_URL yang sudah dipakai. Jangan membuat database baru.
4. Tambahkan OPENALEX_API_KEY pada Secrets agar OpenAlex dapat melanjutkan cursor lintas halaman. OpenAlex saat ini mensyaratkan API key untuk cursor paging setelah halaman pertama; key gratis tersedia melalui akun OpenAlex.
5. Opsional: tambahkan CROSSREF_MAILTO berisi email kontak valid agar memakai polite pool Crossref.
6. Install requirements.txt dan jalankan Streamlit seperti biasa.
7. Klik tombol Periksa / siapkan database satu kali, lalu tes target 100.

PENTING
- Tidak ada scheduler, background job, atau pengambilan otomatis. Hanya berjalan saat tombol MULAI ditekan.
- Data lama dan checkpoint tidak dihapus.
- RSS adalah feed berita terbaru bergulir, bukan arsip lengkap. V5 membaca ulang feed pada sesi manual berikutnya dan melewatkan item lama melalui anti-duplikat.
- OpenAlex cursor lama dipertahankan; jangan hapus checkpoint. Masukkan API key agar cursor tersebut dapat diteruskan.
- Jika sumber gagal, sumber itu dicatat dan dilewati untuk sesi tersebut; sumber lain tetap diproses.
- Target menghitung hanya data baru unik yang berhasil disimpan. Jika sumber habis/gagal sebelum target, aplikasi melaporkan kekurangannya, tidak mengarang data.
- Uji sintaks lokal bukan pengganti uji koneksi Neon/API di deployment pengguna.


V5 FIX: timeout dan retry dipersingkat agar sumber gagal tidak menahan sesi terlalu lama; pesan HTTP/koneksi ditampilkan; kegagalan pencatatan log tidak lagi menandai batch yang sudah tersimpan sebagai gagal. Periksa detail kegagalan per sumber di aplikasi.
