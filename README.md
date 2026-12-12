# Berita Indonesia Harvester

Web app FastAPI + Neon PostgreSQL untuk mengumpulkan berita Indonesia, menyimpan ke database Neon yang sudah ada, melewati duplikat, dan meneruskan pengambilan dari checkpoint.

## Keamanan database
Password Neon yang pernah dibagikan di chat harus di-rotate terlebih dahulu di Neon Console. Jangan commit `.env` ke GitHub. Gunakan password baru.

## Menjalankan lokal
1. Install Python 3.11+.
2. Salin `.env.example` menjadi `.env`.
3. Isi `DATABASE_URL` dengan connection string Neon BARU. Format SQLAlchemy: `postgresql+psycopg://...`.
4. Jalankan:
   ```bash
   pip install -r requirements.txt
   uvicorn main:app --host 0.0.0.0 --port 8000
   ```
5. Buka `http://localhost:8000`.

## Deploy gratis
Bisa dijalankan pada layanan hosting Python yang mendukung proses web. Hosting gratis biasanya tidur atau membatasi CPU/waktu proses; karena itu sesi 15.000 mungkin perlu beberapa kali jalan dan bukan jaminan selesai dalam satu klik. Jangan gunakan serverless function dengan batas waktu pendek untuk worker panjang.

## Database
Aplikasi hanya membuat empat tabel/indeks bernama `news_harvester_*` pada database yang dipilih. Tabel lain tidak disentuh. Sebelum pemakaian pada database produksi, lakukan backup.

## Pengambilan dan kelanjutan
- Sumber awal: RSS sejumlah portal Indonesia dan GDELT DOC API dengan kueri kategori.
- Checkpoint per feed/kategori disimpan di `news_harvester_state`.
- GDELT bergerak mundur per jendela tanggal, bukan mengulang tanggal terbaru setiap sesi.
- URL dinormalisasi (parameter tracking dibuang) dan di-hash; judul juga di-hash sebagai pemeriksaan duplikat tambahan per sumber.
- `news_harvester_runs` menyimpan hasil setiap sesi.
- Feed RSS biasanya hanya menyediakan artikel terbaru dalam jumlah terbatas. Karena itu target 15.000 adalah target maksimum; jumlah aktual bergantung ketersediaan dan batas sumber. GDELT juga memiliki batas hasil per permintaan.

## Endpoint
- `GET /api/status`
- `POST /api/start` body `{"target":15000}`
- `POST /api/stop`
- `GET /api/articles?q=kata&limit=100`
- `GET /api/export.csv`

Untuk database lama dengan skema artikel khusus, aplikasi ini tidak menebak atau menimpa tabel lama: ia menyimpan ke tabel terpisah `news_harvester_articles`. Jika data harus masuk ke tabel lama tertentu, nama tabel dan kolomnya perlu dipetakan secara eksplisit sebelum mengaktifkan insert ke tabel itu.
