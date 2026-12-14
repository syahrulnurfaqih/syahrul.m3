# Dashboard Penjualan LBP (Streamlit)

Unggah file LBP (.txt pipe-delimited, .csv, atau .xlsx) langsung dari halaman dashboard.

## Fitur
- KPI penjualan, grafik tren/merek/channel/salesman/produk, tabel transaksi.
- **Target & pencapaian**: angka, persentase, dan GAP kekurangan target (Rp dan OA).
- **OA (Outlet Aktif)**: outlet dengan minimal 1 faktur penjualan, lengkap dengan daftar outletnya.
- Target diisi manual (total atau per salesman) atau diunggah lewat file (Salesman, Target Penjualan, Target OA).

## Jalankan lokal
    pip install -r requirements.txt
    streamlit run app.py

## Deploy
Push ke GitHub (file `app.py` di root repo), lalu buat app di https://share.streamlit.io.
**Jangan push file data LBP ke repo publik**: berisi nama dan alamat outlet. `.gitignore` sudah mengecualikannya.
