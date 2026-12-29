"""PlayStation library: cover game diambil dari PlayStation Store."""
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



from urllib.parse import quote

PSN_SEARCH = "https://store.playstation.com/store/api/chihiro/00_09_000/tumbler/{country}/en/999/{query}"


def find_psn_image(game, country="US"):
    """Return the best matching PlayStation Store image URL for a library title."""
    title = re.sub(r" \(\d+\)$", "", game["t"])
    url = PSN_SEARCH.format(country=country, query=quote(title))
    try:
        response = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return None

    candidates = []
    for item in payload.get("links", [])[:100]:
        name = item.get("name")
        if not name:
            continue
        image_url = next(
            (image.get("url") for image in (item.get("images") or [])
             if isinstance(image, dict) and image.get("url")),
            None,
        ) or item.get("image_url") or item.get("image")
        if image_url and str(image_url).startswith("https://"):
            score = similarity(title, name)
            if score >= 0.35:
                candidates.append((score, image_url))

    if not candidates:
        return ""
    candidates.sort(key=lambda result: result[0], reverse=True)
    return candidates[0][1]


@st.cache_data(ttl="7d", show_spinner="Mengambil cover dari PlayStation Store…")
def load_psn_images(game_rows):
    results, failed = {}, []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(find_psn_image, game): game for game in game_rows}
        for future, game in futures.items():
            try:
                image_url = future.result()
            except Exception:
                image_url = None
            if image_url:
                results[game["id"]] = image_url
            elif image_url is None:
                failed.append(game["t"])
    return results, failed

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


# PlayStation Store is the default cover source; no personal API key required.
game_rows = [{"id": game["id"], "t": game["t"], "p": game["p"]} for game in GAMES]
try:
    images, failed_titles = load_psn_images(tuple(
        (game["id"], game["t"], game["p"]) for game in game_rows
    ))
    if failed_titles:
        st.warning(
            f"{len(images)} cover ditemukan dari PlayStation Store. "
            f"{len(failed_titles)} judul belum mendapat cover."
        )
except Exception as error:
    images = {}
    st.error(f"PlayStation Store tidak bisa dihubungi: {error}")


data = json.dumps(images).replace("<", "\\u003c")
components.html(PAGE.replace("/*COVERS*/{}", data, 1), height=900, scrolling=True)
