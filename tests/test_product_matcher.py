"""Unit test pytest untuk Dynamic Custom Bouquet Matcher, hard filter, dan edge cases."""

from pathlib import Path
import pytest

from src.product_matcher import (
    OFFICIAL_OCCASIONS,
    ProductMatcher,
    load_catalog,
    match_products,
    parse_color_input,
)


CATALOG_CSV = Path(__file__).resolve().parent.parent / "data" / "katalog_produk.csv"
REQUIRED_RESPONSE_KEYS = {
    "id_produk",
    "nama_produk",
    "nama_rekomendasi",
    "kategori",
    "tipe_rekomendasi",
    "detail_komponen",
    "harga",
    "sisa_budget",
    "acara",
    "warna",
    "match_reasons",
    "match_score",
}


@pytest.fixture(scope="module")
def catalog_df():
    """Memuat katalog asli UMKM dari data/katalog_produk.csv."""
    return load_catalog(CATALOG_CSV)


def test_catalog_schema_and_integrity(catalog_df) -> None:
    """Memastikan skema kolom wajib, format PRD-xxx, kategori, dan sumber_data valid."""
    expected_cols = {
        "id_produk",
        "nama_produk",
        "kategori",
        "harga",
        "acara",
        "warna",
        "komponen",
        "status_tersedia",
        "sumber_data",
    }
    assert expected_cols.issubset(set(catalog_df.columns))
    assert len(catalog_df) == 59
    assert catalog_df["id_produk"].iloc[0] == "PRD-001"
    assert catalog_df["id_produk"].iloc[-1] == "PRD-059"
    assert set(catalog_df["sumber_data"].unique()) == {"Primer UMKM Kembang Berseri"}


def test_component_mode_below_50k_and_json_schema(catalog_df) -> None:
    """Budget < Rp50.000 mengembalikan komponen satuan sesuai skema JSON."""
    results = match_products(
        occasion="valentine",
        budget=15_000,
        color="merah",
        top_k=3,
        catalog_df=catalog_df,
    )
    assert len(results) == 3
    for item in results:
        assert set(item.keys()) == REQUIRED_RESPONSE_KEYS
        assert item["tipe_rekomendasi"] == "komponen_satuan"
        assert item["harga"] <= 15_000
        assert item["sisa_budget"] == 15_000 - item["harga"]
        assert "valentine" in item["acara"]
        assert "merah" in item["warna"]
        assert item["match_score"] == 90


@pytest.mark.parametrize("occasion", OFFICIAL_OCCASIONS)
def test_all_six_official_occasions_supported(catalog_df, occasion: str) -> None:
    """Memastikan keenam acara resmi menghasilkan rekomendasi valid di mode komponen & buket."""
    res_item = match_products(occasion=occasion, budget=25_000, color="bebas", top_k=3, catalog_df=catalog_df)
    res_bouquet = match_products(occasion=occasion, budget=175_000, color="bebas", top_k=3, catalog_df=catalog_df)
    assert len(res_item) == 3 and all(r["harga"] <= 25_000 for r in res_item)
    assert len(res_bouquet) == 3 and all(r["harga"] <= 175_000 for r in res_bouquet)


def test_dynamic_bouquet_budget_60000_without_filler(catalog_df) -> None:
    """Budget Rp60.000 (< Rp90.000) merakit 1 tangkai + Wrap (25k) + Pita (12k) = Rp52.000."""
    results = match_products(occasion="wisuda", budget=60_000, color="kuning", top_k=3, catalog_df=catalog_df)
    assert len(results) >= 1
    for item in results:
        assert item["tipe_rekomendasi"] == "buket_dinamis"
        det = item["detail_komponen"]
        assert det["filler"] is None
        assert det["bunga_utama"]["jumlah_tangkai"] == 1
        assert det["biaya_komponen_pelengkap"] == 37_000
        assert item["harga"] == 52_000
        assert item["sisa_budget"] == 8_000
        assert "+ Wrap + Pita" in item["nama_rekomendasi"]
        assert "Filler" not in item["nama_rekomendasi"]


