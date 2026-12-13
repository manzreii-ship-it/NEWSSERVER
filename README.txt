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


V8.7.3 STABILITY FIXES
- Removed the artificial 5.2-second sleep between GDELT domains.
- GDELT uses bounded connect/read timeouts and reports HTTP/rate-limit/non-JSON errors clearly.
- A failed source is deferred only for the current manual run; its checkpoint is not marked DONE.
- Empty GDELT windows are retried in a later manual run, not treated as permanent exhaustion.
- News duplicate detection additionally checks exact normalized titles within the news category.
- No scheduler/background scraping was added. Existing Neon rows and checkpoint table are preserved.

Important: 200 is a per-source target, not a guarantee. A source/API may return fewer than 200 currently available, indexed, non-duplicate records. The app reports partial results rather than fabricating records.
