# BloomCraft AI — Modul Data Science 2 (Product Matching & Evaluation)

Modul **Data Science 2 (DS-2)** untuk proyek Capstone **BloomCraft AI (Tim A26-CS146)** milik mitra UMKM florist **Kembang Berseri**.

---

## Bagian 1: Ringkasan Peran DS-2 & Arsitektur Integrasi dengan FastAPI (`ai-service`)

Sebagai **Product Matching & Evaluation Lead (DS-2)**, modul ini menjembatani data katalog mentah mitra UMKM menjadi layanan rekomendasi produk terstruktur yang siap dipanggil oleh backend FastAPI (**Application Engineer 2 / `ai-service`**):

```text
data/catalog.txt + data/catalog_price.txt
        │  (Data Wrangling & Cleaning)
        ▼
data/katalog_produk.csv  (59 item: PRD-001 s.d. PRD-059)
        │  load_catalog()
        ▼
src/product_matcher.py   ──▶  match_products(occasion, budget, color, top_k)
        │                        ├── Input Validation (aman untuk budget <= 0 / string kosong)
        │                        ├── Hard Filter (status_tersedia == True & harga <= budget & warna)
        │                        └── Weighted Scoring (+50 acara, +30/+15 warna, +10 efisiensi)
        ▼
FastAPI Endpoint (ai-service / AE-2)  ──▶  JSON List[Dict] siap konsumsi frontend/chatbot
```

---

## Bagian 2: Sumber Data, Proses Wrangling, Data Sintetis & Keterbatasan Data

### 2.1 Sumber Data Primer UMKM (`Primer UMKM Kembang Berseri`)
Seluruh 59 item pada `data/katalog_produk.csv` di-parse secara langsung dari dua file mentah di folder `data/`:
- `data/catalog.txt`: berisi 67 baris (`59` nama file `.jpg`) dalam 4 bagian (`Katalog bunga`: 37, `02_Wrap`: 11, `03_Pita`: 6, `04_Filler`: 5).
- `data/catalog_price.txt`: berisi 89 baris harga per kategori (`Bunga = Rp15.000/tangkai`, `Filler = Rp10.000/pcs`, `Wrapping = Rp25.000/set`, `Pita = Rp12.000/pcs` dari baris `semua pita 12k`, dan `harga rangkai = Rp20.000`).

### 2.2 Proses Wrangling (`Gathering`, `Assessing`, `Cleaning`)
- **Assessing:** Mengidentifikasi ketidakkonsistenan penulisan harga (`Rp15.000`, `harga rangkai Rp. 20000`, `semua pita 12k`), perbedaan gaya header bagian (`Katalog bunga` vs `02_Wrap`), serta atribut warna/jenis yang masih menempel di nama file gambar.
- **Cleaning & Standardisasi:** Menghasilkan `data/katalog_produk.csv` dengan `id_produk` berformat `PRD-001`..`PRD-059`, `harga` integer bersih, `acara` selaras 6 acara resmi sistem AI, `warna` huruf kecil terpisah koma, `komponen`, `status_tersedia = True`, dan `sumber_data = "Primer UMKM Kembang Berseri"` (`0` *missing values*, `0` duplikasi).

### 2.3 Data Skenario Uji Sintetis (`label_data = "Simulasi"`) & Keterbatasan Data
- `data/skenario_uji_sintetis.csv` berisi **30 skenario simulasi pelanggan** (`15 Normal`, `6 Multi-Warna`, `5 Warna bebas`, `4 Edge Case`) yang disesuaikan dengan rentang harga katalog (`Rp10.000–Rp25.000` komponen satuan serta `Rp100.000` budget mahasiswa dan `Rp5.000`/`Rp0` untuk uji batas bawah). Seluruh baris diberi `label_data = "Simulasi"` dan **bukan** data transaksi operasional riil UMKM.
- **Keterbatasan Data:** Karena katalog mentah UMKM tidak menyertakan log transaksi historis maupun tag acara bawaan, pemetaan `acara` diturunkan melalui profil domain florist terhadap 6 acara resmi, dan evaluasi dilakukan pada skenario uji terstruktur.

---

## Bagian 3: Rangkuman Temuan Analisis Data & Jawaban 4 Pertanyaan Bisnis

Berdasarkan eksplorasi pada `notebooks/analisis_dan_evaluasi_ds2.ipynb`:

