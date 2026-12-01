# RADAR BOND × CROSS-MARKET — ACTIVE CHECKPOINT

**Checkpoint type:** Incremental handoff / active pointer  
**Updated:** 2026-12-01 (Asia/Jakarta)  
**Workspace:** \`imthequin2811-gif/radar-pisau-jatuh/research/radar-bond/\`  
**Policy:** Update this same file in place on future saves. Git commit history is the version history. Do not create another checkpoint folder or duplicate pointer.

## 1. Fokus aktif dan keputusan terakhir

- **Fokus:** U.S. Treasury 7-tenor sebagai sensor makro utama; cross-market sebagai konfirmasi risiko dan timing untuk TQQQ serta BTC/ETH/SOL/BNB. Yield bukan harga bond futures; crypto CCI bukan trigger bond.
- **Master format aktif:** **MASTER LOCK GLOBAL — Radar 11 Tab + LAB 01 V4.0**, berlaku 25 November 2026. Acuan tunggal: Library \`Radar-11-Tab-Plus-LAB01-V4.0.html\`, Library ID \`libfile_62066341a44481919b40b52cf2682cd9\`, SHA-256 unggahan awal \`50b90703af12b017326a97443eaa829d21c92b484f6ab1788ddf9cad8e011698\`. Backup resmi: \`Backup-Radar-11-Tab-Plus-LAB01-V4.0-2026-11-24.zip\`, Library ID \`libfile_b82d152257888191af4cd19339964334\`.
- **Keputusan operasional terakhir yang dilaporkan pada scan 1 Desember:** “SELECTIVE RISK-ON; CRYPTO BELUM KONFIRMASI”; TQQQ = WATCH LONG; BTC/ETH/SOL/BNB = WAIT LONG; belum ada entry tervalidasi.
- Tidak ada bukti keputusan transaksi/izin entry baru yang eksplisit dari pengguna. Status di atas adalah ringkasan output scan sebelumnya, bukan otorisasi order.
- Ringkasan scan 1 Desember menyebut Treasury 30 November: 2Y 4.74%, 3Y 4.74%, 5Y 4.76%, 7Y 4.83%, 10Y 4.93%, 20Y 5.35%, 30Y 5.31%; 4D CLOSED 29 Nov, 6D CLOSED 27 Nov, 12D/18D CLOSED 21 Nov; posisi indikator dilaporkan 4D 7/7 di bawah WMA, 6D 7/7 di bawah, 12D 2Y/20Y/30Y di atas, 18D 7/7 di bawah. **Seluruh angka dan status 30 November ini belum dikonfirmasi oleh dataset kanonis yang saat ini tersedia; karantina sebagai REPORTED / UNVERIFIED sampai audit sumber selesai.**
- Ringkasan cross-market yang dapat dipulihkan hanya menyebut DXY 104.43 (+0.40%) dan VIX sekitar “21” dengan rincian terpotong. Jangan lengkapi atau gunakan angka VIX/market lain dengan tebakan.

## 2. STEP terakhir yang benar-benar selesai dan bukti

Radar Bond tidak memiliki nomor STEP formal yang terbukti. Pekerjaan teknis terakhir yang dapat diverifikasi adalah **refresh repository 28 November 2026**:

- Commit: [0f77c0d](https://github.com/imthequin2811-gif/radar-pisau-jatuh/commit/0f77c0dca3806f3288c863c77fbd7f037e107f60), pesan refresh Treasury 7-tenor dan HTML 02A.
- Dataset kanonis: [treasury_7tenor_latest.csv](https://github.com/imthequin2811-gif/radar-pisau-jatuh/blob/main/research/radar-bond/data/treasury_7tenor_latest.csv), 9,232 records; observasi terakhir 27 November 2026.
- Audit status: [treasury_7tenor_latest_status.json](https://github.com/imthequin2811-gif/radar-pisau-jatuh/blob/main/research/radar-bond/data/treasury_7tenor_latest_status.json), status \`CURRENT\`, \`as_of_utc=2026-11-28T05:24:51+00:00\`, last U.S. session 27 November, sumber CSV Treasury 2026 sampai 27 November, \`source_errors={}\`, spread 2s10s +25 bp dan 5s30s +59 bp.
- Hash blob saat diperiksa: CSV \`175c6824d416edbaecd5f7cb90cf8290dd6f71a5\`; status JSON \`24f3f89d06f4812a47343cf5e9fe52ce80f10968\`.
- Dashboard khusus 02A: [RADAR_BOND_02A_LATEST.html](https://github.com/imthequin2811-gif/radar-pisau-jatuh/blob/main/research/radar-bond/RADAR_BOND_02A_LATEST.html), blob \`55c6760eb8ae622fe2c005d76019fcc839fe27db\`; file terakhir dimodifikasi 28 November. Status updater menyatakan \`dashboard_regenerated=false\`, jadi jangan menganggap HTML sudah dihitung ulang dari refresh terakhir.
- File pembaruan: [update_treasury.py](https://github.com/imthequin2811-gif/radar-pisau-jatuh/blob/main/research/radar-bond/scripts/update_treasury.py), blob \`d6b36484b067978ee8f4e7d9c4670f853ccbb85f\`.
- Tidak ditemukan snapshot file/artefak SCAN 1 Desember yang membuktikan angka Treasury 30 November di atas. Dengan demikian SCAN 1 Desember belum menjadi STEP yang dapat dinyatakan selesai secara audit.

## 3. PARTIAL, gagal, belum teruji; jangan diulang

1. **Treasury 28–30 November:** belum masuk dataset kanonis yang diperiksa. Angka 30 November dari ringkasan scan terdahulu belum cocok dengan bukti repo. Jangan pakai sebagai data resmi/closed sebelum dicocokkan dengan Treasury CSV/XML resmi.
2. **Dashboard 02A:** \`dashboard_regenerated=false\`; belum terbukti mencerminkan refresh terakhir. Jangan mengedit atau membangun ulang dashboard secara manual sebelum data tervalidasi.
3. **Cross-market:** DXY/VIX dan TQQQ/SQQQ/NDTH belum memiliki snapshot audit lengkap yang tersimpan bersama SCAN 1 Desember. Futures Treasury ZT/Z3N/ZF/ZN/TWE/ZB serta settlement/roll Gold/Silver/Brent/WTI tetap perlu bukti kontrak, timestamp dan sumber yang sebanding.
4. **Crypto:** ringkasan sebelumnya menyebut Binance CLOSED sampai 29 November, tetapi belum diverifikasi ulang dari CSV/status repo pada checkpoint ini. Hanya gunakan Binance Spot OHLC CLOSED dari repo pengguna; RUNNING dikecualikan.
5. **M2 US/EA:** modul lama V5 menggunakan data bulanan (FRED M2SL dan ECB euro-area M2); snapshot handoff 21 November terakhir menyebut September 2026. Rilis/vintage terbaru belum diverifikasi.
6. **Validasi prediktif:** hasil historis terdahulu bersifat eksploratif; belum ada bukti validasi independen out-of-sample yang cukup untuk menyebut hubungan crossing bond → return aset sebagai edge teruji.

**Jangan diulang:** jangan mengulang SCAN 21 November sebagai kondisi terkini; jangan mengulang seluruh histori Treasury jika hanya perlu append sesi baru; jangan mengulang kalkulasi 30 November memakai angka ringkasan yang belum terverifikasi; jangan membuat dashboard/CSV duplikat; jangan menimpa MASTER GLOBAL V4.0 atau file 02A asli; jangan menganggap V2/V3 atau handoff 21 November sebagai format global aktif.

## 4. Versi DNA, data, formula, kode

- **Master aktif:** Radar 11 Tab + LAB 01 V4.0 (25 Nov 2026), sesuai \`MASTER-GLOBAL-RADAR-AKTIF.md\` di Library. Pertahankan seluruh layout, formula, cursor, zoom, ATR, Fibonacci, pola historis, proyeksi dan pemisahan CLOSED/RUNNING dari HTML kanonis. Jangan ubah desain.
- **Repo data/kode Bond:** \`research/radar-bond/data/treasury_7tenor_latest.csv\`, \`treasury_7tenor_latest_status.json\`, \`RADAR_BOND_02A_LATEST.html\`, \`scripts/update_treasury.py\`.
- **Sumber utama:** U.S. Treasury Daily Treasury Par Yield Curve Rates CSV; XML/Atom Treasury sebagai fallback. Mirror historis hanya pembanding/cadangan; jangan mengganti metode Treasury resmi dengan US10Y dari feed yang berbeda.
- **Tenor:** 2Y, 3Y, 5Y, 7Y, 10Y, 20Y, 30Y; spread 2s10s dan 5s30s.
- **Kalender:** custom candle reset 1 Januari 00:00 UTC; batas harian 07:00 WIB. Treasury holiday bukan bar yield nol; gunakan observasi valid terakhir dalam bucket dan catat tanggal sesi observasinya.
- **Formula khusus 02A lama (referensi historis, bukan pengganti MASTER V4.0):** 4D/6D/18D CCI(18, Close yield) → WMA6 pada CCI; 12D CCI(9, Close yield) → WMA3. CCI \(=(Close-SMA_N)/(0.015 \times mean(|Close_i-SMA_N|))\); WMA memakai bobot 1..M. Gap G absolut \(|CCI-WMA|\), sedangkan posisi/cross CCI terhadap WMA dicatat terpisah. **Sebelum scan berikutnya, baca formula Bond di HTML kanonis V4.0 dan ikuti itu jika berbeda.**
- **02A legacy:** 6D+12D berdampingan, level LV0–LV5, cursor tanggal sinkron dan B-Inersia 24 hari sebagai PROJECTION; jangan menyamakan proyeksi dengan CLOSED atau trigger otomatis.
- **M2 V5 legacy:** monthly only; WMA6(CCI18 stock), observation date dan release date dipisah. Jangan sintesis M2 menjadi candle 4D/6D/12D.

## 5. Satu tindakan berikutnya

**NEXT: incremental official Treasury reconciliation 28–30 November 2026.**

File yang dibutuhkan:
- Treasury official CSV 2026 dan XML/Atom fallback.
- Repo \`treasury_7tenor_latest.csv\` + \`treasury_7tenor_latest_status.json\`.
- \`MASTER-GLOBAL-RADAR-AKTIF.md\` dan HTML kanonis Radar 11 Tab + LAB 01 V4.0 untuk formula/format aktif.

Kriteria selesai:
1. Ketujuh tenor cocok dengan observasi Treasury resmi untuk setiap sesi valid sampai 30 November; tanggal libur/tidak terbit tidak diisi palsu.
2. Append hanya baris valid yang belum ada; catat provenance, waktu as-of, jumlah records, missing/duplicate dan error sumber.
3. Status JSON diperbarui dan dibaca ulang; dashboard hanya diregenerasi bila data berubah, lalu statusnya harus membuktikan hasil regenerasi.
4. Hitung ulang CLOSED 4D/6D/12D/18D mengikuti formula yang benar-benar ada di HTML V4.0; pisahkan RUNNING dan proyeksi.
5. Simpan commit SHA dan tautan bukti. Setelah itu baru lanjutkan audit cross-market.

## 6. Proteksi workspace

- LAB 17 tetap **READ ONLY / IMMUTABLE**; tidak ada file LAB 17 yang diubah, dipindah atau ditimpa.
- MASTER GLOBAL V4.0, backup resmi, MASTER V2/V3, modul M2 V5, dan dashboard 02A dipertahankan sebagai sumber/riwayat; checkpoint ini tidak mengubah isi mereka.
- Checkpoint aktif ini adalah satu file di folder repo yang sudah ada. Update berikutnya harus mengganti isi file yang sama dan mempertahankan commit history; jangan membuat folder checkpoint kedua.
