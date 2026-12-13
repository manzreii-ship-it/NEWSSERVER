INDODATA COLLECTOR V8.7.2 — FAST NEWS INCREMENTAL

Perbaikan dari V8.7.1:
- Timeout GDELT dibatasi: connect 4 detik, read 12 detik.
- Menghapus retry GDELT berantai yang dapat menahan satu sumber hingga beberapa menit.
- Satu pemanggilan fetch_gdelt hanya melakukan satu request API.
- Maksimal 3 request GDELT per domain dalam satu sesi manual.
- Jeda 5,2 detik antar-request tetap dipertahankan untuk mengurangi risiko HTTP 429.
- Jika request gagal/429, checkpoint tidak dimajukan dan sumber dapat dicoba lagi pada sesi manual berikutnya.
- Database Neon lama, data, dan checkpoint tidak di-reset.
- Pengambilan tetap manual; tidak ada scheduler/background job.

PENTING: Kecepatan tergantung respons GDELT dan batas layanannya. Batch 200 adalah target data baru; jika hasil terindeks/tersedia kurang dari 200 atau terlalu banyak duplikat, hasil dapat parsial. Tidak ada data yang dibuat-buat.

Pasang dengan mengganti file proyek dari ZIP ini. Pertahankan DATABASE_URL dan secrets lainnya.
