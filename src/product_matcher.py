"""Engine rekomendasi produk (Dynamic Custom Bouquet Matcher) untuk BloomCraft AI (DS-2).

Modul ini mem-parsing katalog mentah UMKM Kembang Berseri (`.txt`) menjadi
dataset terstruktur `data/katalog_produk.csv` dan menyediakan fungsi produksi
`load_catalog`, `match_products`, serta class `ProductMatcher` untuk integrasi
backend FastAPI (`ai-service` / AE-2) dan dashboard Streamlit.
"""

from __future__ import annotations

from pathlib import Path
import re
from typing import Any, Optional, Sequence, Union

import pandas as pd


OFFICIAL_OCCASIONS: tuple[str, ...] = (
    "anniversary",
    "ulang tahun",
    "wisuda",
    "just because flowers",
    "hari ibu",
    "valentine",
)

VALID_CATEGORIES: tuple[str, ...] = ("bunga", "wrap", "pita", "filler")

DEFAULT_ASSEMBLY_FEE: int = 20_000
BOUQUET_MODE_MIN_BUDGET: int = 50_000
FILLER_INCLUDE_MIN_BUDGET: int = 90_000
DEFAULT_CATALOG_CSV: Path = Path(__file__).resolve().parent.parent / "data" / "katalog_produk.csv"
SUMBER_DATA_PRIMER: str = "Primer UMKM Kembang Berseri"

COLOR_SYNONYMS: dict[str, str] = {
    "cokelat": "coklat",
    "brown": "coklat",
    "marun": "maroon",
    "fuchsia": "fuschia",
    "orange": "oranye",
    "violet": "ungu",
    "purple": "ungu",
    "cream": "krem",
    "navy": "dongker",
    "white": "putih",
    "red": "merah",
    "blue": "biru",
    "black": "hitam",
    "yellow": "kuning",
    "green": "hijau",
    "sage": "sage",
    "merah_tua": "maroon",
}

NEUTRAL_COLORS: frozenset[str] = frozenset({"netral", "putih", "krem", "coklat", "hitam"})

OCCASION_PROFILES: dict[str, dict[str, frozenset[str]]] = {
    "valentine": {
        "flowers": frozenset({"mawar", "peony", "tulip", "lily", "lili stargazer", "anyelir pompom"}),
        "colors": frozenset({"merah", "pink", "burgundy", "maroon", "putih", "peach", "pastel", "fuschia"}),
    },
    "anniversary": {
        "flowers": frozenset({"mawar", "peony", "orchid", "calla lily", "tulip", "lily", "lili stargazer"}),
        "colors": frozenset({"merah", "maroon", "burgundy", "putih", "pink", "ungu", "lilac", "krem", "hitam"}),
    },
    "wisuda": {
        "flowers": frozenset({"matahari", "gerbera daisy", "tulip", "lily", "lili kawatbulu", "anthurium"}),
        "colors": frozenset({"kuning", "oranye", "biru", "dongker", "hitam", "putih", "coklat", "hijau"}),
    },
    "ulang tahun": {
        "flowers": frozenset({"matahari", "gerbera daisy", "tulip", "anyelir pompom", "peony", "mawar", "lily"}),
        "colors": frozenset({"kuning", "pink", "oranye", "biru", "ungu", "lilac", "peach", "pastel", "hijau", "coklat"}),
    },
    "hari ibu": {
        "flowers": frozenset({"anyelir pompom", "orchid", "lily", "lili stargazer", "peony", "calla lily", "gerbera daisy"}),
        "colors": frozenset({"pink", "putih", "ungu", "lilac", "krem", "pastel", "peach", "coklat"}),
    },
    "just because flowers": {
        "flowers": frozenset({"gerbera daisy", "tulip", "matahari", "anyelir pompom", "lily", "lili kawatbulu", "anthurium"}),
        "colors": frozenset({"putih", "kuning", "pink", "biru", "hijau", "oranye", "lilac", "krem", "pastel", "coklat"}),
    },
}

