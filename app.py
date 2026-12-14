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


def pc(x, sign=False):
    return (f"{x:+.1f}%" if sign else f"{x:.1f}%").replace(".", ",")


def card(col, label, value, delta=None, tip=None):
    with col.container(border=True):
        st.metric(label, value, delta, help=tip)  # delta "+" hijau, "-" merah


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

# ------------------------------------------------------------- Target
salesmen = sorted(df.salesman.cat.categories)
T = st.session_state.setdefault("targets", {})  # {salesman: {"rp": Rp, "oa": jumlah outlet}}
ver = st.session_state.setdefault("target_ver", 0)
has_any = any(v["rp"] > 0 or v["oa"] > 0 for v in T.values()) or st.session_state.get("tot_rp", 0) > 0 or st.session_state.get("tot_oa", 0) > 0

with st.expander("🎯 Target", expanded=not has_any):
    st.caption("Target dibandingkan dengan penjualan pada rentang waktu yang dipilih di sidebar. Untuk target bulanan, pilih rentang waktu yang sama dengan periode target (mis. \"Semua data\").")
    tab1, tab2 = st.tabs(["Isi manual", "Unggah file target"])
    with tab1:
        m1, m2 = st.columns(2)
        m1.number_input("Target total penjualan (Rp)", min_value=0, step=1_000_000, key="tot_rp", help="Dipakai jika target per salesman di bawah kosong.")
        m2.number_input("Target total OA (outlet)", min_value=0, step=10, key="tot_oa", help="Dipakai jika target OA per salesman di bawah kosong.")
        ed = pd.DataFrame({
            "Salesman": salesmen,
            "Target Penjualan (Rp)": [int(T.get(x, {}).get("rp", 0)) for x in salesmen],
            "Target OA": [int(T.get(x, {}).get("oa", 0)) for x in salesmen],
        })
        out = st.data_editor(
            ed, hide_index=True, use_container_width=True, disabled=["Salesman"], key=f"ted_{ver}",
            column_config={
                "Target Penjualan (Rp)": st.column_config.NumberColumn(min_value=0, step=1_000_000, format="%d"),
                "Target OA": st.column_config.NumberColumn(min_value=0, step=1, format="%d"),
            },
        ).fillna(0)
        for x, rp, oa in out.itertuples(index=False):
            T[x] = {"rp": float(rp), "oa": float(oa)}
    with tab2:
        st.caption("Kolom: **Salesman**, **Target Penjualan**, dan opsional **Target OA**. Nama salesman harus sama dengan di data LBP.")
        tmpl = pd.DataFrame({"Salesman": salesmen, "Target Penjualan": 0, "Target OA": 0})
        st.download_button("Unduh template (CSV)", tmpl.to_csv(index=False, sep=";").encode("utf-8-sig"), "template_target.csv", "text/csv")
        tf = st.file_uploader("File target (.csv / .xlsx)", type=["csv", "xlsx", "xls"], key="tfile")
        if tf and st.button("Terapkan target dari file"):
            try:
                got = lbp.read_targets(tf.name, tf.getvalue())
            except Exception as e:
                st.error(f"Gagal membaca file target. {e}")
            else:
                up = {x.upper(): x for x in salesmen}
                for k, v in got.items():
                    if k in up:
                        T[up[k]] = v
                miss = [k for k in got if k not in up]
                st.session_state.target_ver = ver + 1
                st.session_state.target_note = f"{len(got) - len(miss)} salesman diperbarui." + (f" Tidak cocok dengan data: {', '.join(miss)}." if miss else "")
                st.rerun()
        if st.session_state.get("target_note"):
            st.success(st.session_state.pop("target_note"))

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
sel_by = {}
for label, col in [("Kabupaten", "kabupaten"), ("Channel", "channel"), ("Tim sales", "salesforce"), ("Salesman", "salesman"), ("Merek", "merek")]:
    sel = sb.multiselect(label, sorted(df[col].cat.categories), placeholder="Semua")
    sel_by[col] = sel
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
n_oa = lbp.oa_count(cur)
growth = (net - prev.total.sum()) / prev.total.sum() * 100 if has_prev and prev.total.sum() else None

