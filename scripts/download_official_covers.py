#!/usr/bin/env python3
"""Download official PS Store artwork for each title in library.html."""
import argparse
import csv
import json
import re
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import quote

import requests

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = ROOT / "library.html"
COVERS = ROOT / "covers"
MANIFEST = COVERS / "index.json"
REPORT = COVERS / "download-report.csv"
SEARCH_URL = (
    "https://store.playstation.com/store/api/chihiro/00_09_000/"
    "tumbler/{region}/en/999/{query}"
)
USER_AGENT = "Mozilla/5.0 (compatible; PlayStationLibraryCoverFetcher/1.0)"
ALIASES = {
    "GTA V": ["Grand Theft Auto V"],
    "FC 25": ["EA SPORTS FC 25"],
    "FC 26": ["EA SPORTS FC 26"],
    "Call of Duty: Modern Warfare 2": ["Call of Duty: Modern Warfare II"],
    "God of War (2018)": ["God of War"],
    "eFootball": ["eFootball 2026", "eFootball 2025"],
}
ADDON_WORDS = {
    "dlc", "addon", "add-on", "expansion", "season", "pass", "soundtrack",
    "avatar", "theme", "currency", "coins", "points", "upgrade", "pack",
    "bundle", "trial", "beta", "demo",
}


def normalize(value):
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(c for c in value if not unicodedata.combining(c))
    value = value.lower().replace("™", "").replace("®", "").replace("©", "")
    value = re.sub(r"\b(playstation|ps)\s*[45]\b", " ", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def score_title(wanted, candidate):
    a, b = normalize(wanted), normalize(candidate)
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    ratio = SequenceMatcher(None, a, b).ratio()
    wa, wb = set(a.split()), set(b.split())
    jaccard = len(wa & wb) / max(1, len(wa | wb))
    return max(ratio, jaccard)


def game_rows():
    page = LIBRARY.read_text(encoding="utf-8")
    match = re.search(r"const G=(\[\n.*?\n\]);", page, re.S)
    if not match:
        raise RuntimeError("Could not parse the game list from library.html")
    data = json.loads(match.group(1))
    return [(g["id"], g["t"], str(g["p"])) for g in data]


def platform_ok(requested, supplied):
    if isinstance(supplied, str):
        supplied = [supplied]
    text = " ".join(str(x) for x in (supplied or [])).upper()
    # The endpoint sometimes omits platform metadata. In that case retain
    # the candidate and rely on its title match rather than dropping it.
    if not text:
        return True
    wanted = set(requested)
    available = set()
    if "PS4" in text or "PLAYSTATION 4" in text:
        available.add("4")
    if "PS5" in text or "PLAYSTATION 5" in text:
        available.add("5")
    return not available or bool(wanted & available)


def image_candidates(item):
    images = item.get("images") or []
    scored = []
    for image in images:
        if not isinstance(image, dict) or not image.get("url"):
            continue
        kind = str(image.get("type", "")).upper()
        rank = 3 if "COVER" in kind or "BOX" in kind else 2 if "GAME" in kind else 1
        scored.append((rank, image["url"]))
    if not scored:
        url = item.get("image_url") or item.get("image")
        if isinstance(url, str):
            scored.append((1, url))
    return [url for _, url in sorted(scored, reverse=True)]


def is_addon(wanted, candidate):
    wa = set(normalize(wanted).split())
    cb = set(normalize(candidate).split())
    return bool((cb - wa) & ADDON_WORDS)


def search_one(row, regions):
    game_id, title, platforms = row
    raw_title = re.sub(r"\s+\(\d{4}\)$", "", title).strip()
    queries = [raw_title] + ALIASES.get(title, [])
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})

    for region in regions:
        for query in queries:
            url = SEARCH_URL.format(region=region, query=quote(query))
            try:
                response = session.get(url, timeout=25)
                response.raise_for_status()
                payload = response.json()
            except (requests.RequestException, ValueError):
                continue

            candidates = []
            for item in payload.get("links", []) or []:
                official_title = str(item.get("name") or "").strip()
                if not official_title or is_addon(query, official_title):
                    continue
                if not platform_ok(platforms, item.get("playable_platform")):
                    continue
                title_score = score_title(query, official_title)
                if title_score < 0.82:
                    continue
                urls = image_candidates(item)
                if not urls:
                    continue
                candidates.append((title_score, official_title, urls[0], item.get("playable_platform") or []))

            if candidates:
                candidates.sort(key=lambda x: x[0], reverse=True)
                score, official_title, image_url, store_platforms = candidates[0]
                return {
                    "id": game_id,
                    "library_title": title,
                    "official_title": official_title,
                    "score": round(score, 4),
                    "image_url": image_url,
                    "region": region,
                    "platforms": store_platforms,
                    "status": "matched",
                }

    return {
        "id": game_id,
        "library_title": title,
        "official_title": "",
        "score": 0,
        "image_url": "",
        "region": "",
        "platforms": [],
        "status": "not_found",
    }


