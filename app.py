import pandas as pd
import plotly.express as px
import streamlit as st

import lbp

st.set_page_config(page_title="Dashboard Penjualan LBP", page_icon="📊", layout="wide")

PALETTE = ["#4f46e5", "#818cf8", "#0ea5e9", "#14b8a6", "#f59e0b", "#ec4899", "#8b5cf6", "#64748b"]


@st.cache_data(show_spinner=False)
def load(files, dedupe):
    return lbp.load(files, dedupe)


def idr(x):
    return "Rp " + f"{x:,.0f}".replace(",", ".")


def num(x):
    return f"{x:,.0f}".replace(",", ".")


# ------------------------------------------------------------- Top bar
h1, h2 = st.columns([3, 2], vertical_alignment="center")
h1.markdown("## 📊 Dashboard Penjualan LBP")
status = h2.empty()

# ------------------------------------------------------------- Upload
with st.expander("📁 Data sumber", expanded=not st.session_state.get("files")):
    files = st.file_uploader("Unggah file LBP (.txt, .csv, .xlsx). Boleh beberapa file sekaligus.", type=["txt", "csv", "xlsx", "xls"], accept_multiple_files=True, key="files")
    dedupe = st.checkbox("Hapus baris yang persis sama (jika file saling tumpang tindih)") if files and len(files) > 1 else False

if not files:
    status.markdown("<div style='text-align:right'><span style='color:#94a3b8'>●</span> Belum ada data</div>", unsafe_allow_html=True)
    st.info("Unggah file LBP di atas untuk menampilkan dashboard. Data diproses di sesi Anda dan tidak disimpan.")
    st.stop()

try:
    with st.spinner("Membaca data..."):
        df, notes = load(tuple((f.name, f.getvalue()) for f in files), dedupe)
except Exception as e:
    st.error(f"Gagal membaca file. {e}")
    st.stop()

for n in notes:
    st.warning(n)
if df.empty:
    st.error("Tidak ada baris data yang valid di file ini.")
    st.stop()

d_min, d_max = df.tgl.min().date(), df.tgl.max().date()
status.markdown(
    f"<div style='text-align:right'><span style='color:#10b981'>●</span> Data dimuat · {num(len(df))} baris · "
    f"{d_min:%d/%m/%Y} – {d_max:%d/%m/%Y}</div>", unsafe_allow_html=True)

# ------------------------------------------------------------- Filter
sb = st.sidebar
sb.header("Filter")
span = (d_max - d_min).days + 1
presets = ["7 hari terakhir", "14 hari terakhir", "Semua data", "Kustom"]
preset = sb.radio("Rentang waktu", presets, index=0 if span >= 14 else 2)
if preset == "Kustom":
    picked = sb.date_input("Pilih tanggal", (d_min, d_max), min_value=d_min, max_value=d_max)
    if len(picked) != 2:
        st.info("Pilih tanggal akhir untuk melanjutkan.")
        st.stop()
    start, end = pd.Timestamp(picked[0]), pd.Timestamp(picked[1])
elif preset == "Semua data":
    start, end = pd.Timestamp(d_min), pd.Timestamp(d_max)
else:
    n = 7 if preset.startswith("7") else 14
    start, end = max(pd.Timestamp(d_min), pd.Timestamp(d_max) - pd.Timedelta(days=n - 1)), pd.Timestamp(d_max)

mask = pd.Series(True, index=df.index)
for label, col in [("Kabupaten", "kabupaten"), ("Channel", "channel"), ("Tim sales", "salesforce"), ("Salesman", "salesman"), ("Merek", "merek")]:
    sel = sb.multiselect(label, sorted(df[col].cat.categories), placeholder="Semua")
    if sel:
        mask &= df[col].isin(sel)
base = df[mask]
mode = sb.radio("Ukuran grafik", ["Penjualan (Rp)", "Qty (pcs)"], horizontal=True)
rp = mode.startswith("Penjualan")
VCOL, SCALE = ("total", 1e6) if rp else ("qty", 1)
UNIT = "Rp juta" if rp else "pcs"
HOVER = "Rp %{x:,.1f} jt" if rp else "%{x:,.0f} pcs"

cur = base[(base.tgl >= start) & (base.tgl <= end)]
days = (end - start).days + 1
prev_start = start - pd.Timedelta(days=days)
prev = base[(base.tgl >= prev_start) & (base.tgl < start)]
has_prev = prev_start >= pd.Timestamp(d_min)

if cur.empty:
    st.warning("Tidak ada transaksi untuk kombinasi filter ini. Longgarkan filter di sidebar.")
    st.stop()

# ------------------------------------------------------------- KPI
net = cur.total.sum()
fakt = cur[cur.tipe == "F"].faktur.nunique()
growth = (net - prev.total.sum()) / prev.total.sum() * 100 if has_prev and prev.total.sum() else None

row1 = st.columns(4)
row2 = st.columns(4)
cards = [
    (row1[0], "Penjualan bersih", idr(net), None, "Setelah diskon, promo, dan retur."),
    (row1[1], "Jumlah faktur", num(fakt), None, "Faktur penjualan (tipe F)."),
    (row1[2], "Rata-rata per faktur", idr(net / fakt if fakt else 0), None, "Penjualan bersih ÷ jumlah faktur."),
    (row1[3], "Pertumbuhan", f"{growth:+.1f}%" if growth is not None else "–", f"{growth:+.1f}%" if growth is not None else None,
     f"Dibanding {days} hari sebelumnya." if growth is not None else "Belum ada periode pembanding di data."),
    (row2[0], "Outlet aktif", num(cur.no_outlet.nunique()), None, "Outlet yang bertransaksi."),
    (row2[1], "Total qty", num(cur.qty.sum()) + " pcs", None, "Qty retur sudah dikurangkan."),
    (row2[2], "Diskon & promo", idr(cur.diskon.sum()), None, "DISC + DISC1KH + PROAMOUNT."),
    (row2[3], "Retur", idr(-cur[cur.tipe == "R"].total.sum()), None, "Nilai retur (tipe R)."),
]
for col, label, value, delta, tip in cards:
    with col.container(border=True):
        st.metric(label, value, delta, help=tip)  # hijau jika naik, merah jika turun

