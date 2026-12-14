import time

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="Dashboard Penjualan", page_icon="📊", layout="wide")

# ---------------------------------------------------------------- Data dummy
END = pd.Timestamp("2026-12-14")  # tanggal "hari ini" pada data
CATEGORIES = {  # kategori: (harga min, harga maks)
    "Elektronik": (500_000, 5_000_000),
    "Fashion": (100_000, 900_000),
    "Rumah Tangga": (80_000, 1_200_000),
    "Kecantikan": (50_000, 600_000),
    "Olahraga": (150_000, 1_500_000),
}
REGIONS = ["Sumatera", "Jawa", "Kalimantan", "Sulawesi", "Bali & Nusa Tenggara"]
REGION_WEIGHTS = [0.20, 0.45, 0.12, 0.13, 0.10]
PALETTE = ["#4f46e5", "#818cf8", "#0ea5e9", "#14b8a6", "#f59e0b"]
PAGE_SIZE = 8


def make_rows(day, n, rng, start_id):
    cats = rng.choice(list(CATEGORIES), n)
    rows = []
    for i, cat in enumerate(cats):
        lo, hi = CATEGORIES[cat]
        qty = int(rng.integers(1, 5))
        price = round(rng.uniform(lo, hi) / 1000) * 1000
        rows.append({
            "id": f"TRX-{start_id + i:05d}",
            "tanggal": day,
            "kategori": cat,
            "wilayah": rng.choice(REGIONS, p=REGION_WEIGHTS),
            "jumlah": qty,
            "pendapatan": price * qty,
        })
    return rows


@st.cache_data
def seed_data():
    rng = np.random.default_rng(42)
    rows, next_id = [], 1
    for d in range(364, -1, -1):
        n = int(rng.integers(2, 5)) + (1 if d < 120 else 0)  # tren naik 120 hari terakhir
        rows += make_rows(END - pd.Timedelta(days=d), n, rng, next_id)
        next_id += n
    return pd.DataFrame(rows)


if "tx" not in st.session_state:
    st.session_state.tx = seed_data().copy()
    st.session_state.last_tick = time.time()
    st.session_state.rng = np.random.default_rng()


def idr(x):
    return "Rp " + f"{x:,.0f}".replace(",", ".")


# ---------------------------------------------------------------- Top bar
c_logo, c_title, c_live = st.columns([0.6, 6, 2], vertical_alignment="center")
c_logo.markdown("## 📊")
c_title.markdown("## Dashboard Penjualan E-commerce")
live = c_live.toggle("Live update", value=True)
dot = "#10b981" if live else "#94a3b8"
c_live.markdown(
    f"<span style='color:{dot}'>●</span> {'Live' if live else 'Dijeda'}", unsafe_allow_html=True
)

# ---------------------------------------------------------------- Filter panel
with st.container(border=True):
    f1, f2, f3, f4 = st.columns(4)
    period = f1.selectbox("Rentang waktu", [30, 90, 180], index=1, format_func=lambda d: f"{d} hari terakhir")
    gran = f2.selectbox("Interval grafik", ["Harian", "Mingguan", "Bulanan"])
    cat = f3.selectbox("Kategori produk", ["Semua"] + list(CATEGORIES))
    reg = f4.selectbox("Wilayah", ["Semua"] + REGIONS)


