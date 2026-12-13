"""Dashboard Analitik & Evaluasi Rekomendasi BloomCraft AI (DS-2).

Terhubung langsung dengan:
- ``data/katalog_produk.csv`` (Data Primer UMKM Kembang Berseri)
- ``data/skenario_uji_sintetis.csv`` (Data Simulasi Pelanggan, ``label_data = "Simulasi"``)
- ``src/product_matcher.py`` (``load_catalog``, ``match_products``)
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from src.product_matcher import (
    OFFICIAL_OCCASIONS,
    _prepare_catalog_frame,
    load_catalog,
    match_products,
    parse_color_input,
)


PROJECT_ROOT = Path(__file__).resolve().parent
DEFAULT_CATALOG_PATH = PROJECT_ROOT / "data" / "katalog_produk.csv"
DEFAULT_SCENARIOS_PATH = PROJECT_ROOT / "data" / "skenario_uji_sintetis.csv"

SOFT_PALETTE = ["#5C8D76", "#C87D87", "#7A9EB1", "#D4A373", "#9D8CA1", "#8FA998"]
REQUIRED_CATALOG_COLS = {
    "id_produk",
    "nama_produk",
    "kategori",
    "harga",
    "acara",
    "warna",
    "status_tersedia",
}


st.set_page_config(
    page_title="BloomCraft AI · DS-2 Dashboard",
    page_icon="🌸",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        .block-container {
            padding-top: 1.5rem;
            padding-bottom: 2rem;
        }
        .rec-card {
            background-color: #FAF9F6;
            border: 1px solid #E6E2DA;
            border-left: 5px solid #5C8D76;
            border-radius: 8px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.75rem;
        }
        .rec-title {
            font-size: 1.05rem;
            font-weight: 600;
            color: #2F3E36;
            margin-bottom: 0.25rem;
        }
        .rec-meta {
            font-size: 0.9rem;
            color: #55605A;
            margin-bottom: 0.4rem;
        }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data
def get_default_catalog() -> pd.DataFrame:
    """Memuat katalog primer UMKM dari CSV bawaan."""
    return load_catalog(DEFAULT_CATALOG_PATH)


@st.cache_data
def get_scenarios() -> pd.DataFrame:
    """Memuat 30 skenario uji sintetis pelanggan."""
    return pd.read_csv(DEFAULT_SCENARIOS_PATH, encoding="utf-8")


@st.cache_data
def evaluate_all_scenarios(_catalog_df: pd.DataFrame, scenarios_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Menjalankan seluruh skenario uji melalui ``match_products`` dan menghitung metrik."""
    eval_rows: list[dict[str, Any]] = []
    top_rec_rows: list[dict[str, Any]] = []

    for _, row in scenarios_df.iterrows():
        acara = str(row["input_acara"])
        budget = int(row["input_budget"])
        warna = str(row["input_warna"])
        preds = match_products(
            occasion=acara,
            budget=budget,
            color=warna,
            top_k=3,
            catalog_df=_catalog_df,
        )

        req_colors = set(parse_color_input(warna))
        is_extreme = budget < 10_000
        relevances: list[int] = []

        for rank_idx, pred in enumerate(preds, start=1):
            cat_match = _catalog_df.loc[_catalog_df["id_produk"] == pred["id_produk"]]
            if cat_match.empty:
                relevances.append(0)
                continue
            cat_row = cat_match.iloc[0]
            price_ok = pred["harga"] <= budget
            avail_ok = bool(cat_row["status_tersedia"])
            occ_ok = acara.strip().lower() in cat_row["_occasion_set"]
            col_ok = True if not req_colors else bool(cat_row["_color_set"] & req_colors)
            relevances.append(int(price_ok and avail_ok and occ_ok and col_ok))

            top_rec_rows.append(
                {
                    "id_skenario": row["id_skenario"],
                    "peringkat": rank_idx,
                    "id_produk": pred["id_produk"],
                    "nama_produk": pred["nama_produk"],
                    "kategori": pred["kategori"],
                    "harga": pred["harga"],
                }
            )

        if is_extreme:
            p_at_1 = None
            p_at_3 = None
            hard_filter_pass = len(preds) == 0
            kelompok = "Edge Case Ekstrem (< Rp10.000)"
        else:
            p_at_1 = float(relevances[0]) if len(relevances) >= 1 else 0.0
            p_at_3 = float(sum(relevances[:3]) / len(relevances[:3])) if len(relevances) >= 1 else 0.0
            hard_filter_pass = len(preds) >= 1 and all(p["harga"] <= budget for p in preds)
            kelompok = "Kandidat Valid"

        eval_rows.append(
            {
                "id_skenario": row["id_skenario"],
                "kategori_uji": row["kategori_uji"],
                "input_acara": acara,
                "input_budget": budget,
                "input_warna": warna,
                "kelompok_evaluasi": kelompok,
                "jumlah_output": len(preds),
                "Precision@1": p_at_1,
                "Precision@3": p_at_3,
                "hard_filter_pass": hard_filter_pass,
            }
        )

    return pd.DataFrame(eval_rows), pd.DataFrame(top_rec_rows)