1. **Struktur & Distribusi Harga:** Harga komponen satuan sangat seragam (`Filler = Rp10.000/pcs`, `Pita = Rp12.000/pcs`, `Bunga = Rp15.000/tangkai`, `Wrap = Rp25.000/set`, `Jasa Rangkai = Rp20.000/buket`). Jika dirangkai menjadi paket buket lengkap, biaya tetap (`Wrap + Pita + Rangkai = Rp57.000`) menetapkan harga lantai buket di **Rp72.000** (`Mini Basic 1 tangkai`) hingga **Rp237.000** (`Premium 10 tangkai + 3 filler`).
2. **Cakupan 6 Acara Resmi & Kesenjangan Warna:** Seluruh 6 acara resmi tercakup baik (`30–44` produk per acara: `just because flowers` 44, `anniversary` 38, `wisuda` 38, `ulang tahun` 37, `hari ibu` 35, `valentine` 30). Namun ditemukan **kesenjangan stok warna `oranye`**: terdapat **5** bunga bernuansa oranye, tetapi **0** *wrap* maupun *pita* oranye.
3. **Ketersediaan Segmen Budget Mahasiswa (`<= Rp100.000`):** **59/59 (100%)** komponen satuan masuk dalam budget `<= Rp100.000`, sedangkan untuk rakitan buket lengkap tersedia **2 tier terjangkau** yaitu `Mini Basic (Rp72.000)` dan `Mini Plus (Rp82.000)` (`Small 3 tangkai` berada di `Rp112.000`).
4. **Rekomendasi Bisnis untuk Kembang Berseri:**
   - Luncurkan paket promo **"Mahasiswa Special 2 Tangkai"** (`Rp87.000` tanpa filler atau `Rp97.000` dengan 1 filler) untuk menjangkau segmen mahasiswa `<= Rp100.000`.
   - Lengkapi stok **wrap polos/pita warna oranye** agar 5 varian bunga oranye memiliki pasangan warna serasi.

---

## Bagian 4: Cara Kerja Algoritma Dynamic Custom Bouquet Matcher & Integrasi Kode (Tim AE)

### 4.1 Logika `match_products` (`src/product_matcher.py`)
1. **Input Validation & Batas Minimum:** Budget `<= 0`, `< Rp10.000` (harga komponen termurah katalog), `top_k <= 0`, atau `occasion` kosong/di luar 6 acara resmi mengembalikan `[]` secara aman tanpa crash.
2. **Mode Komponen Satuan (`budget < Rp50.000`):** Mengembalikan Top-K komponen satuan (`bunga`/`filler`/`pita`/`wrap`) dengan `status_tersedia == True`, `harga <= budget`, serta cocok acara dan warna.
3. **Mode Buket Dinamis (`budget >= Rp50.000`):** Merakit Top-K paket buket dinamis berbasis harga komponen asli `data/katalog_produk.csv` tanpa menambah data dummy paket:
   - Memilih 1 `wrap` (`Rp25.000`) + 1 `pita` (`Rp12.000`), dan menambahkan 1 `filler` (`Rp10.000`) jika `budget >= Rp90.000`.
   - Menghitung `jumlah_tangkai = sisa_budget // harga_bunga` (minimal 1 tangkai; jika belum mencukupi 1 tangkai + pelengkap seperti `Rp50.000`, otomatis kembali ke komponen satuan).
   - Menghitung `total_harga = (jumlah_tangkai * harga_bunga) + biaya_komponen_pelengkap` (wajib `<= budget`) dan `sisa_budget = budget - total_harga`.
4. **Weighted Scoring (`match_score`):**
   - Kecocokan acara: **`+50`**
   - Kecocokan warna: **`+30`** (warna spesifik / multi-warna `pink/putih`) atau **`+15`** (`color == "bebas"` / `None`)
   - Efisiensi budget: **`+10`** jika `0.60 * budget <= harga <= budget`
   - Pengurutan: `match_score` tertinggi → `sisa_budget` terkecil → `id_produk`.

### 4.2 Contoh Pemanggilan oleh Tim AE (FastAPI)
```python
from src.product_matcher import load_catalog, match_products

# Opsional: muat sekali saat startup FastAPI
catalog_df = load_catalog("data/katalog_produk.csv")

recommendations = match_products(
    occasion="valentine",
    budget=225_000,
    color="pink/putih",
    top_k=3,
    catalog_df=catalog_df,
)
```
Contoh struktur JSON yang dikembalikan untuk `budget = 225_000`:
```json
[
  {
    "id_produk": "PRD-001",
    "nama_produk": "Buket 11 Tangkai Lili Stargazer Pink + Wrap + Pita + Filler",
    "nama_rekomendasi": "Buket 11 Tangkai Lili Stargazer Pink + Wrap + Pita + Filler",
    "kategori": "buket_dinamis",
    "tipe_rekomendasi": "buket_dinamis",
    "detail_komponen": {
      "bunga_utama": {
        "id_produk": "PRD-001",
        "nama_produk": "Lili Stargazer Pink",
        "warna": "pink",
        "jumlah_tangkai": 11,
        "harga_satuan": 15000,
        "subtotal": 165000
      },
      "wrap": {"id_produk": "PRD-039", "nama_produk": "Wrap Putih Polkadot Hitam", "harga": 25000},
      "pita": {"id_produk": "PRD-048", "nama_produk": "Pita Satin Putih Krem", "harga": 12000},
      "filler": {"id_produk": "PRD-055", "nama_produk": "Filler Daisy Mini BabysBreath Putih", "harga": 10000},
      "biaya_komponen_pelengkap": 47000
    },
    "harga": 212000,
    "sisa_budget": 13000,
    "acara": "anniversary, hari ibu, valentine",
    "warna": "pink",
    "match_reasons": [
      "Acara cocok: valentine",
      "Warna cocok: pink",
      "Efisiensi budget optimal (60%-100%)",
      "Rakitan dinamis: 11 tangkai bunga + Wrap + Pita + Filler"
    ],
    "match_score": 90
  }
]
```

