"""Membaca dan membersihkan file LBP (pipe-delimited .txt, .csv, atau .xlsx)."""
import io
import re

import pandas as pd

# kolom di file -> nama internal
COLS = {
    "Tanggal Faktur": "tgl", "Faktur": "faktur", "TRANSTYPE": "tipe",
    "No Outlet": "no_outlet", "Nama Outlet": "outlet", "Nama Produk": "produk",
    "SUBBRANDNAME": "merek", "QTYPCS": "qty", "Harga Bruto": "bruto",
    "DISC": "disc", "DISC1KH": "disc1", "PROAMOUNT": "promo", "Total": "total",
    "Kabupaten": "kabupaten", "Channel": "channel", "Salesforce": "salesforce",
    "Salesman": "salesman",
}
NUM = ["qty", "bruto", "disc", "disc1", "promo", "total"]
TXT = ["faktur", "tipe", "no_outlet", "outlet", "produk", "merek", "kabupaten", "channel", "salesforce", "salesman"]
CAT = ["tipe", "no_outlet", "outlet", "produk", "merek", "kabupaten", "channel", "salesforce", "salesman"]


def read_one(name, raw):
    if name.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw), dtype=str)
    else:
        lines = raw[:4096].decode("utf-8", "replace").splitlines()
        if not lines:
            raise ValueError(f"{name}: file kosong.")
        sep = max("|;,\t", key=lines[0].count)
        # index_col=False: baris LBP diakhiri "|", tanpa ini kolom akan bergeser
        df = pd.read_csv(
            io.BytesIO(raw), sep=sep, dtype=str, encoding="utf-8-sig",
            encoding_errors="replace", index_col=False,
            usecols=lambda c: str(c).strip() in COLS,
        )
    df.columns = [str(c).strip() for c in df.columns]
    missing = [c for c in COLS if c not in df.columns]
    if missing:
        raise ValueError(f"{name}: kolom tidak ditemukan: {', '.join(missing)}")
    return df[list(COLS)].rename(columns=COLS)


def load(files, dedupe=False):
    """files: tuple of (nama_file, bytes). Mengembalikan (DataFrame, catatan)."""
    notes = []
    df = pd.concat([read_one(n, r) for n, r in files], ignore_index=True)

    for c in TXT:
        df[c] = df[c].fillna("").astype(str).str.strip()
    df["merek"] = df["merek"].replace("", "(Tanpa merek)")
    df["tipe"] = df["tipe"].str.upper()

    s = df["tgl"].astype(str).str.strip()
    t = pd.to_datetime(s, format="%d/%m/%Y", errors="coerce")
    bad = t.isna()
    if bad.any():
        t[bad] = pd.to_datetime(s[bad], errors="coerce")
    df["tgl"] = t.dt.normalize()
    n_bad = int(df["tgl"].isna().sum())
    if n_bad:
        notes.append(f"{n_bad:,} baris dibuang karena tanggal tidak valid.")
        df = df[df["tgl"].notna()]

    for c in NUM:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0)
    r = df["tipe"] == "R"  # retur: qty dibuat negatif agar ikut mengurangi
    df.loc[r, "qty"] = -df.loc[r, "qty"].abs()
    df["diskon"] = df["disc"] + df["disc1"] + df["promo"]

    if dedupe:
        before = len(df)
        df = df.drop_duplicates()
        if before > len(df):
            notes.append(f"{before - len(df):,} baris duplikat dibuang.")

    df["cari"] = (df.faktur + " " + df.outlet + " " + df.produk + " " + df.salesman
                  + " " + df.kabupaten + " " + df.channel).str.lower()
    for c in CAT:
        df[c] = df[c].astype("category")
    return df.reset_index(drop=True), notes


