# PlayStation library

Rak game PS4 dan PS5 di Streamlit: My Games, Installed, dan PS Plus. Ada pencarian, filter, detail FPS, dan pilih acak.

## Official cover artwork

The repository downloads individual cover images from PlayStation Store search results and stores them under `covers/`, using each game's existing ID as its filename. `covers/index.json` maps each library title to its image and the matching PlayStation Store title.

A GitHub Actions workflow runs automatically when the cover downloader or library source changes. It can also be started manually from the Actions tab using **Download official PlayStation covers**.

The workflow uses PlayStation Store's legacy Chihiro/Tumbler endpoint. This is an unofficial/legacy interface on the PlayStation Store domain and may change or become unavailable. If the Store does not return a strong title match, that game is listed in `covers/download-report.csv` instead of being assigned a potentially incorrect image.

## Deploy to Streamlit Community Cloud

1. Open https://share.streamlit.io and sign in with GitHub.
2. Create/select this repository. Main file: `streamlit_app.py`.
3. Deploy or reboot after the cover workflow finishes.
4. No RAWG API key or Streamlit Secrets are required for cover artwork.

## Run locally

```bash
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Data

- The game list is in `library.html`.
- Individual cover image files are in `covers/`.
- `covers/index.json` contains cover mappings and safe official-title corrections.
- Browser checkbox changes are saved in each user's browser.
- PS Plus membership is an estimate: installed games not in the purchase list.