_FLOWER_TYPES: tuple[str, ...] = (
    "Lili Stargazer",
    "Lili KawatBulu",
    "Gerbera Daisy",
    "Anyelir Pompom",
    "Calla Lily",
    "Matahari",
    "Anthurium",
    "Mawar",
    "Lili",
    "Tulip",
    "Lily",
    "Peony",
    "Orchid",
)

_COLOR_TOKENS: frozenset[str] = frozenset(
    {
        "pink",
        "putih",
        "biru",
        "hitam",
        "merah",
        "ungu",
        "kuning",
        "krem",
        "hijau",
        "oranye",
        "coklat",
        "cokelat",
        "lilac",
        "maroon",
        "marun",
        "burgundy",
        "dongker",
        "fuschia",
        "peach",
        "pastel",
        "sage",
        "merah_tua",
    }
)


def _normalize_single_color(token: str) -> str:
    """Menormalisasi satu token warna ke bentuk standar huruf kecil."""
    cleaned = token.strip().lower().replace(" ", "_")
    return COLOR_SYNONYMS.get(cleaned, cleaned.replace("_", " "))


def parse_color_input(color_input: Optional[Union[str, Sequence[str]]]) -> list[str]:
    """Mengurai input warna tunggal, multi-warna (`pink/putih`), atau `bebas`."""
    if color_input is None:
        return []

    if isinstance(color_input, str):
        raw_text = color_input.strip().lower()
        if not raw_text or raw_text in {"bebas", "all", "any", "semua", "none"}:
            return []
        raw_parts = [p for p in re.split(r"[/,|&+;]+", raw_text) if p.strip()]
    else:
        raw_parts = [str(p).strip().lower() for p in color_input if str(p).strip()]
        if not raw_parts or all(p in {"bebas", "all", "any", "semua", "none"} for p in raw_parts):
            return []

    normalized: list[str] = []
    for part in raw_parts:
        if part in {"bebas", "all", "any", "semua", "none"}:
            continue
        norm = _normalize_single_color(part)
        if norm and norm not in normalized:
            normalized.append(norm)
    return normalized


def normalize_occasion(occasion: Optional[str]) -> Optional[str]:
    """Memvalidasi dan menormalisasi acara terhadap 6 acara resmi sistem AI."""
    if occasion is None or not isinstance(occasion, str):
        return None
    cleaned = " ".join(occasion.strip().lower().split())
    if cleaned in OFFICIAL_OCCASIONS:
        return cleaned
    return None


def _extract_colors_from_tokens(tokens: list[str]) -> list[str]:
    """Mengekstrak dan menormalisasi token warna dari pecahan nama file."""
    joined = "_".join(tokens).lower()
    colors: list[str] = []

    if "merah_tua" in joined:
        for col in ("merah", "maroon"):
            if col not in colors:
                colors.append(col)

    i = 0
    while i < len(tokens):
        low = tokens[i].lower()
        if i + 1 < len(tokens) and f"{low}_{tokens[i + 1].lower()}" == "merah_tua":
            i += 2
            continue
        if low in _COLOR_TOKENS:
            norm = _normalize_single_color(low)
            if norm not in colors:
                colors.append(norm)
            if norm in {"maroon", "burgundy"} and "merah" not in colors:
                colors.append("merah")
            if norm == "lilac" and "ungu" not in colors:
                colors.append("ungu")
        i += 1
    return colors


def _infer_occasions(kategori: str, jenis_utama: str, colors: list[str]) -> list[str]:
    """Memetakan acara resmi yang cocok berdasarkan jenis komponen dan warnanya."""
    color_set = set(colors)
    jenis_lower = jenis_utama.lower()
    matched: list[str] = []

    for occasion in OFFICIAL_OCCASIONS:
        profile = OCCASION_PROFILES[occasion]
        color_hit = bool(color_set & profile["colors"]) or "netral" in color_set
        if kategori == "bunga":
            flower_hit = jenis_lower in profile["flowers"]
            if flower_hit or (color_hit and jenis_lower in {"tulip", "lily", "mawar", "peony"}):
                matched.append(occasion)
        else:
            if color_hit or "netral" in color_set:
                matched.append(occasion)

    if not matched:
        matched.append("just because flowers")
    return matched