def test_dynamic_bouquet_budget_175000_with_filler(catalog_df) -> None:
    """Budget Rp175.000 (>= Rp90.000) merakit 8 tangkai + Wrap + Pita + Filler = Rp167.000."""
    results = match_products(occasion="valentine", budget=175_000, color="pink/putih", top_k=3, catalog_df=catalog_df)
    assert len(results) == 3
    for item in results:
        assert set(item.keys()) == REQUIRED_RESPONSE_KEYS
        assert item["tipe_rekomendasi"] == "buket_dinamis"
        det = item["detail_komponen"]
        assert det["filler"] is not None
        assert det["biaya_komponen_pelengkap"] == 47_000
        assert det["bunga_utama"]["jumlah_tangkai"] == 8
        assert item["harga"] == 167_000
        assert item["sisa_budget"] == 8_000
        assert item["harga"] <= 175_000
        assert "Buket 8 Tangkai" in item["nama_rekomendasi"]
        assert "+ Wrap + Pita + Filler" in item["nama_rekomendasi"]


def test_dynamic_bouquet_budget_225000_11_stems(catalog_df) -> None:
    """Budget Rp225.000 merakit 11 tangkai + Wrap + Pita + Filler = Rp212.000 (sisa Rp13.000)."""
    results = match_products(occasion="anniversary", budget=225_000, color="pink", top_k=3, catalog_df=catalog_df)
    assert len(results) == 3
    first = results[0]
    assert first["tipe_rekomendasi"] == "buket_dinamis"
    assert first["detail_komponen"]["bunga_utama"]["jumlah_tangkai"] == 11
    assert first["harga"] == 212_000
    assert first["sisa_budget"] == 13_000
    assert first["nama_rekomendasi"].startswith("Buket 11 Tangkai ")


def test_multi_color_and_bebas_scoring(catalog_df) -> None:
    """Menguji input multi-warna ('pink/putih', 'hitam/biru') dan warna 'bebas' / None."""
    res_pp = match_products(occasion="valentine", budget=25_000, color="pink/putih", top_k=5, catalog_df=catalog_df)
    assert len(res_pp) == 5
    for item in res_pp:
        assert bool({c.strip() for c in item["warna"].split(",")} & {"pink", "putih"})

    res_bebas = match_products(occasion="hari ibu", budget=25_000, color="bebas", top_k=3, catalog_df=catalog_df)
    res_none = match_products(occasion="hari ibu", budget=25_000, color=None, top_k=3, catalog_df=catalog_df)
    assert res_bebas == res_none
    assert all(r["match_score"] == 75 for r in res_bebas)


def test_budget_below_cheapest_and_invalid_inputs_return_empty(catalog_df) -> None:
    """Budget < Rp10.000, <= 0, atau string kosong wajib mengembalikan [] tanpa crash."""
    assert match_products(occasion="valentine", budget=5_000, color="pink", catalog_df=catalog_df) == []
    assert match_products(occasion="valentine", budget=9_999, color="bebas", catalog_df=catalog_df) == []
    assert match_products(occasion="valentine", budget=-10_000, color="merah", catalog_df=catalog_df) == []
    assert match_products(occasion="valentine", budget=0, color="merah", catalog_df=catalog_df) == []
    assert match_products(occasion="", budget=175_000, color="merah", catalog_df=catalog_df) == []
    assert match_products(occasion=None, budget=175_000, color="merah", catalog_df=catalog_df) == []
    assert match_products(occasion="valentine", budget=175_000, top_k=0, catalog_df=catalog_df) == []


def test_unavailable_status_tersedia_false_and_unavailable_color(catalog_df) -> None:
    """Produk status_tersedia == False tidak muncul, dan warna tak tersedia return []."""
    modified = catalog_df.copy()
    modified.loc[modified["kategori"] == "bunga", "status_tersedia"] = False

    results = match_products(occasion="valentine", budget=25_000, color="merah", top_k=10, catalog_df=modified)
    assert len(results) >= 1
    assert all(r["kategori"] != "bunga" for r in results)

    assert match_products(occasion="anniversary", budget=225_000, color="silver", catalog_df=catalog_df) == []
    assert parse_color_input("  Pink / Putih ") == ["pink", "putih"]


def test_product_matcher_wrapper(catalog_df) -> None:
    """Memvalidasi class wrapper ProductMatcher.match()."""
    matcher = ProductMatcher(catalog_df=catalog_df)
    recs = matcher.match(occasion="wisuda", budget=175_000, color="kuning", top_k=2)
    assert len(recs) == 2
    assert all(r["tipe_rekomendasi"] == "buket_dinamis" and r["harga"] <= 175_000 for r in recs)