# ------------------------------------------------------------- Grafik
def style(fig, h):
    fig.update_layout(separators=",.", margin=dict(l=0, r=0, t=10, b=0), height=h, showlegend=False)
    return fig


def hbar(d, by, n, color):
    g = d.groupby(by, observed=True)[VCOL].sum().nlargest(n).reset_index()
    g["v"] = g[VCOL] / SCALE
    fig = px.bar(g, x="v", y=by, orientation="h", color_discrete_sequence=[color])
    fig.update_traces(hovertemplate="%{y}<br>" + HOVER + "<extra></extra>")
    fig.update_yaxes(categoryorder="total ascending", title=None, automargin=True)
    fig.update_xaxes(title=UNIT)
    return style(fig, max(260, 30 * len(g) + 70))


t1, t2 = st.columns([2, 1])
with t1.container(border=True):
    a, b = st.columns([3, 1], vertical_alignment="center")
    a.subheader("Tren penjualan")
    gran = b.radio("Interval", ["Harian", "Mingguan"], horizontal=True, label_visibility="collapsed")
    if gran == "Harian":
        s = cur.groupby("tgl")[VCOL].sum()
    else:
        s = cur.set_index("tgl")[VCOL].resample("W-MON", closed="left", label="left").sum()
    s = (s / SCALE).reset_index()
    s.columns = ["tgl", "v"]
    fig = px.line(s, x="tgl", y="v", markers=True, color_discrete_sequence=[PALETTE[0]])
    fig.update_traces(line_width=3, hovertemplate="%{x|%d %b %Y}<br>" + HOVER.replace("%{x", "%{y") + "<extra></extra>")
    fig.update_xaxes(title=None, tickformat="%d %b")
    fig.update_yaxes(title=UNIT)
    st.plotly_chart(style(fig, 320), use_container_width=True)
with t2.container(border=True):
    st.subheader("Distribusi kabupaten")
    g = cur.groupby("kabupaten", observed=True)[VCOL].sum().reset_index()
    g = g[g[VCOL] > 0]
    g["v"] = g[VCOL] / SCALE
    fig = px.pie(g, names="kabupaten", values="v", hole=0.55, color_discrete_sequence=PALETTE)
    fig.update_traces(textinfo="percent", hovertemplate="%{label}<br>" + HOVER.replace("%{x", "%{value") + "<extra></extra>")
    style(fig, 320).update_layout(showlegend=True, legend=dict(orientation="h", y=-0.1))
    st.plotly_chart(fig, use_container_width=True)

c1, c2 = st.columns(2)
with c1.container(border=True):
    st.subheader("Merek terlaris")
    st.plotly_chart(hbar(cur, "merek", 10, PALETTE[1]), use_container_width=True)
with c2.container(border=True):
    st.subheader("Channel terbesar")
    st.plotly_chart(hbar(cur, "channel", 8, PALETTE[2]), use_container_width=True)

c3, c4 = st.columns(2)
with c3.container(border=True):
    st.subheader("Peringkat salesman")
    st.plotly_chart(hbar(cur, "salesman", 10, PALETTE[0]), use_container_width=True)
with c4.container(border=True):
    st.subheader("Produk terlaris")
    st.plotly_chart(hbar(cur, "produk", 10, PALETTE[3]), use_container_width=True)

# ------------------------------------------------------------- Tabel
with st.container(border=True):
    st.subheader("Rincian transaksi")
    q1, q2, q3 = st.columns([3, 1, 1])
    q = q1.text_input("Cari", placeholder="Cari faktur, outlet, produk, salesman, kabupaten, atau channel", label_visibility="collapsed")
    size = q2.selectbox("Baris", [10, 25, 50, 100], format_func=lambda n: f"{n} baris/halaman", label_visibility="collapsed")
    t = cur[cur.cari.str.contains(q.strip().lower(), regex=False)] if q.strip() else cur
    t = t.sort_values(["tgl", "faktur"], ascending=False)
    pages = max(1, -(-len(t) // size))
    st.session_state.page = min(st.session_state.get("page", 1), pages)
    page = q3.number_input("Halaman", 1, pages, key="page", label_visibility="collapsed")
    show = ["tgl", "faktur", "tipe", "outlet", "kabupaten", "channel", "salesman", "produk", "qty", "total"]
    view = t.iloc[(page - 1) * size : page * size][show].copy()
    view["tgl"] = view.tgl.dt.strftime("%d/%m/%Y")
    st.dataframe(
        view, hide_index=True, use_container_width=True,
        column_config={
            "tgl": "Tanggal", "faktur": "Faktur", "tipe": "Tipe", "outlet": "Outlet", "kabupaten": "Kabupaten",
            "channel": "Channel", "salesman": "Salesman", "produk": "Produk",
            "qty": st.column_config.NumberColumn("Qty", format="%d"),
            "total": st.column_config.NumberColumn("Total", format="Rp %d"),
        },
    )
    st.caption(f"{num(len(t))} baris · halaman {page} dari {pages}")
    st.download_button("Unduh hasil filter (CSV)", t[show].to_csv(index=False, sep=";").encode("utf-8-sig"), "lbp_filter.csv", "text/csv")