def _parse_price_file(price_txt_path: Path) -> dict[str, Any]:
    """Membaca harga seragam per kategori dan biaya rangkai dari `catalog_price.txt`."""
    lines = [line.strip() for line in price_txt_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    category_prices: dict[str, int] = {}
    assembly_fee = DEFAULT_ASSEMBLY_FEE

    idx = 0
    while idx < len(lines):
        line = lines[idx]
        low = line.lower()
        if low.startswith("harga rangkai"):
            digits = re.sub(r"[^\d]", "", line)
            if digits:
                assembly_fee = int(digits)
            idx += 1
            continue

        if "pita" in low and (idx + 1 >= len(lines) or not lines[idx + 1].lower().startswith("rp")):
            k_match = re.search(r"(\d+)\s*k\b", low)
            if k_match:
                category_prices["pita"] = int(k_match.group(1)) * 1_000
            else:
                digits = re.sub(r"[^\d]", "", line)
                if digits:
                    category_prices["pita"] = int(digits)
            idx += 1
            continue

        if idx + 1 < len(lines) and lines[idx + 1].lower().startswith("rp"):
            price_val = int(re.sub(r"[^\d]", "", lines[idx + 1]))
            if low.startswith("filler:"):
                category_prices["filler"] = price_val
            elif low.startswith("wrapping"):
                category_prices["wrap"] = price_val
            elif low.startswith("pita"):
                category_prices["pita"] = price_val
            else:
                category_prices["bunga"] = price_val
            idx += 2
        else:
            idx += 1

    return {
        "category_prices": category_prices,
        "assembly_fee": assembly_fee,
    }


def _parse_single_catalog_item(
    index_num: int,
    filename: str,
    section_category: str,
    category_prices: dict[str, int],
    assembly_fee: int,
) -> dict[str, Any]:
    """Mengubah satu baris nama file `.jpg` dari `catalog.txt` menjadi record standar."""
    stem = Path(filename).stem
    parts = stem.split("_")
    kode_asal = f"{parts[0]}_{parts[1]}"
    body_tokens = parts[2:]

    colors = _extract_colors_from_tokens(body_tokens)
    if section_category == "filler":
        if "monstera" in stem.lower() or "eukaliptus" in stem.lower():
            if "hijau" not in colors:
                colors.append("hijau")
        elif "chamomile" in stem.lower():
            for col in ("putih", "kuning"):
                if col not in colors:
                    colors.append(col)
    if not colors:
        colors = ["netral"]

    body_text = " ".join(body_tokens)
    if section_category == "bunga":
        jenis_utama = "Bunga Lainnya"
        for candidate in _FLOWER_TYPES:
            prefix = candidate.lower().replace(" ", "_")
            if "_".join(body_tokens).lower().startswith(prefix):
                jenis_utama = candidate
                break
        if jenis_utama == "Lili" and "ungu" in "_".join(body_tokens).lower():
            jenis_utama = "Lili KawatBulu"
        nama_produk = body_text
        satuan = "tangkai"
        harga = category_prices.get("bunga", 15_000)
        komponen = f"1 tangkai {nama_produk} ({kode_asal}; {filename})"
    elif section_category == "wrap":
        jenis_utama = "Wrap"
        nama_produk = f"Wrap {body_text}"
        satuan = "set"
        harga = category_prices.get("wrap", 25_000)
        komponen = f"1 set {nama_produk} ({kode_asal}; {filename})"
    elif section_category == "pita":
        jenis_utama = "Pita Satin"
        nama_produk = f"Pita {body_text}"
        satuan = "pcs"
        harga = category_prices.get("pita", 12_000)
        komponen = f"1 pcs {nama_produk} ({kode_asal}; {filename})"
    else:
        jenis_utama = body_text
        nama_produk = f"Filler {body_text}"
        satuan = "pcs"
        harga = category_prices.get("filler", 10_000)
        komponen = f"1 pcs {nama_produk} ({kode_asal}; {filename})"

    occasions = _infer_occasions(section_category, jenis_utama, colors)
    return {
        "id_produk": f"PRD-{index_num:03d}",
        "nama_produk": nama_produk,
        "kategori": section_category,
        "harga": int(harga),
        "acara": ", ".join(occasions),
        "warna": ", ".join(colors),
        "komponen": komponen,
        "status_tersedia": True,
        "sumber_data": SUMBER_DATA_PRIMER,
        "jenis_utama": jenis_utama,
        "satuan": satuan,
        "biaya_rangkai_buket": int(assembly_fee),
        "nama_file_aset": filename,
    }


def parse_catalog_files(
    catalog_txt_path: Union[str, Path],
    price_txt_path: Union[str, Path],
    output_csv_path: Optional[Union[str, Path]] = None,
) -> pd.DataFrame:
    """Mem-parsing `catalog.txt` dan `catalog_price.txt` menjadi dataset CSV katalog bersih."""
    cat_path = Path(catalog_txt_path)
    prc_path = Path(price_txt_path)
    price_info = _parse_price_file(prc_path)

    section_map = {
        "katalog bunga": "bunga",
        "02_wrap": "wrap",
        "03_pita": "pita",
        "04_filler": "filler",
    }

    records: list[dict[str, Any]] = []
    current_section: Optional[str] = None
    counter = 0
    for raw_line in cat_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        low = line.lower()
        if low in section_map:
            current_section = section_map[low]
            continue
        if line.lower().endswith(".jpg") and current_section is not None:
            counter += 1
            records.append(
                _parse_single_catalog_item(
                    index_num=counter,
                    filename=line,
                    section_category=current_section,
                    category_prices=price_info["category_prices"],
                    assembly_fee=price_info["assembly_fee"],
                )
            )

    df = pd.DataFrame(records)
    if output_csv_path is not None:
        out_path = Path(output_csv_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(out_path, index=False, encoding="utf-8")
    return df


def _prepare_catalog_frame(df: pd.DataFrame) -> pd.DataFrame:
    """Menyiapkan kolom bantu set warna/acara dan tipe data bersih."""
    prepared = df.copy()
    prepared["harga"] = pd.to_numeric(prepared["harga"], errors="coerce").fillna(-1).astype(int)
    if "status_tersedia" in prepared.columns:
        prepared["status_tersedia"] = prepared["status_tersedia"].map(
            lambda v: v if isinstance(v, bool) else str(v).strip().lower() in {"true", "1", "yes"}
        )
    else:
        prepared["status_tersedia"] = True

    prepared["_color_set"] = prepared["warna"].fillna("").apply(
        lambda x: frozenset(_normalize_single_color(c) for c in re.split(r"[,;/]+", str(x)) if c.strip())
    )
    prepared["_occasion_set"] = prepared["acara"].fillna("").apply(
        lambda x: frozenset(a.strip().lower() for a in re.split(r"[,;]+", str(x)) if a.strip())
    )
    return prepared


def load_catalog(csv_path: Union[str, Path] = DEFAULT_CATALOG_CSV) -> pd.DataFrame:
    """Memuat katalog produk terstruktur dari berkas CSV."""
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"File katalog tidak ditemukan: {path}")
    raw_df = pd.read_csv(path, encoding="utf-8")
    return _prepare_catalog_frame(raw_df)


def _score_single_row(
    row: pd.Series,
    norm_occasion: str,
    requested_colors: list[str],
    price_val: int,
    budget_val: int,
) -> tuple[int, list[str]]:
    """Menghitung skor +50/+30|+15/+10 beserta alasan pencocokan."""
    score = 0
    reasons: list[str] = []

    if norm_occasion in row["_occasion_set"]:
        score += 50
        reasons.append(f"Acara cocok: {norm_occasion}")

    if not requested_colors:
        score += 15
        reasons.append("Warna fleksibel (bebas)")
    else:
        matched_cols = sorted(row["_color_set"] & set(requested_colors))
        if matched_cols:
            score += 30
            reasons.append(f"Warna cocok: {', '.join(matched_cols)}")

    if 0.60 * budget_val <= price_val <= budget_val:
        score += 10
        reasons.append("Efisiensi budget optimal (60%-100%)")
    else:
        reasons.append("Dalam batas anggaran")

    return score, reasons


def _match_single_components(
    df: pd.DataFrame,
    norm_occasion: str,
    budget_val: int,
    requested_colors: list[str],
    top_k: int,
) -> list[dict[str, Any]]:
    """Mengembalikan Top-K komponen satuan untuk budget < Rp50.000 (atau fallback)."""
    filtered = df[(df["status_tersedia"]) & (df["harga"] >= 0) & (df["harga"] <= budget_val)].copy()
    if filtered.empty:
        return []

    if requested_colors:
        req_set = set(requested_colors)
        filtered = filtered[filtered["_color_set"].apply(lambda cset: bool(cset & req_set))].copy()
        if filtered.empty:
            return []

    records: list[dict[str, Any]] = []
    for _, row in filtered.iterrows():
        price_val = int(row["harga"])
        score, reasons = _score_single_row(row, norm_occasion, requested_colors, price_val, budget_val)
        records.append(
            {
                "id_produk": str(row["id_produk"]),
                "nama_produk": str(row["nama_produk"]),
                "nama_rekomendasi": str(row["nama_produk"]),
                "kategori": str(row["kategori"]),
                "tipe_rekomendasi": "komponen_satuan",
                "detail_komponen": {
                    "komponen_satuan": {
                        "id_produk": str(row["id_produk"]),
                        "nama_produk": str(row["nama_produk"]),
                        "kategori": str(row["kategori"]),
                        "jumlah": 1,
                        "harga_satuan": price_val,
                        "subtotal": price_val,
                    }
                },
                "harga": price_val,
                "sisa_budget": budget_val - price_val,
                "acara": str(row["acara"]),
                "warna": str(row["warna"]),
                "match_reasons": reasons,
                "match_score": int(score),
                "_budget_gap": budget_val - price_val,
            }
        )

    records.sort(key=lambda r: (-r["match_score"], r["_budget_gap"], r["id_produk"]))
    output: list[dict[str, Any]] = []
    for rec in records[:top_k]:
        rec.pop("_budget_gap", None)
        output.append(rec)
    return output


def _pick_companion_component(
    df: pd.DataFrame,
    kategori: str,
    norm_occasion: str,
    requested_colors: list[str],
) -> Optional[dict[str, Any]]:
    """Memilih 1 komponen pelengkap (`wrap`, `pita`, atau `filler`) terbaik."""
    pool = df[(df["kategori"] == kategori) & (df["status_tersedia"]) & (df["harga"] >= 0)].copy()
    if pool.empty:
        return None

    # Prioritaskan warna cocok -> warna netral -> seluruh pool kategori
    if requested_colors:
        req_set = set(requested_colors)
        color_hits = pool[pool["_color_set"].apply(lambda cs: bool(cs & req_set))]
        if not color_hits.empty:
            pool = color_hits
        else:
            neutral_hits = pool[pool["_color_set"].apply(lambda cs: bool(cs & NEUTRAL_COLORS))]
            if not neutral_hits.empty:
                pool = neutral_hits

    scored: list[tuple[int, int, str, dict[str, Any]]] = []
    for _, row in pool.iterrows():
        occ_hit = 1 if norm_occasion in row["_occasion_set"] else 0
        col_hit = len(row["_color_set"] & set(requested_colors)) if requested_colors else 0
        item = {
            "id_produk": str(row["id_produk"]),
            "nama_produk": str(row["nama_produk"]),
            "kategori": str(row["kategori"]),
            "warna": str(row["warna"]),
            "harga": int(row["harga"]),
        }
        scored.append((occ_hit, col_hit, item["id_produk"], item))

    scored.sort(key=lambda t: (-t[0], -t[1], t[2]))
    return scored[0][3]


def match_products(
    occasion: Optional[str],
    budget: Optional[Union[int, float]],
    color: Optional[Union[str, Sequence[str]]] = None,
    top_k: int = 3,
    catalog_df: Optional[pd.DataFrame] = None,
    csv_path: Union[str, Path] = DEFAULT_CATALOG_CSV,
) -> list[dict[str, Any]]:
    """Merakit rekomendasi komponen satuan atau buket dinamis berbasis harga asli katalog.

    Aturan:
    - Jika ``budget <= 0`` atau ``budget < harga komponen minimal`` (mis. `< Rp10.000`): return ``[]``.
    - Jika ``budget < Rp50.000``: kembalikan Top-K komponen satuan (bunga/filler/pita/wrap)
      yang sesuai acara, warna, dan ``harga <= budget``.
    - Jika ``budget >= Rp50.000``: rakit Top-K paket buket dinamis menggunakan:
      * 1 ``wrap`` (Rp25.000) + 1 ``pita`` (Rp12.000), serta 1 ``filler`` (Rp10.000) bila ``budget >= Rp90.000``.
      * ``jumlah_tangkai = sisa_budget // harga_bunga`` (minimal 1 tangkai).
      * ``total_harga = (jumlah_tangkai * harga_bunga) + biaya_komponen_pelengkap <= budget``.
      Jika sisa anggaran belum cukup untuk minimal 1 tangkai bunga + pelengkap (mis. Rp50.000),
      sistem otomatis kembali ke mode komponen satuan agar tetap mematuhi ``harga <= budget``.
    """
    if top_k is None or top_k <= 0 or budget is None or isinstance(budget, bool):
        return []
    try:
        budget_val = int(budget)
    except (TypeError, ValueError):
        return []
    if budget_val <= 0:
        return []

    if occasion is None or not isinstance(occasion, str) or not occasion.strip():
        return []
    norm_occasion = normalize_occasion(occasion)
    if norm_occasion is None:
        return []

    df = _prepare_catalog_frame(catalog_df) if catalog_df is not None else load_catalog(csv_path)
    available_df = df[(df["status_tersedia"]) & (df["harga"] >= 0)]
    if available_df.empty:
        return []

    min_component_price = int(available_df["harga"].min())
    if budget_val < min_component_price:
        return []

    requested_colors = parse_color_input(color)

    # Mode komponen satuan untuk anggaran < Rp50.000
    if budget_val < BOUQUET_MODE_MIN_BUDGET:
        return _match_single_components(available_df, norm_occasion, budget_val, requested_colors, top_k)

    # Mode rakitan buket dinamis untuk anggaran >= Rp50.000
    wrap_item = _pick_companion_component(available_df, "wrap", norm_occasion, requested_colors)
    pita_item = _pick_companion_component(available_df, "pita", norm_occasion, requested_colors)
    filler_item = (
        _pick_companion_component(available_df, "filler", norm_occasion, requested_colors)
        if budget_val >= FILLER_INCLUDE_MIN_BUDGET
        else None
    )

    if wrap_item is None or pita_item is None:
        return _match_single_components(available_df, norm_occasion, budget_val, requested_colors, top_k)

    biaya_pelengkap = int(wrap_item["harga"]) + int(pita_item["harga"]) + (
        int(filler_item["harga"]) if filler_item is not None else 0
    )
    sisa_untuk_bunga = budget_val - biaya_pelengkap

    flowers_pool = available_df[available_df["kategori"] == "bunga"].copy()
    if requested_colors:
        req_set = set(requested_colors)
        flowers_pool = flowers_pool[flowers_pool["_color_set"].apply(lambda cs: bool(cs & req_set))].copy()
        if flowers_pool.empty:
            return []

    bouquet_candidates: list[dict[str, Any]] = []
    for _, row in flowers_pool.iterrows():
        flower_price = int(row["harga"])
        if flower_price <= 0:
            continue
        jumlah_tangkai = sisa_untuk_bunga // flower_price
        if jumlah_tangkai < 1:
            continue

        bunga_subtotal = jumlah_tangkai * flower_price
        total_harga = bunga_subtotal + biaya_pelengkap
        if total_harga > budget_val:
            continue

        sisa_budget = budget_val - total_harga
        score, base_reasons = _score_single_row(row, norm_occasion, requested_colors, total_harga, budget_val)
        pelengkap_label = "Wrap + Pita + Filler" if filler_item is not None else "Wrap + Pita"
        nama_rekomendasi = f"Buket {jumlah_tangkai} Tangkai {row['nama_produk']} + {pelengkap_label}"

        reasons = list(base_reasons)
        reasons.append(f"Rakitan dinamis: {jumlah_tangkai} tangkai bunga + {pelengkap_label}")

        bouquet_candidates.append(
            {
                "id_produk": str(row["id_produk"]),
                "nama_produk": nama_rekomendasi,
                "nama_rekomendasi": nama_rekomendasi,
                "kategori": "buket_dinamis",
                "tipe_rekomendasi": "buket_dinamis",
                "detail_komponen": {
                    "bunga_utama": {
                        "id_produk": str(row["id_produk"]),
                        "nama_produk": str(row["nama_produk"]),
                        "warna": str(row["warna"]),
                        "jumlah_tangkai": int(jumlah_tangkai),
                        "harga_satuan": flower_price,
                        "subtotal": bunga_subtotal,
                    },
                    "wrap": wrap_item,
                    "pita": pita_item,
                    "filler": filler_item,
                    "biaya_komponen_pelengkap": biaya_pelengkap,
                },
                "harga": total_harga,
                "sisa_budget": sisa_budget,
                "acara": str(row["acara"]),
                "warna": str(row["warna"]),
                "match_reasons": reasons,
                "match_score": int(score),
                "_budget_gap": sisa_budget,
            }
        )

    if not bouquet_candidates:
        # Jika budget mis. Rp50.000 (< Rp52.000 minimum 1 tangkai + wrap + pita),
        # kembalikan komponen satuan yang masuk anggaran.
        return _match_single_components(available_df, norm_occasion, budget_val, requested_colors, top_k)

    bouquet_candidates.sort(key=lambda r: (-r["match_score"], r["_budget_gap"], r["id_produk"]))
    results: list[dict[str, Any]] = []
    for rec in bouquet_candidates[:top_k]:
        rec.pop("_budget_gap", None)
        results.append(rec)
    return results


class ProductMatcher:
    """Wrapper berbasis objek untuk matching produk & rakitan buket dinamis."""

    def __init__(
        self,
        catalog_df: Optional[pd.DataFrame] = None,
        catalog_csv_path: Union[str, Path] = DEFAULT_CATALOG_CSV,
        assembly_fee: int = DEFAULT_ASSEMBLY_FEE,
    ) -> None:
        self.catalog = _prepare_catalog_frame(catalog_df) if catalog_df is not None else load_catalog(catalog_csv_path)
        self.assembly_fee = int(assembly_fee)

    def match(
        self,
        occasion: Optional[str],
        budget: Optional[Union[int, float]],
        color: Optional[Union[str, Sequence[str]]] = None,
        top_k: int = 3,
    ) -> list[dict[str, Any]]:
        """Memanggil `match_products` menggunakan katalog yang sudah dimuat."""
        return match_products(
            occasion=occasion,
            budget=budget,
            color=color,
            top_k=top_k,
            catalog_df=self.catalog,
        )
