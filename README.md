# Dashboard Penjualan LBP (Streamlit)

Unggah file LBP (.txt pipe-delimited, .csv, atau .xlsx) langsung dari halaman dashboard.

## Jalankan lokal
    pip install -r requirements.txt
    streamlit run app.py

## Deploy
Push ke GitHub (file `app.py` di root repo), lalu buat app di https://share.streamlit.io.
**Jangan push file data LBP ke repo publik**: berisi nama dan alamat outlet. `.gitignore` sudah mengecualikannya.