def _format_rupiah(value: float | int) -> str:
    return f"Rp{int(round(value)):,}".replace(",", ".")


# --- Sidebar ---
st.sidebar.header("Pengaturan & Filter Katalog")
uploaded_file = st.sidebar.file_uploader(
    "Unggah Katalog Produk Baru (CSV, Opsional)",
    type=["csv"],
    help="Jika kosong, dashboard menggunakan data/katalog_produk.csv.",
)

catalog_source_note = "Data Primer UMKM Kembang Berseri (`data/katalog_produk.csv`)"
if uploaded_file is not None:
    try:
        raw_uploaded = pd.read_csv(uploaded_file, encoding="utf-8")
        missing_cols = REQUIRED_CATALOG_COLS - set(raw_uploaded.columns)
        if missing_cols:
            st.sidebar.error(f"Kolom wajib tidak lengkap: {', '.join(sorted(missing_cols))}. Memakai katalog bawaan.")
            catalog_df = get_default_catalog()
        else:
            catalog_df = _prepare_catalog_frame(raw_uploaded)
            catalog_source_note = f"CSV Unggahan Pengguna (`{uploaded_file.name}`)"
            st.sidebar.success(f"Berhasil memuat {len(catalog_df)} baris dari {uploaded_file.name}.")
    except Exception as exc:
        st.sidebar.error(f"Gagal membaca CSV unggahan ({exc}). Memakai katalog bawaan.")
        catalog_df = get_default_catalog()
else:
    catalog_df = get_default_catalog()

scenarios_df = get_scenarios()

all_categories = sorted(catalog_df["kategori"].dropna().unique().tolist())
data_max_price = int(catalog_df["harga"].max()) if not catalog_df.empty else 0
slider_max_budget = max(300_000, data_max_price)

selected_occasions = st.sidebar.multiselect(
    "Filter Acara Resmi",
    options=list(OFFICIAL_OCCASIONS),
    default=list(OFFICIAL_OCCASIONS),
)
max_budget = st.sidebar.slider(
    "Maksimal Anggaran (Rp)",
    min_value=0,
    max_value=slider_max_budget,
    value=slider_max_budget,
    step=1_000,
    key="sidebar_max_budget",
    help="Batas atas dinamis mengikuti harga maksimum data (minimal Rp300.000 untuk simulasi rangkaian buket lengkap).",
)
selected_categories = st.sidebar.multiselect(
    "Filter Kategori",
    options=all_categories,
    default=all_categories,
)

# Terapkan filter sidebar ke DataFrame katalog untuk Tab 1
filtered_catalog = catalog_df[
    (catalog_df["kategori"].isin(selected_categories))
    & (catalog_df["harga"] <= max_budget)
].copy()
if selected_occasions:
    sel_occ_set = set(selected_occasions)
    filtered_catalog = filtered_catalog[
        filtered_catalog["_occasion_set"].apply(lambda oset: bool(oset & sel_occ_set))
    ].copy()
else:
    filtered_catalog = filtered_catalog.iloc[0:0].copy()

# --- Header & Transparansi Sumber Data ---
st.title("BloomCraft AI — Dashboard Bisnis & Evaluasi Rekomendasi (DS-2)")
st.caption("Mitra UMKM Florist Kembang Berseri · Capstone Tim A26-CS146")

