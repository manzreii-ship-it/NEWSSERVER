INDODATA COLLECTOR V8

PENTING: V8 menampilkan inventaris semua feed berita Indonesia yang ada di scraper.py (35 feed pada paket ini) di halaman utama sebelum pengambilan. Dengan demikian, feed baru tidak tersembunyi di balik tabel status.

PEMASANGAN STREAMLIT
1. Backup database Neon terlebih dahulu.
2. Ganti SELURUH file aplikasi lama dengan SELURUH isi folder IndoData_Collector_V8. Jangan hanya mengganti app.py atau mencampur file V6/V7.
3. Pastikan app utama yang dipilih Streamlit adalah app.py di folder ini.
4. Pertahankan DATABASE_URL yang benar di Streamlit Secrets.
5. OPENALEX_API_KEY harus berupa key baru yang valid; jangan menaruh key di source code atau mengirimkannya lewat chat.
6. Commit/push seluruh file dan tunggu deployment selesai. Pastikan judul halaman berubah menjadi IndoData Collector V8.
7. Buka halaman. Sebelum mulai, harus terlihat judul "Daftar sumber berita Indonesia (35 feed)" beserta daftar feed.
8. Tes target 100 dahulu. Baca status tiap feed; RSS bisa gagal atau tidak menyediakan arsip lama.

DATABASE
Database lama dan tabel checkpoint tetap dipakai. initialize() menjalankan migrasi aman dengan CREATE/ALTER IF NOT EXISTS. Tetap lakukan backup sebelum deployment.

KONTROL
Pengambilan hanya dimulai ketika tombol MULAI ditekan. Tidak ada scheduler, background collection, atau pengambilan otomatis.

CATATAN
Keberadaan feed di daftar bukan jaminan endpoint sedang aktif. V8 menampilkannya agar seluruh feed terlihat dan bisa dilaporkan saat diuji. Target hanya menghitung baris unik yang benar-benar berhasil disimpan.