def download_image(row):
    url = row["image_url"]
    try:
        response = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=35)
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
        extension = {
            "image/jpeg": ".jpg",
            "image/jpg": ".jpg",
            "image/png": ".png",
            "image/webp": ".webp",
        }.get(content_type)
        if not extension:
            suffix = Path(url.split("?", 1)[0]).suffix.lower()
            extension = suffix if suffix in {".jpg", ".jpeg", ".png", ".webp"} else ".jpg"
        if not content_type.startswith("image/") and extension == ".jpg":
            raise ValueError(f"Store image URL returned non-image content ({content_type or 'unknown'})")
        return extension, response.content
    except Exception as exc:
        return None, str(exc)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--region", default="US", help="Preferred PlayStation Store region")
    args = parser.parse_args()
    regions = [args.region.upper()]
    for fallback in ("GB", "ID"):
        if fallback not in regions:
            regions.append(fallback)

    COVERS.mkdir(parents=True, exist_ok=True)
    rows = game_rows()
    print(f"Found {len(rows)} game titles in library.html.")

    results = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(search_one, row, regions): row for row in rows}
        for future in as_completed(futures):
            row = futures[future]
            try:
                result = future.result()
            except Exception as exc:
                result = {
                    "id": row[0], "library_title": row[1], "official_title": "",
                    "score": 0, "image_url": "", "region": "", "platforms": [],
                    "status": f"search_error: {type(exc).__name__}",
                }
            results.append(result)
            print(f"[{len(results)}/{len(rows)}] {row[1]}: {result['status']}")

    results.sort(key=lambda x: next(i for i, row in enumerate(rows) if row[0] == x["id"]))
    manifest = {
        "source": "PlayStation Store",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "covers": {},
        "official_titles": {},
        "not_found": [],
        "download_errors": [],
    }
    report_rows = []

    for index, result in enumerate(results, 1):
        title = result["library_title"]
        if not result["image_url"]:
            manifest["not_found"].append(title)
            report_rows.append([title, "", result["status"], ""])
            continue

        print(f"Downloading [{index}/{len(results)}] {title}")
        extension, payload = download_image(result)
        if not extension or isinstance(payload, str):
            error = payload if isinstance(payload, str) else "Unknown download error"
            manifest["download_errors"].append({"title": title, "error": error})
            report_rows.append([title, result["official_title"], "download_error", error])
            continue

        filename = f"{result['id']}{extension}"
        destination = COVERS / filename
        destination.write_bytes(payload)
        manifest["covers"][result["id"]] = {
            "file": f"covers/{filename}",
            "official_title": result["official_title"],
            "source_url": result["image_url"],
            "region": result["region"],
            "platforms": result["platforms"],
        }

        library_norm = normalize(title)
        official_norm = normalize(result["official_title"])
        length_ratio = min(len(library_norm), len(official_norm)) / max(1, len(library_norm), len(official_norm))
        if (
            library_norm != official_norm
            and score_title(title, result["official_title"]) >= 0.93
            and length_ratio >= 0.88
            and length_ratio <= 1.12
            and not re.search(r"\(\d{4}\)", title)
        ):
            manifest["official_titles"][result["id"]] = result["official_title"]

        report_rows.append([title, result["official_title"], "downloaded", result["image_url"]])
        time.sleep(0.08)

    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with REPORT.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.writer(stream)
        writer.writerow(["Library title", "PlayStation Store title", "Status", "Source"])
        writer.writerows(report_rows)

    print(
        f"Done: {len(manifest['covers'])} covers downloaded; "
        f"{len(manifest['not_found'])} titles not found; "
        f"{len(manifest['download_errors'])} image downloads failed."
    )


if __name__ == "__main__":
    main()