r1 = st.columns(4)
card(r1[0], "Penjualan bersih", idr(net), tip="Setelah diskon, promo, dan retur.")
card(r1[1], "Jumlah faktur", num(fakt), tip="Faktur penjualan (tipe F).")
card(r1[2], "Rata-rata per faktur", idr(net / fakt if fakt else 0), tip="Penjualan bersih ÷ jumlah faktur.")
card(r1[3], "Pertumbuhan", pc(growth, True) if growth is not None else "–", pc(growth, True) if growth is not None else None,
     f"Dibanding {days} hari sebelumnya." if growth is not None else "Belum ada periode pembanding di data.")
r2 = st.columns(4)
card(r2[0], "Total qty", num(cur.qty.sum()) + " pcs", tip="Qty retur sudah dikurangkan.")
card(r2[1], "Diskon & promo", idr(cur.diskon.sum()), tip="DISC + DISC1KH + PROAMOUNT.")
card(r2[2], "Retur", idr(-cur[cur.tipe == "R"].total.sum()), tip="Nilai retur (tipe R).")
card(r2[3], "Penjualan per OA", idr(net / n_oa if n_oa else 0), tip="Penjualan bersih ÷ jumlah outlet aktif.")

# ------------------------------------------------------------- Target & OA
scope = sel_by["salesman"] or salesmen
all_rp, all_oa = sum(v["rp"] for v in T.values()), sum(v["oa"] for v in T.values())
tot_rp, tot_oa = st.session_state.get("tot_rp", 0), st.session_state.get("tot_oa", 0)
tgt_rp = sum(T.get(x, {}).get("rp", 0) for x in scope) if all_rp > 0 else (0 if sel_by["salesman"] else tot_rp)
tgt_oa = sum(T.get(x, {}).get("oa", 0) for x in scope) if all_oa > 0 else (0 if sel_by["salesman"] else tot_oa)

st.subheader("🎯 Target & pencapaian")
st.caption(f"Pencapaian = penjualan bersih {start:%d/%m/%Y} – {end:%d/%m/%Y}. OA (Outlet Aktif) = outlet yang sudah bertransaksi (minimal 1 faktur penjualan) pada rentang ini.")
if tgt_rp > 0 or tgt_oa > 0:
    if any(sel_by[c] for c in ["kabupaten", "channel", "salesforce", "merek"]):
        st.warning("Filter kabupaten/channel/tim sales/merek aktif: pencapaian hanya mencakup sebagian penjualan, sedangkan target berlaku untuk seluruh salesman. Hapus filter tersebut agar sebanding.")
else:
    st.info("Target belum diisi. Isi di panel **🎯 Target** di atas untuk melihat persentase pencapaian dan GAP.")

g1 = st.columns(4)
pct = net / tgt_rp * 100 if tgt_rp > 0 else None
gap = tgt_rp - net
card(g1[0], "Target penjualan", idr(tgt_rp) if tgt_rp > 0 else "–")
card(g1[1], "Pencapaian", idr(net))
card(g1[2], "% Pencapaian", pc(pct) if pct is not None else "–", (pc(pct - 100, True).replace("%", " poin vs target")) if pct is not None else None)
card(g1[3], "GAP kekurangan target", (idr(max(gap, 0)) if tgt_rp > 0 else "–"),
     (f"-{pc(gap / tgt_rp * 100)} dari target" if gap > 0 else f"+{idr(-gap)} melebihi target") if tgt_rp > 0 else None,
     "Target dikurangi pencapaian.")
if tgt_rp > 0:
    st.progress(min(max(pct, 0) / 100, 1.0), text=f"Penjualan {pc(pct)} dari target {idr(tgt_rp)}")