col_src1, col_src2 = st.columns(2)
with col_src1:
    st.info(
        f"**Sumber Data Primer:** {catalog_source_note} — berisi **{len(catalog_df)} komponen** asli UMKM "
        "(`bunga`, `wrap`, `pita`, `filler`) tanpa produk atau harga karangan."
    )
with col_src2:
    st.warning(
        f"**Sumber Data Simulasi:** `data/skenario_uji_sintetis.csv` (`label_data = \"Simulasi\"`) — berisi "
        f"**{len(scenarios_df)} skenario uji buatan** untuk mengukur pola permintaan simulasi & metrik `Precision@k`."
    )

eval_df, top_rec_df = evaluate_all_scenarios(catalog_df, scenarios_df)

# --- 3 Tab Utama ---
tab1, tab2, tab3 = st.tabs(
    [
        "1. Indikator Katalog & Analisis Bisnis (Data Primer)",
        "2. Indikator Permintaan & Produk Terpopuler (Data Uji Simulasi)",
        "3. Simulasi Live Recommender & Evaluasi Precision@k",
    ]
)

with tab1:
    st.info("**Basis Data Tab 1:** Seluruh metrik & grafik di bawah ini dihitung dari **Data Primer Katalog UMKM Kembang Berseri** sesuai filter sidebar.")

    total_all_catalog = len(catalog_df)
    student_all_count = int((catalog_df["harga"] <= 100_000).sum()) if total_all_catalog > 0 else 0

    total_items = len(filtered_catalog)
    avg_price = filtered_catalog["harga"].mean() if total_items > 0 else 0
    student_friendly_count = int((filtered_catalog["harga"] <= 100_000).sum()) if total_items > 0 else 0
    student_pct = (student_friendly_count / total_items * 100.0) if total_items > 0 else 0.0
    stock_avail_pct = (filtered_catalog["status_tersedia"].mean() * 100.0) if total_items > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total Item Katalog", f"{total_items} item", f"Total seluruh katalog: {total_all_catalog} item")
    k2.metric("Rata-rata Harga", _format_rupiah(avg_price))
    k3.metric(
        "Segmen Budget Mahasiswa (<= Rp100.000)",
        f"{student_friendly_count} item",
        f"{student_pct:.0f}% terfilter ({student_all_count}/{total_all_catalog} katalog)",
    )
    k4.metric("Tingkat Ketersediaan Stok", f"{stock_avail_pct:.1f}%")

    if filtered_catalog.empty:
        st.warning("Tidak ada item katalog yang sesuai dengan kombinasi filter sidebar saat ini.")
    else:
        c1, c2 = st.columns(2)
        with c1:
            cat_summary = (
                filtered_catalog.groupby("kategori", as_index=False)
                .agg(rata_harga=("harga", "mean"), jumlah_item=("id_produk", "count"))
                .sort_values("rata_harga", ascending=False)
            )
            fig_price = px.bar(
                cat_summary,
                x="kategori",
                y="rata_harga",
                color="kategori",
                text="jumlah_item",
                color_discrete_sequence=SOFT_PALETTE,
                title="Perbandingan Harga Satuan & Jumlah Item per Kategori",
                labels={"kategori": "Kategori", "rata_harga": "Harga Satuan (Rp)", "jumlah_item": "Jumlah Item"},
            )
            fig_price.update_traces(texttemplate="%{text} item", textposition="outside")
            fig_price.update_layout(showlegend=False, yaxis_range=[0, max(cat_summary["rata_harga"].max() * 1.2, 30000)])
            st.plotly_chart(fig_price, width="stretch")

        with c2:
            occ_counts = []
            for occ in OFFICIAL_OCCASIONS:
                cnt = int(filtered_catalog["_occasion_set"].apply(lambda oset: occ in oset).sum())
                occ_counts.append({"acara": occ, "jumlah_item": cnt})
            df_occ_chart = pd.DataFrame(occ_counts).sort_values("jumlah_item", ascending=True)
            fig_occ = px.bar(
                df_occ_chart,
                x="jumlah_item",
                y="acara",
                orientation="h",
                text="jumlah_item",
                color="acara",
                color_discrete_sequence=SOFT_PALETTE,
                title="Jumlah Item Cocok per 6 Acara Resmi",
                labels={"acara": "Acara Resmi", "jumlah_item": "Jumlah Item"},
            )
            fig_occ.update_traces(textposition="outside")
            fig_occ.update_layout(showlegend=False, xaxis_range=[0, max(df_occ_chart["jumlah_item"].max() * 1.18, 5)])
            st.plotly_chart(fig_occ, width="stretch")

        st.subheader("Daftar Katalog Produk Terfilter")
        display_cols = [
            c
            for c in ["id_produk", "nama_produk", "kategori", "harga", "acara", "warna", "komponen", "status_tersedia", "sumber_data"]
            if c in filtered_catalog.columns
        ]
        st.dataframe(filtered_catalog[display_cols], width="stretch", hide_index=True)

        with st.expander("Ringkasan Hasil Analisis Katalog & Rekomendasi Bisnis (Untuk Tim)"):
            st.markdown(
                """
                - **Struktur Harga Seragam:** Komponen katalog memiliki tarif tetap per kategori (`Filler Rp10.000`, `Pita Rp12.000`, `Bunga Rp15.000`, `Wrap Rp25.000`).
                - **Cakupan 6 Acara Resmi:** Setiap acara (`anniversary`, `ulang tahun`, `wisuda`, `just because flowers`, `hari ibu`, `valentine`) didukung oleh **30–44 komponen** relevan.
                - **Temuan Kesenjangan Stok:** Warna **oranye** memiliki **5 varian bunga**, namun **0 wrap/pita oranye** sehingga sistem otomatis memakai wrap/pita netral dan disarankan ke mitra untuk menambah stok wrap/pita oranye.
                - **Segmen Budget Mahasiswa (`<= Rp100.000`):** 100% komponen satuan (`59/59`) terjangkau; jika dirakit menjadi buket dinamis (`Wrap + Pita + Filler = Rp47.000`), budget `Rp100.000` menghasilkan **buket 3 tangkai (`Rp92.000`)**.
                """
            )

