# PlayStation library

Rak game PS4 dan PS5 di Streamlit: My Games, Installed, dan PS Plus. Ada pencarian, filter, detail FPS, dan pilih acak.

## Deploy ke Streamlit Community Cloud

1. Buka https://share.streamlit.io dan masuk dengan GitHub.
2. Buat app baru dari repository ini. Main file: `streamlit_app.py`.
3. Klik Deploy. **Tidak perlu RAWG API key atau Streamlit Secrets** untuk cover.
4. Saat aplikasi berjalan, server mencari cover dan nama resmi game dari PlayStation Store.

## Menjalankan di komputer

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Cover dan nama game

- Cover dicari dari PlayStation Store melalui endpoint Chihiro/Tumbler tidak resmi.
- Pencarian mencocokkan nama game dan platform PS4/PS5.
- Jika judul di daftar hanya berbeda sedikit dari nama resmi Store, aplikasi memperbaruinya saat menampilkan library.
- Koreksi nama hanya dilakukan saat tingkat kecocokan tinggi dan perbedaan panjang judul kecil. Judul dengan tahun seperti `(2018)` tetap dipertahankan.
- Hasil pencarian di-cache selama 7 hari.
- Endpoint PlayStation Store tidak resmi dan dapat berubah atau membatasi akses. Game yang tidak ditemukan tetap menggunakan artwork placeholder.

## Data

- Daftar game ada di `library.html`.
- Perubahan centang disimpan di browser masing-masing.
- Daftar PS Plus adalah perkiraan: game yang terinstal tetapi tidak ada di daftar pembelian.
