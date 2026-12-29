# PlayStation library

Rak game PS4 dan PS5 di Streamlit: My Games, Installed, dan PS Plus. Ada pencarian, filter, detail FPS, dan pilih acak.

## Deploy ke Streamlit Community Cloud

1. Buka https://share.streamlit.io dan masuk dengan GitHub.
2. Buat app baru dari repo ini. Main file: `streamlit_app.py`.
3. Di Advanced settings, bagian Secrets, isi:

   ```toml
   RAWG_API_KEY = "key-anda"
   ```

4. Klik Deploy.

API key dari https://rawg.io/apidocs. Jangan pernah commit key ke repo.

## Menjalankan di komputer

```
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
streamlit run streamlit_app.py
```

Isi key di `.streamlit/secrets.toml` dulu. File itu sudah diabaikan oleh git.

## Data

- Daftar game ada di `library.html`. Gambar dan data gambar dari [RAWG](https://rawg.io), disimpan di cache selama 7 hari.
- Perubahan centang disimpan di browser masing-masing.
- Daftar PS Plus adalah perkiraan: game yang terinstal tetapi tidak ada di daftar pembelian.