# ------------------------------------------------------------------ Target & OA
def _num(v):
    if isinstance(v, (int, float)):
        return 0.0 if pd.isna(v) else float(v)
    s = re.sub(r"[^\d,.\-]", "", str(v))
    if re.fullmatch(r"-?\d{1,3}(\.\d{3})+(,\d+)?", s):  # format Indonesia: 1.500.000,50
        s = s.replace(".", "").replace(",", ".")
    elif s.count(",") == 1 and "." not in s:
        s = s.replace(",", ".")
    else:
        s = s.replace(",", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def read_targets(name, raw):
    """Baca file target. Kolom: Salesman, Target Penjualan, (opsional) Target OA.
    Mengembalikan {SALESMAN_HURUF_BESAR: {"rp": x, "oa": y}}."""
    if name.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(io.BytesIO(raw))
    else:
        lines = raw[:4096].decode("utf-8", "replace").splitlines()
        if not lines:
            raise ValueError("File target kosong.")
        sep = max("|;,\t", key=lines[0].count)
        df = pd.read_csv(io.BytesIO(raw), sep=sep, encoding="utf-8-sig", encoding_errors="replace", index_col=False)
    cols = {str(c).strip().lower(): c for c in df.columns}
    pick = lambda *n: next((cols[x] for x in n if x in cols), None)
    sc = pick("salesman")
    rc = pick("target penjualan", "target penjualan (rp)", "target", "target rp", "target (rp)")
    oc = pick("target oa", "oa", "target outlet aktif")
    if sc is None or (rc is None and oc is None):
        raise ValueError("Kolom wajib: Salesman dan Target Penjualan (opsional: Target OA).")
    out = {}
    for _, r in df.iterrows():
        k = str(r[sc]).strip().upper()
        if k and k != "NAN":
            out[k] = {"rp": _num(r[rc]) if rc else 0.0, "oa": _num(r[oc]) if oc else 0.0}
    return out


def oa_count(d):
    """Outlet Aktif (OA): outlet dengan minimal satu faktur penjualan (tipe F)."""
    return int(d[d.tipe == "F"].no_outlet.nunique())


def target_table(cur, scope, T):
    sales = cur.groupby("salesman", observed=True).total.sum().to_dict()
    oa = cur[cur.tipe == "F"].groupby("salesman", observed=True).no_outlet.nunique().to_dict()
    t = pd.DataFrame({"Salesman": list(scope)})
    t["Target (Rp)"] = [T.get(s, {}).get("rp", 0.0) for s in scope]
    t["Pencapaian (Rp)"] = [sales.get(s, 0.0) for s in scope]
    t["Target OA"] = [T.get(s, {}).get("oa", 0.0) for s in scope]
    t["OA"] = [oa.get(s, 0) for s in scope]
    tr, to = t["Target (Rp)"], t["Target OA"]
    t["% Capaian"] = (t["Pencapaian (Rp)"] / tr * 100).where(tr > 0)
    t["GAP (Rp)"] = (tr - t["Pencapaian (Rp)"]).where(tr > 0)
    t["% OA"] = (t["OA"] / to * 100).where(to > 0)
    t["GAP OA"] = (to - t["OA"]).where(to > 0)
    keep = (tr > 0) | (to > 0) | (t["Pencapaian (Rp)"] != 0) | (t["OA"] > 0)
    return t[keep].sort_values("% Capaian", na_position="last").reset_index(drop=True)


def oa_table(cur):
    f = cur[cur.tipe == "F"]
    cnt = {str(k): v for k, v in f.groupby("no_outlet", observed=True).faktur.nunique().items()}
    sub = cur[cur.no_outlet.isin(f.no_outlet.unique())].sort_values("tgl")
    g = sub.groupby(["no_outlet", "outlet"], observed=True).agg(
        Kabupaten=("kabupaten", "last"), Channel=("channel", "last"), Salesman=("salesman", "last"),
        Qty=("qty", "sum"), Penjualan=("total", "sum"), Terakhir=("tgl", "max"),
    ).reset_index()
    g["Faktur"] = g.no_outlet.astype(str).map(cnt).fillna(0).astype(int)
    g = g.rename(columns={"no_outlet": "No Outlet", "outlet": "Outlet"})
    for c in ["No Outlet", "Outlet", "Kabupaten", "Channel", "Salesman"]:
        g[c] = g[c].astype(str)
    cols = ["No Outlet", "Outlet", "Kabupaten", "Channel", "Salesman", "Faktur", "Qty", "Penjualan", "Terakhir"]
    return g[cols].sort_values("Penjualan", ascending=False).reset_index(drop=True)
