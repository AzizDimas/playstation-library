"""PlayStation library: PS4/PS5 cover art and title matching from PlayStation Store."""
import json
import re
import unicodedata
from difflib import SequenceMatcher
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

import requests
import streamlit as st
import streamlit.components.v1 as components

PAGE = Path(__file__).with_name("library.html").read_text(encoding="utf-8")
GAME_PATTERN = re.compile(r"const G=(\[\n.*?\n\]);", re.S)
GAME_MATCH = GAME_PATTERN.search(PAGE)
if not GAME_MATCH:
    raise RuntimeError("Daftar game tidak ditemukan di library.html.")
GAMES = json.loads(GAME_MATCH.group(1))

PSN_SEARCH = (
    "https://store.playstation.com/store/api/chihiro/00_09_000/"
    "tumbler/{country}/en/999/{query}"
)
ADDON_TERMS = ("dlc", "add-on", "add on", "season pass", "soundtrack", "avatar", "theme", "upgrade")


def normalize_title(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(char for char in value if not unicodedata.combining(char))
    value = value.lower().replace("™", "").replace("®", "").replace("©", "")
    value = re.sub(r"\bplaystation\s*[45]\b|\bps[45]\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def similarity(left, right):
    a, b = normalize_title(left), normalize_title(right)
    if not a or not b:
        return 0.0
    sequence_score = SequenceMatcher(None, a, b).ratio()
    tokens_a, tokens_b = set(a.split()), set(b.split())
    token_score = len(tokens_a & tokens_b) / max(1, len(tokens_a | tokens_b))
    return max(sequence_score, token_score)


def platform_compatible(game_platform, store_platforms):
    """Reject a result only when Store metadata explicitly says it is another platform."""
    if isinstance(store_platforms, str):
        store_platforms = [store_platforms]
    platform_text = " ".join(str(item) for item in (store_platforms or [])).upper()
    has_ps4 = "PS4" in platform_text or "PLAYSTATION 4" in platform_text
    has_ps5 = "PS5" in platform_text or "PLAYSTATION 5" in platform_text

    # Some Chihiro responses omit or change this field; do not discard those results.
    if not has_ps4 and not has_ps5:
        return True, False

    requested = set(str(game_platform))
    compatible = ("4" in requested and has_ps4) or ("5" in requested and has_ps5)
    return compatible, compatible


def is_unrelated_addon(candidate_name, game_title):
    candidate = normalize_title(candidate_name)
    original = normalize_title(game_title)
    return any(term in candidate and term not in original for term in ADDON_TERMS)


def find_psn_match(game_row, country="US"):
    """Return (game id, cover URL, official title, status) for one library entry."""
    game_id, game_title, game_platform = game_row
    # Strip a trailing year only for search; keep the owner's original label unless safe to correct.
    search_title = re.sub(r"\s+\(\d{4}\)$", "", game_title).strip()
    url = PSN_SEARCH.format(country=country, query=quote(search_title))
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (compatible; PlayStationLibrary/1.0)",
                "Accept": "application/json",
            },
            timeout=25,
        )
        response.raise_for_status()
        payload = response.json()
    except (requests.RequestException, ValueError):
        return game_id, "", "", "network"

    candidates = []
    for item in payload.get("links", []) or []:
        name = str(item.get("name") or "").strip()
        if not name or is_unrelated_addon(name, search_title):
            continue

        compatible, platform_match = platform_compatible(
            game_platform, item.get("playable_platform") or []
        )
        if not compatible:
            continue

        images = item.get("images") or []
        image_url = next(
            (
                image.get("url")
                for image in images
                if isinstance(image, dict) and image.get("url")
            ),
            None,
        )
        image_url = image_url or item.get("image_url") or item.get("image")
        if not isinstance(image_url, str) or not image_url.startswith("https://"):
            continue

        score = similarity(search_title, name)
        if score < 0.64:
            continue

        # Prefer a platform-confirmed, close-length title when search results are similar.
        length_delta = abs(len(normalize_title(search_title)) - len(normalize_title(name)))
        candidates.append((score, int(platform_match), -length_delta, name, image_url))

    if not candidates:
        return game_id, "", "", "not_found"

    candidates.sort(reverse=True)
    best_score, _, _, official_name, image_url = candidates[0]

    # Correct only small, high-confidence spelling/title differences.
    # Keep explicit year annotations such as "(2018)" because they disambiguate editions.
    original_has_year = bool(re.search(r"\(\d{4}\)", game_title))
    old_norm = normalize_title(game_title)
    new_norm = normalize_title(official_name)
    length_ratio = min(len(old_norm), len(new_norm)) / max(1, len(old_norm), len(new_norm))
    corrected_name = ""
    if (
        not original_has_year
        and old_norm != new_norm
        and similarity(game_title, official_name) >= 0.88
        and length_ratio >= 0.88
        and length_ratio <= 1.12
    ):
        corrected_name = official_name

    return game_id, image_url, corrected_name, "matched"


@st.cache_data(ttl=604800, show_spinner="Mengambil cover dari PlayStation Store…")
def load_psn_assets(game_rows):
    images = {}
    corrected_names = {}
    not_found = []
    network_failed = []

    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(find_psn_match, row) for row in game_rows]
        for row, future in zip(game_rows, futures):
            try:
                game_id, image_url, official_name, status = future.result()
            except Exception:
                game_id, image_url, official_name, status = row[0], "", "", "network"
            if image_url:
                images[game_id] = image_url
            elif status == "network":
                network_failed.append(row[1])
            else:
                not_found.append(row[1])
            if official_name:
                corrected_names[game_id] = official_name

    return images, corrected_names, not_found, network_failed


def apply_official_names(page, corrected_names):
    if not corrected_names:
        return page

    match = GAME_PATTERN.search(page)
    if not match:
        return page

    rows = json.loads(match.group(1))
    for game in rows:
        official_name = corrected_names.get(game.get("id"))
        if official_name:
            game["t"] = official_name

    safe_json = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return page[:match.start(1)] + safe_json + page[match.end(1):]


st.set_page_config(page_title="PlayStation library", page_icon="🎮", layout="wide")
st.markdown(
    "<style>header[data-testid=stHeader]{display:none}.block-container{padding:0!important;max-width:none!important}"
    "[data-testid=stVerticalBlock]{gap:0!important}iframe{display:block;height:100dvh!important}</style>",
    unsafe_allow_html=True,
)

game_rows = tuple((game["id"], game["t"], game["p"]) for game in GAMES)

try:
    images, corrected_names, not_found, network_failed = load_psn_assets(game_rows)
    if corrected_names:
        st.caption(f"{len(corrected_names)} nama game disesuaikan dengan nama resmi PlayStation Store.")
    if not_found:
        st.warning(
            f"{len(images)} cover ditemukan. {len(not_found)} judul tidak ditemukan di PlayStation Store."
        )
        st.caption("Belum ditemukan: " + ", ".join(not_found[:12]) +
                   ("…" if len(not_found) > 12 else ""))
    if network_failed:
        st.error(
            f"{len(network_failed)} pencarian gagal karena koneksi/endpoint PlayStation Store. "
            "Coba Clear cache di Streamlit lalu muat ulang."
        )
except Exception as error:
    images, corrected_names = {}, {}
    st.error(f"PlayStation Store tidak bisa dihubungi: {error}")

rendered_page = apply_official_names(PAGE, corrected_names)
cover_json = json.dumps(images, ensure_ascii=False).replace("<", "\\u003c")
rendered_page = rendered_page.replace("/*COVERS*/{}", cover_json, 1)
components.html(rendered_page, height=900, scrolling=True)