with tab2:
    st.warning(
        "**Catatan Transparansi (`label_data = Simulasi`):** Seluruh grafik pada Tab 2 berasal dari eksekusi otomatis "
        "30 skenario pada `data/skenario_uji_sintetis.csv` melalui `match_products()`, **bukan** data transaksi riil toko."
    )

    s1, s2 = st.columns(2)
    with s1:
        demand_occ = (
            scenarios_df["input_acara"]
            .value_counts()
            .rename_axis("acara")
            .reset_index(name="jumlah_skenario")
        )
        fig_dem_occ = px.bar(
            demand_occ,
            x="acara",
            y="jumlah_skenario",
            color="acara",
            text="jumlah_skenario",
            color_discrete_sequence=SOFT_PALETTE,
            title="Acara yang Paling Banyak Dicari (Skenario Simulasi)",
            labels={"acara": "Acara", "jumlah_skenario": "Jumlah Permintaan"},
        )
        fig_dem_occ.update_traces(textposition="outside")
        fig_dem_occ.update_layout(showlegend=False, yaxis_range=[0, demand_occ["jumlah_skenario"].max() + 2])
        st.plotly_chart(fig_dem_occ, width="stretch")

    with s2:
        fig_budget = px.histogram(
            scenarios_df,
            x="input_budget",
            nbins=10,
            color_discrete_sequence=["#7A9EB1"],
            title="Distribusi Rentang Anggaran Pelanggan (`input_budget`)",
            labels={"input_budget": "Anggaran Pelanggan (Rp)", "count": "Frekuensi"},
        )
        fig_budget.update_layout(yaxis_title="Jumlah Skenario")
        st.plotly_chart(fig_budget, width="stretch")

    if not top_rec_df.empty:
        top1_only = top_rec_df[top_rec_df["peringkat"] == 1]
        top5_products = (
            top1_only.groupby(["id_produk", "nama_produk", "kategori", "harga"], as_index=False)
            .size()
            .rename(columns={"size": "frekuensi_top1"})
            .sort_values(["frekuensi_top1", "id_produk"], ascending=[False, True])
            .head(5)
        )
        fig_top5 = px.bar(
            top5_products.sort_values("frekuensi_top1", ascending=True),
            x="frekuensi_top1",
            y="nama_produk",
            orientation="h",
            color="kategori",
            text="frekuensi_top1",
            color_discrete_sequence=SOFT_PALETTE,
            title="Top-5 Item Katalog Paling Sering Muncul sebagai Rekomendasi Teratas (Rank #1)",
            labels={"nama_produk": "Nama Produk", "frekuensi_top1": "Jumlah Kemunculan Rank #1", "kategori": "Kategori"},
        )
        fig_top5.update_traces(textposition="outside")
        fig_top5.update_layout(xaxis_range=[0, max(top5_products["frekuensi_top1"].max() + 2, 3)])
        st.plotly_chart(fig_top5, width="stretch")

    with st.expander("Penjelasan Hasil Analisis Permintaan Simulasi (Untuk Tim)"):
        st.markdown(
            """
            - **Pola Acara Simulasi:** 30 skenario menguji seluruh 6 acara resmi secara merata (`4–6` skenario per acara) untuk memastikan tidak ada acara yang terabaikan.
            - **Rentang Anggaran:** Mayoritas uji berada di rentang komponen satuan (`Rp10.000–Rp25.000`), dilengkapi uji budget mahasiswa (`Rp100.000`) dan batas ekstrem (`Rp5.000` dan `Rp0`).
            - **Produk Terpopuler Rank #1:** Item yang paling sering muncul di peringkat teratas adalah produk dengan cakupan acara luas dan efisiensi harga optimal (`60%–100%` dari budget).
            """
        )

