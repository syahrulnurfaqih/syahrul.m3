"""Membaca dan membersihkan file LBP (pipe-delimited .txt, .csv, atau .xlsx)."""
import io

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