---

## Bagian 5: Metodologi & Tabel Hasil Evaluasi Metrik `Precision@k`

- **Kriteria Relevansi:** Item dinilai **Relevan (`1`)** jika `harga <= input_budget` **AND** `status_tersedia == True` **AND** `input_acara` cocok dengan tag `acara` produk (serta `warna` cocok bila bukan `"bebas"`).
- **Pemisahan Kelompok Uji (30 Skenario):**
  - **28 Skenario Kandidat Valid** dievaluasi dengan **Precision@1** dan **Precision@3**.
  - **2 Skenario Edge Case Budget Ekstrem (`< Rp10.000`: `SCN-29` `Rp5.000` dan `SCN-30` `Rp0`)** dievaluasi melalui **Hard Filter Pass Rate** (`[]`).

### Hasil Evaluasi Keseluruhan
| Kelompok Evaluasi | Jumlah Skenario | Precision@1 | Precision@3 | Hard Filter Pass Rate |
| :--- | :---: | :---: | :---: | :---: |
| **Kandidat Valid** | 28 | **1.0000** | **1.0000** | **1.0000** |
| **Edge Case Ekstrem (`< Rp10.000`)** | 2 | — (wajib `[]`) | — (wajib `[]`) | **1.0000 (2/2)** |

### Rekapitulasi `Precision@k` per Kategori Uji (28 Skenario Valid)
| Kategori Uji | Jumlah Skenario | Precision@1 | Precision@3 | Hard Filter Pass |
| :--- | :---: | :---: | :---: | :---: |
| `Normal` | 15 | 1.0000 | 1.0000 | 1.0000 |
| `Multi-Warna` | 6 | 1.0000 | 1.0000 | 1.0000 |
| `Warna bebas` | 5 | 1.0000 | 1.0000 | 1.0000 |
| `Edge Case` (mepet `Rp10.000`/`Rp12.000`) | 2 | 1.0000 | 1.0000 | 1.0000 |

### Rekapitulasi `Precision@k` per 6 Acara Resmi (28 Skenario Valid)
| Acara Resmi | Jumlah Skenario | Precision@1 | Precision@3 |
| :--- | :---: | :---: | :---: |
| `anniversary` | 5 | 1.0000 | 1.0000 |
| `ulang tahun` | 5 | 1.0000 | 1.0000 |
| `wisuda` | 6 | 1.0000 | 1.0000 |
| `just because flowers` | 4 | 1.0000 | 1.0000 |
| `hari ibu` | 4 | 1.0000 | 1.0000 |
| `valentine` | 4 | 1.0000 | 1.0000 |

---

## Cara Menjalankan Pengujian (`pytest`), Notebook & Dashboard Streamlit

```bash
pip install -r requirements.txt
python -m pytest -v
python -m nbconvert --to notebook --execute --inplace notebooks/analisis_dan_evaluasi_ds2.ipynb
streamlit run app.py
```
Hasil `pytest` terakhir: **15 passed** pada `tests/test_product_matcher.py`.

### Fitur Dashboard Streamlit (`app.py`)
- **Sidebar Interaktif:** Unggah CSV katalog opsional (default `data/katalog_produk.csv`), filter **Acara Resmi**, slider **Maksimal Anggaran (Rp)** dinamis (minimal `Rp300.000`), dan filter **Kategori**.
- **Tab 1 — Indikator Katalog & Analisis Bisnis (Data Primer):** 4 KPI cards (`Total Item Katalog`, `Rata-rata Harga`, `Segmen Budget Mahasiswa <= Rp100.000`, `Tingkat Ketersediaan Stok`), grafik harga per kategori, grafik cakupan 6 acara resmi, dan tabel komponen satuan terfilter.
- **Tab 2 — Indikator Permintaan & Produk Terpopuler (Data Uji Simulasi):** Eksekusi otomatis 30 skenario `data/skenario_uji_sintetis.csv` via `match_products()`, grafik acara terpopuler, distribusi anggaran, serta Top-5 produk rekomendasi teratas.
- **Tab 3 — Simulasi Live Recommender & Evaluasi `Precision@k`:** Pengujian langsung tersinkron dengan slider anggaran (`>= Rp50.000` merakit buket dinamis lengkap dengan rincian jumlah tangkai bunga, wrap, pita, filler, total harga dinamis, dan sisa budget; `< Rp50.000` menampilkan komponen satuan), serta tabel rekapitulasi `Precision@1` & `Precision@3`.
