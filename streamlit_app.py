"""PlayStation library: local official cover assets from PlayStation Store."""
import json
import re
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
PAGE = (ROOT / "library.html").read_text(encoding="utf-8")
GAME_PATTERN = re.compile(r"const G=(\[\n.*?\n\]);", re.S)
COVER_INDEX = ROOT / "covers" / "index.json"
RAW_BASE = "https://raw.githubusercontent.com/AzizDimas/playstation-library/main/"


def apply_official_titles(page, official_titles):
    if not official_titles:
        return page
    match = GAME_PATTERN.search(page)
    if not match:
        return page
    games = json.loads(match.group(1))
    for game in games:
        official_title = official_titles.get(game.get("id"))
        if official_title:
            game["t"] = official_title
    replacement = json.dumps(games, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    return page[:match.start(1)] + replacement + page[match.end(1):]


st.set_page_config(page_title="PlayStation library", page_icon="🎮", layout="wide")
st.markdown(
    "<style>header[data-testid=stHeader]{display:none}.block-container{padding:0!important;max-width:none!important}"
    "[data-testid=stVerticalBlock]{gap:0!important}iframe{display:block;height:100dvh!important}</style>",
    unsafe_allow_html=True,
)

images = {}
official_titles = {}
if COVER_INDEX.exists():
    try:
        index = json.loads(COVER_INDEX.read_text(encoding="utf-8"))
        for game_id, details in (index.get("covers") or {}).items():
            filename = details.get("file", "")
            if filename.startswith("covers/") and ".." not in filename:
                images[game_id] = RAW_BASE + filename
        official_titles = index.get("official_titles") or {}
        st.caption(
            f"{len(images)} cover resmi dari PlayStation Store tersedia. "
            "Gambar disimpan sebagai file individual di repository."
        )
        missing = index.get("not_found") or []
        if missing:
            st.warning(
                f"{len(missing)} judul belum memiliki cover dari PlayStation Store: "
                + ", ".join(missing[:10])
                + ("…" if len(missing) > 10 else "")
            )
    except (OSError, ValueError, TypeError) as error:
        st.error(f"File index cover tidak bisa dibaca: {error}")
else:
    st.info(
        "Cover sedang disiapkan. Jalankan GitHub Actions "
        "'Download official PlayStation covers' dari tab Actions."
    )

rendered_page = apply_official_titles(PAGE, official_titles)
cover_json = json.dumps(images, ensure_ascii=False).replace("<", "\\u003c")
rendered_page = rendered_page.replace("/*COVERS*/{}", cover_json, 1)
components.html(rendered_page, height=900, scrolling=True)