# ---------------------------------------------------------------- Dashboard
def dashboard():
    # Simulasi transaksi baru tiap ~5 detik
    if live and time.time() - st.session_state.last_tick >= 4.5:
        tx = st.session_state.tx
        new = make_rows(END, 1, st.session_state.rng, len(tx) + 1)
        st.session_state.tx = pd.concat([tx, pd.DataFrame(new)], ignore_index=True)
        st.session_state.last_tick = time.time()

    df = st.session_state.tx
    if cat != "Semua":
        df = df[df.kategori == cat]
    if reg != "Semua":
        df = df[df.wilayah == reg]

    start = END - pd.Timedelta(days=period - 1)
    prev_start = END - pd.Timedelta(days=2 * period - 1)
    cur = df[df.tanggal >= start]
    prev = df[(df.tanggal >= prev_start) & (df.tanggal < start)]

    total, prev_total = cur.pendapatan.sum(), prev.pendapatan.sum()
    growth = (total - prev_total) / prev_total * 100 if prev_total else 0.0

    # KPI
    k1, k2, k3, k4 = st.columns(4)
    for col, label, value, delta in [
        (k1, "Total pendapatan", idr(total), None),
        (k2, "Jumlah transaksi", f"{len(cur):,}".replace(",", "."), None),
        (k3, "Rata-rata penjualan", idr(cur.pendapatan.mean() if len(cur) else 0), None),
        (k4, "Pertumbuhan", f"{growth:+.1f}%", f"{growth:+.1f}% vs periode lalu"),
    ]:
        with col.container(border=True):
            st.metric(label, value, delta)  # hijau jika naik, merah jika turun

    # Grafik
    rule = {"Harian": "D", "Mingguan": "W", "Bulanan": "MS"}[gran]
    trend = cur.set_index("tanggal").pendapatan.resample(rule).sum().reset_index()
    g1, g2 = st.columns([2, 1])
    with g1.container(border=True):
        st.subheader("Tren pendapatan")
        fig = px.line(trend, x="tanggal", y="pendapatan", color_discrete_sequence=[PALETTE[0]])
        fig.update_traces(line_width=3, hovertemplate="%{x|%d %b %Y}<br>Rp %{y:,.0f}<extra></extra>")
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=320, xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, use_container_width=True)
    with g2.container(border=True):
        st.subheader("Distribusi wilayah")
        by_reg = cur.groupby("wilayah", as_index=False).pendapatan.sum()
        fig = px.pie(by_reg, names="wilayah", values="pendapatan", hole=0.55, color_discrete_sequence=PALETTE)
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=320, legend=dict(orientation="h", y=-0.1))
        st.plotly_chart(fig, use_container_width=True)
    with st.container(border=True):
        st.subheader("Kategori terlaris")
        by_cat = cur.groupby("kategori", as_index=False).pendapatan.sum().sort_values("pendapatan", ascending=False)
        fig = px.bar(by_cat, x="kategori", y="pendapatan", color_discrete_sequence=[PALETTE[1]])
        fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), height=300, xaxis_title=None, yaxis_title=None)
        st.plotly_chart(fig, use_container_width=True)

    # Tabel
    with st.container(border=True):
        st.subheader("Rincian transaksi")
        q = st.text_input("Cari", placeholder="ID, kategori, wilayah, atau tanggal", label_visibility="collapsed")
        table = cur.sort_values(["tanggal", "id"], ascending=False).copy()
        table["tanggal"] = table.tanggal.dt.strftime("%Y-%m-%d")
        if q:
            mask = table.astype(str).apply(lambda c: c.str.contains(q, case=False, regex=False)).any(axis=1)
            table = table[mask]
        pages = max(1, -(-len(table) // PAGE_SIZE))
        st.session_state.page = min(st.session_state.get("page", 1), pages)
        page = st.number_input("Halaman", 1, pages, key="page")
        st.dataframe(
            table.iloc[(page - 1) * PAGE_SIZE : page * PAGE_SIZE],
            hide_index=True,
            use_container_width=True,
            column_config={
                "id": "ID", "tanggal": "Tanggal", "kategori": "Kategori", "wilayah": "Wilayah",
                "jumlah": "Jumlah",
                "pendapatan": st.column_config.NumberColumn("Pendapatan", format="Rp %d"),
            },
        )
        st.caption(f"{len(table)} transaksi · halaman {page} dari {pages}")


# Fragment dijalankan ulang tiap 5 detik saat Live aktif, tanpa mengulang seluruh halaman
st.fragment(run_every="5s" if live else None)(dashboard)()
