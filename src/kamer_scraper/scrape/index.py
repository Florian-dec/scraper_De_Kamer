import pandas as pd
from bs4 import BeautifulSoup
import requests

from ..utils.dates import parse_nl_date
from ..fetch.http import HttpClient

BASE = "https://www.dekamer.be/"


def build_index_url(legislat: int, language: str = "nl") -> str:
    return (
        "https://www.dekamer.be/kvvcr/showpage.cfm?"
        f"section=/cricra&language={language}&"
        f"cfm=dcricra.cfm?type=plen&cricra=CRI&count=all&legislat={legislat}"
    )


def normalize_text_href(href: str) -> str:
    href = href.strip()
    if not href.startswith(("http", "/")):
        href = "/" + href
    if not href.lower().endswith(".html"):
        href += ".html"
    return requests.compat.urljoin(BASE, href)


def scrape_plenary_index(client: HttpClient, index_url: str) -> pd.DataFrame:
    html = client.get_text(index_url)
    soup = BeautifulSoup(html, "lxml")

    table = soup.find("table", id="lst")
    if table is None:
        raise RuntimeError("Could not find table#lst")

    rows = []

    for tr in table.find_all("tr", valign="top"):
        tds = tr.find_all("td")
        if len(tds) < 4:
            continue

        meeting_number = tds[0].get_text(strip=True)
        if not meeting_number.isdigit():
            continue
        meeting_number = meeting_number.zfill(4)

        date = parse_nl_date(tds[2].get_text(" ", strip=True))

        # --- TEXT LINK ---
        text_url = None
        for a in tds[3].find_all("a"):
            if a.get_text(strip=True).lower() == "text":
                text_url = normalize_text_href(a["href"])
                break

        # --- VERSION INFO (THIS IS NEW) ---
        extra_text = tds[4].get_text(" ", strip=True).lower() if len(tds) > 4 else ""

        is_definitive = "definitieve versie" in extra_text
        is_preliminary = "voorlopige versie" in extra_text

        if text_url:
            rows.append({
                "meeting_number": meeting_number,
                "date": date,
                "text_url": text_url,
                "is_definitive": is_definitive,
                "is_preliminary": is_preliminary,
            })

    return pd.DataFrame(rows)


def scrape_legislat_range(
    client: HttpClient, start: int, end: int
) -> pd.DataFrame:
    dfs = []
    for leg in range(start, end + 1):
        df = scrape_plenary_index(client, build_index_url(leg))
        df["legislat"] = leg
        dfs.append(df)

    return (
        pd.concat(dfs, ignore_index=True)
        if dfs
        else pd.DataFrame(
            columns=["meeting_number", "date", "text_url", "legislat"]
        )
    )