g2 = st.columns(4)
pct_oa = n_oa / tgt_oa * 100 if tgt_oa > 0 else None
gap_oa = tgt_oa - n_oa
card(g2[0], "Outlet aktif (OA)", num(n_oa), tip="Outlet dengan minimal 1 faktur penjualan.")
card(g2[1], "Target OA", num(tgt_oa) if tgt_oa > 0 else "–")
card(g2[2], "% OA", pc(pct_oa) if pct_oa is not None else "–", (pc(pct_oa - 100, True).replace("%", " poin vs target")) if pct_oa is not None else None)
card(g2[3], "GAP OA", (num(max(gap_oa, 0)) + " outlet") if tgt_oa > 0 else "–",
     (f"-{pc(gap_oa / tgt_oa * 100)} dari target" if gap_oa > 0 else f"+{num(-gap_oa)} outlet melebihi target") if tgt_oa > 0 else None,
     "Target OA dikurangi OA aktual.")
if tgt_oa > 0:
    st.progress(min(n_oa / tgt_oa, 1.0), text=f"{num(n_oa)} dari {num(tgt_oa)} outlet sudah transaksi")

if all_rp > 0 or all_oa > 0:
    tt = lbp.target_table(cur, scope, T)
    with st.container(border=True):
        st.subheader("Target vs pencapaian per salesman")
        pr = tt[tt["Target (Rp)"] > 0].copy()
        if not pr.empty:
            pr["Status"] = pd.cut(pr["% Capaian"], [-1e9, 80, 100, 1e12], right=False, labels=["< 80%", "80–99%", "≥ 100%"]).astype(str)
            fig = px.bar(pr, x="% Capaian", y="Salesman", orientation="h", color="Status",
                         color_discrete_map={"< 80%": "#ef4444", "80–99%": "#f59e0b", "≥ 100%": "#10b981"})
            fig.add_vline(x=100, line_dash="dash", line_color="#64748b")
            fig.update_traces(hovertemplate="%{y}<br>%{x:,.1f}% dari target<extra></extra>")
            fig.update_yaxes(categoryorder="total ascending", title=None, automargin=True)
            fig.update_xaxes(title="% pencapaian")
            fig.update_layout(separators=",.", margin=dict(l=0, r=0, t=10, b=0), height=max(260, 30 * len(pr) + 80), legend_title=None)
            st.plotly_chart(fig, use_container_width=True)
        st.dataframe(
            tt, hide_index=True, use_container_width=True,
            column_config={
                "Target (Rp)": st.column_config.NumberColumn(format="Rp %d"),
                "Pencapaian (Rp)": st.column_config.NumberColumn(format="Rp %d"),
                "GAP (Rp)": st.column_config.NumberColumn(format="Rp %d", help="Positif = masih kurang dari target; negatif = melebihi target."),
                "% Capaian": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
                "% OA": st.column_config.ProgressColumn(format="%.1f%%", min_value=0, max_value=100),
                "Target OA": st.column_config.NumberColumn(format="%d"),
                "OA": st.column_config.NumberColumn(format="%d"),
                "GAP OA": st.column_config.NumberColumn(format="%d"),
            },
        )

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

# ------------------------------------------------------------- Daftar OA
with st.container(border=True):
    st.subheader(f"Daftar outlet aktif (OA): {num(n_oa)} outlet")
    st.caption("Outlet yang sudah transaksi (minimal 1 faktur penjualan) pada rentang waktu terpilih.")
    oa = lbp.oa_table(cur)
    qo = st.text_input("Cari OA", placeholder="Cari no outlet, nama outlet, kabupaten, channel, atau salesman", label_visibility="collapsed")
    if qo.strip():
        hay = (oa["No Outlet"] + " " + oa["Outlet"] + " " + oa["Kabupaten"] + " " + oa["Channel"] + " " + oa["Salesman"]).str.lower()
        oa = oa[hay.str.contains(qo.strip().lower(), regex=False)]
    st.dataframe(
        oa, hide_index=True, use_container_width=True, height=380,
        column_config={
            "Penjualan": st.column_config.NumberColumn(format="Rp %d"),
            "Qty": st.column_config.NumberColumn(format="%d"),
            "Faktur": st.column_config.NumberColumn(format="%d"),
            "Terakhir": st.column_config.DateColumn("Transaksi terakhir", format="DD/MM/YYYY"),
        },
    )
    st.caption(f"{num(len(oa))} outlet ditampilkan")
    st.download_button("Unduh daftar OA (CSV)", oa.to_csv(index=False, sep=";").encode("utf-8-sig"), "daftar_oa.csv", "text/csv")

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