with tab3:
    col_form, col_eval = st.columns([1.05, 1.25])

    with col_form:
        st.subheader("Simulasi Live Recommender (`match_products`)")
        sync_sidebar_budget = st.checkbox(
            "Sinkronkan budget dengan slider sidebar",
            value=True,
            help="Jika aktif, perubahan slider Maksimal Anggaran di sidebar langsung memperbarui rekomendasi di bawah.",
        )
        inp_occasion = st.selectbox("Pilih Acara Resmi", options=list(OFFICIAL_OCCASIONS), index=5)
        if sync_sidebar_budget:
            effective_budget = int(max_budget)
            st.caption(f"Anggaran aktif (tersinkron dengan slider sidebar): **{_format_rupiah(effective_budget)}**")
        else:
            effective_budget = int(
                st.number_input(
                    "Maksimal Anggaran Kustom (Rp)",
                    min_value=0,
                    max_value=max(500_000, slider_max_budget),
                    value=int(max_budget),
                    step=1_000,
                )
            )
        inp_color = st.text_input(
            "Preferensi Warna",
            value="pink/putih",
            help="Contoh: 'pink', 'merah', multi-warna 'pink/putih', atau 'bebas'.",
        )

        # Panggil langsung match_products tanpa cache agar responsif terhadap setiap perubahan slider/input
        live_results = match_products(
            occasion=inp_occasion,
            budget=effective_budget,
            color=inp_color,
            top_k=3,
            catalog_df=catalog_df,
        )
        if not live_results:
            st.warning(
                "Tidak ada produk yang memenuhi kriteria Hard Filter "
                f"(status tersedia, harga <= {_format_rupiah(effective_budget)}, warna '{inp_color}')."
            )
        else:
            st.success(f"Menampilkan {len(live_results)} rekomendasi teratas (budget <= {_format_rupiah(effective_budget)}):")
            for rank_i, item in enumerate(live_results, start=1):
                reasons_text = " · ".join(item["match_reasons"])
                if item.get("tipe_rekomendasi") == "buket_dinamis":
                    det = item["detail_komponen"]
                    bunga = det["bunga_utama"]
                    wrap = det["wrap"]
                    pita = det["pita"]
                    filler = det.get("filler")
                    komponen_lines = [
                        f"Bunga Utama: <b>{bunga['jumlah_tangkai']} tangkai {bunga['nama_produk']}</b> ({_format_rupiah(bunga['harga_satuan'])}/tangkai = {_format_rupiah(bunga['subtotal'])})",
                        f"Wrap: <b>{wrap['nama_produk']}</b> ({_format_rupiah(wrap['harga'])})",
                        f"Pita: <b>{pita['nama_produk']}</b> ({_format_rupiah(pita['harga'])})",
                    ]
                    if filler is not None:
                        komponen_lines.append(
                            f"Filler: <b>{filler['nama_produk']}</b> ({_format_rupiah(filler['harga'])})"
                        )
                    komponen_html = "<br/>".join(komponen_lines)
                    st.markdown(
                        f"""
                        <div class="rec-card">
                            <div class="rec-title">#{rank_i} — {item['nama_rekomendasi']}</div>
                            <div class="rec-meta">
                                Total Harga Dinamis: <b>{_format_rupiah(item['harga'])}</b> ·
                                Sisa Budget: <b>{_format_rupiah(item['sisa_budget'])}</b> ·
                                Match Score: <b>{item['match_score']}</b>
                            </div>
                            <div class="rec-meta">{komponen_html}</div>
                            <div class="rec-meta">Alasan: {reasons_text}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                else:
                    st.markdown(
                        f"""
                        <div class="rec-card">
                            <div class="rec-title">#{rank_i} — {item['nama_rekomendasi']} ({item['id_produk']})</div>
                            <div class="rec-meta">
                                Kategori: <b>{item['kategori']}</b> · Harga: <b>{_format_rupiah(item['harga'])}</b> ·
                                Sisa Budget: <b>{_format_rupiah(item['sisa_budget'])}</b> ·
                                Warna: <b>{item['warna']}</b> · Match Score: <b>{item['match_score']}</b>
                            </div>
                            <div class="rec-meta">Alasan: {reasons_text}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

    with col_eval:
        st.subheader("Evaluasi Kuantitatif `Precision@k` (Data Uji Simulasi)")
        valid_eval = eval_df[eval_df["kelompok_evaluasi"] == "Kandidat Valid"]
        extreme_eval = eval_df[eval_df["kelompok_evaluasi"] != "Kandidat Valid"]

        m1, m2, m3 = st.columns(3)
        m1.metric("Precision@1 (28 Skenario Valid)", f"{valid_eval['Precision@1'].mean():.4f}")
        m2.metric("Precision@3 (28 Skenario Valid)", f"{valid_eval['Precision@3'].mean():.4f}")
        m3.metric(
            "Hard Filter Pass (30/30)",
            f"{eval_df['hard_filter_pass'].mean() * 100:.0f}%",
            f"Ekstrem []: {int(extreme_eval['hard_filter_pass'].sum())}/{len(extreme_eval)}",
        )

        rekap_tab = (
            valid_eval.groupby("kategori_uji", as_index=False)
            .agg(
                jumlah_skenario=("id_skenario", "count"),
                Precision_at_1=("Precision@1", "mean"),
                Precision_at_3=("Precision@3", "mean"),
                hard_filter_pass=("hard_filter_pass", "mean"),
            )
        )
        st.dataframe(rekap_tab, width="stretch", hide_index=True)

        with st.expander("Lihat Detail Hasil Evaluasi 30 Skenario"):
            st.dataframe(eval_df, width="stretch", hide_index=True)

        with st.expander("Cara Membaca Metrik Evaluasi & Cara Kerja Buket Dinamis"):
            st.markdown(
                """
                - **Precision@1 & Precision@3 (`1.0000` pada 28 skenario valid):** Seluruh rekomendasi teratas sesuai acara, warna, stok tersedia, dan tidak pernah melebihi budget.
                - **Hard Filter Pass (`30/30`):** 2 skenario di bawah harga komponen termurah (`Rp5.000` dan `Rp0`) aman mengembalikan `[]` tanpa membocorkan produk mahal.
                - **Dynamic Custom Bouquet Matcher:** Budget `< Rp50.000` menampilkan komponen satuan, sedangkan budget `>= Rp50.000` merakit jumlah tangkai bunga otomatis (`Wrap Rp25.000 + Pita Rp12.000`, ditambah `Filler Rp10.000` bila `>= Rp90.000`).
                """
            )
