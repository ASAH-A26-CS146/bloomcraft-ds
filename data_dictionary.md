# Kamus Data (Data Dictionary) — BloomCraft AI (DS-2)

Dokumen ini menjelaskan struktur, tipe data, aturan validasi, dan asal sumber untuk dua dataset utama pada modul **Data Science 2 (Product Matching & Evaluation)** milik mitra UMKM florist **Kembang Berseri**.

---

## 1. `data/katalog_produk.csv` (Sumber: Primer UMKM Kembang Berseri)

Dataset terstruktur berisi **59 komponen katalog** hasil *parsing* dan pembersihan dari dua berkas mentah mitra UMKM di folder `data/`:
- `data/catalog.txt` — daftar 59 nama file aset komponen (`.jpg`) yang terbagi atas `Katalog bunga` (37), `02_Wrap` (11), `03_Pita` (6), dan `04_Filler` (5).
- `data/catalog_price.txt` — daftar harga seragam per kategori serta biaya rangkai standar (`Bunga = Rp15.000/tangkai`, `Filler = Rp10.000/pcs`, `Wrapping = Rp25.000/set`, `Pita = Rp12.000/pcs` dari baris `semua pita 12k`, dan `harga rangkai = Rp20.000`).

| Nama Kolom | Tipe Data | Aturan Validasi | Contoh Nilai | Sumber & Keterangan |
| :--- | :--- | :--- | :--- | :--- |
| `id_produk` | `string` | Wajib unik, format `PRD-001` s.d. `PRD-059` | `PRD-001` | ID terstandar hasil penomoran berurutan dari `catalog.txt`. |
| `nama_produk` | `string` | Non-null, Title Case bersih tanpa ekstensi `.jpg` | `Lili Stargazer Pink` | Nama komponen hasil pembersihan underscore pada nama file. |
| `kategori` | `string` | Salah satu dari `bunga`, `wrap`, `pita`, `filler` | `bunga` | Diambil dari header bagian pada `data/catalog.txt`. |
| `harga` | `integer` | Integer `> 0`, tanpa simbol `Rp` atau titik | `15000` | `bunga = 15000`, `wrap = 25000`, `pita = 12000`, `filler = 10000` dari `catalog_price.txt`. |
| `acara` | `string` | Subset dari 6 acara resmi (`anniversary`, `ulang tahun`, `wisuda`, `just because flowers`, `hari ibu`, `valentine`), dipisah koma | `anniversary, hari ibu, valentine` | Pemetaan berbasis profil jenis komponen dan warna terhadap 6 acara resmi sistem AI. |
| `warna` | `string` | Huruf kecil standar, dipisah koma bila multi-warna | `merah, burgundy` | Diekstrak dari nama file aset; untuk filler tanpa token warna eksplisit diturunkan secara natural (`hijau` daun / `putih, kuning` chamomile) dan `netral` untuk wrap motif tanpa warna dominan. |
| `komponen` | `string` | Non-null, deskripsi satuan + kode aset asli | `1 tangkai Lili Stargazer Pink (Bunga_01; Bunga_01_Lili_Stargazer_Pink.jpg)` | Menjaga keterlacakan antara baris CSV dengan nama file gambar asli mitra. |
| `status_tersedia` | `boolean` | `True` atau `False` | `True` | Default `True` karena seluruh item berasal dari daftar katalog aktif mitra. |
| `sumber_data` | `string` | Konstanta `"Primer UMKM Kembang Berseri"` | `Primer UMKM Kembang Berseri` | Penanda bahwa seluruh produk & harga berasal dari data asli mitra UMKM (bukan karangan). |
| `jenis_utama` | `string` | Non-null | `Lili Stargazer` | Kolom bantu famili bunga/komponen. |
| `satuan` | `string` | `tangkai`, `set`, atau `pcs` | `tangkai` | Satuan jual sesuai `catalog_price.txt`. |
| `biaya_rangkai_buket` | `integer` | Konstanta `20000` | `20000` | Tarif jasa rangkai buket (`harga rangkai Rp. 20000` pada `catalog_price.txt`). |
| `nama_file_aset` | `string` | Non-null, berakhiran `.jpg` | `Bunga_01_Lili_Stargazer_Pink.jpg` | Nama file mentah persis di `data/catalog.txt`. |

### Catatan Rentang Harga Katalog & Rakitan Buket Dinamis (`match_products`)
- **Rentang harga komponen satuan (`budget < Rp50.000`):** `Rp10.000` (`filler`) hingga `Rp25.000` (`wrap`).
- **Rumus rakitan buket dinamis (`budget >= Rp50.000`):**
  - Biaya pelengkap dasar: `1 wrap (Rp25.000) + 1 pita (Rp12.000) = Rp37.000` (ditambah `1 filler Rp10.000` menjadi `Rp47.000` jika `budget >= Rp90.000`).
  - Jumlah tangkai bunga utama dihitung dinamis: `jumlah_tangkai = (budget - biaya_pelengkap) // 15.000` (minimal 1 tangkai = `Rp52.000` tanpa filler, atau `Rp62.000` dengan filler pada `>= Rp90.000`; contoh: `budget Rp175.000 -> 8 tangkai = Rp167.000`, `budget Rp225.000 -> 11 tangkai = Rp212.000`).
  - Kolom `biaya_rangkai_buket` (`Rp20.000`) tetap disimpan dari `catalog_price.txt` sebagai referensi tarif jasa rangkai toko.

---

## 2. `data/skenario_uji_sintetis.csv` (Sumber: Data Simulasi Pelanggan)

Dataset uji offline berisi **30 skenario simulasi pelanggan** (proporsi: **15 Normal**, **6 Multi-Warna**, **5 Warna bebas**, **4 Edge Case**) yang dibuat khusus untuk mengevaluasi `match_products` dan menguji keamanan *Hard Filter*.

| Nama Kolom | Tipe Data | Aturan Validasi | Contoh Nilai | Sumber & Keterangan |
| :--- | :--- | :--- | :--- | :--- |
| `id_skenario` | `string` | Unik, format `SCN-01` s.d. `SCN-30` | `SCN-01` | Pengenal unik skenario uji. |
| `kategori_uji` | `string` | Salah satu dari `Normal`, `Multi-Warna`, `Warna bebas`, `Edge Case` | `Normal` | Pengelompokan skenario uji (15 / 6 / 5 / 4). |
| `input_acara` | `string` | Salah satu dari 6 acara resmi sistem AI | `valentine` | Parameter `occasion` yang dikirim ke `match_products`. |
| `input_budget` | `integer` | Integer dalam Rupiah (`0` s.d. `100000`), selaras harga katalog | `15000` | Parameter `budget`; mencakup budget pas harga termurah (`10000`, `12000`) dan di bawah harga termurah (`5000`, `0`). |
| `input_warna` | `string` | Warna tunggal, multi-warna (`pink/putih`), atau `bebas` | `pink/putih` | Parameter `color` yang dikirim ke `match_products`. |
| `query_pelanggan` | `string` | Non-null, narasi permintaan sintetis pelanggan | `Cari bunga merah untuk kado Valentine budget Rp15.000` | Kalimat simulasi kebutuhan pengguna. |
| `ekspektasi_sistem` | `string` | Non-null, deskripsi perilaku sistem yang diharapkan | `Mengembalikan daftar kosong [] karena budget di bawah harga termurah katalog` | Acuan verifikasi hasil fungsi. |
| `label_data` | `string` | Wajib bernilai konstan `"Simulasi"` | `Simulasi` | Penanda integritas bahwa data adalah skenario buatan untuk pengujian, **bukan** transaksi operasional nyata UMKM. |
