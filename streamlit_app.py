"""PlayStation library: rak game PS4 dan PS5 di Streamlit, dengan gambar dari API RAWG."""
import json
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests
import streamlit as st
import streamlit.components.v1 as components

API = "https://api.rawg.io/api/games"
PLATFORM = {"4": "18", "5": "187"}
SKIP = {"the", "of", "and", "s", "edition"}
PAGE = Path(__file__).with_name("library.html").read_text(encoding="utf-8")
GAMES = json.loads(re.search(r"const G=(\[\n.*?\n\]);", PAGE, re.S).group(1))


class RawgError(Exception):
    pass


def words(text):
    text = unicodedata.normalize("NFD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return set(re.findall(r"[a-z0-9]+", text)) - SKIP


def similarity(a, b):
    x, y = words(a), words(b)
    return len(x & y) / max(1, len(x | y))


def find_image(game, key):
    """Mengembalikan URL gambar, '' kalau tidak ada yang cocok, atau None kalau koneksi gagal."""
    params = {
        "key": key,
        "search": re.sub(r" \(\d+\)$", "", game["t"]),
        "platforms": ",".join(PLATFORM[p] for p in game["p"]),
        "page_size": 8,
    }
    try:
        res = requests.get(API, params=params, timeout=20)
        if res.status_code in (401, 403):
            raise RawgError("API key ditolak RAWG. Periksa RAWG_API_KEY di Secrets.")
        if res.status_code == 429:
            raise RawgError("Kuota RAWG habis. Coba lagi nanti.")
        res.raise_for_status()
        results = res.json().get("results") or []
    except (requests.RequestException, ValueError):
        return None  # pesan aslinya memuat URL dengan key, jadi tidak ditampilkan
    found = [(similarity(game["t"], r["name"]), r["background_image"]) for r in results if r.get("background_image")]
    score, url = max(found, default=(0, ""), key=lambda f: f[0])
    return url if score >= 0.5 and url.startswith("https://") else ""


@st.cache_data(ttl="7d", show_spinner="Mengambil gambar dari RAWG…")
def load_images(_key):
    with ThreadPoolExecutor(6) as pool:
        urls = list(pool.map(lambda g: find_image(g, _key), GAMES))
    if urls.count(None) > len(urls) // 2:
        raise RawgError("RAWG tidak bisa dihubungi. Coba muat ulang nanti.")
    return {g["id"]: u for g, u in zip(GAMES, urls) if u}


def api_key():
    try:
        return str(st.secrets.get("RAWG_API_KEY", "")).strip()
    except FileNotFoundError:
        return ""


st.set_page_config(page_title="PlayStation library", page_icon="🎮", layout="wide")
st.markdown(
    "<style>header[data-testid=stHeader]{display:none}.block-container{padding:0!important;max-width:none!important}"
    "[data-testid=stVerticalBlock]{gap:0!important}iframe{display:block;height:100dvh!important}</style>",
    unsafe_allow_html=True,
)

images = {}
key = api_key()
if key:
    try:
        images = load_images(key)
    except RawgError as error:
        st.error(str(error))
else:
    st.info("Isi RAWG_API_KEY di Secrets untuk menampilkan gambar dari RAWG.")

data = json.dumps(images).replace("<", "\\u003c")
components.html(PAGE.replace("/*COVERS*/{}", data, 1), height=900, scrolling=True)
