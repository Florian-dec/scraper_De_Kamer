from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
from datetime import datetime

import pandas as pd

from .fetch.http import HttpClient
from .scrape.index import scrape_legislat_range
from .scrape.transcript import parse_transcript_blocks


# CLI MAIN

def main() -> None:
    parser = argparse.ArgumentParser(description="Kamer Scraper CLI")

    parser.add_argument("--start", type=int, required=True)
    parser.add_argument("--end", type=int, required=True)

    parser.add_argument(
        "--meetings",
        nargs="*",
        help="Specific meeting numbers (e.g. 0001 0005)"
    )

    parser.add_argument("--meeting-from", type=str)
    parser.add_argument("--meeting-to", type=str)

    parser.add_argument(
        "--only-definitive",
        action="store_true",
        help="Only scrape 'definitieve versie'"
    )

    parser.add_argument(
        "--outdir",
        type=str,
        default="data",
        help="Output directory"
    )

    args = parser.parse_args()

    client = HttpClient(timeout_s=30, sleep_s=0.2)

    print(f"\nScraping legislatures {args.start} → {args.end}")

    # 1) Scrape index

    df_index = scrape_legislat_range(client, start=args.start, end=args.end)

    if df_index.empty:
        print("❌ No meetings found")
        return

    # 2) Filter meetings (nummer)

    if args.meetings:
        wanted = {m.zfill(4) for m in args.meetings}
        df_index = df_index[df_index["meeting_number"].isin(wanted)]

    elif args.meeting_from and args.meeting_to:
        m_from = args.meeting_from.zfill(4)
        m_to = args.meeting_to.zfill(4)

        df_index = df_index[
            (df_index["meeting_number"] >= m_from) &
            (df_index["meeting_number"] <= m_to)
        ]

    # 3) Filter op definitieve versie

    if args.only_definitive:
        if "is_definitive" not in df_index.columns:
            raise ValueError("Column 'is_definitive' not found. Update index scraper.")

        before = len(df_index)
        df_index = df_index[df_index["is_definitive"]]
        after = len(df_index)

        print(f"Filtered definitive version: {after}/{before} meetings")

    print(f"Meetings to scrape: {len(df_index)}")

    if df_index.empty:
        print("❌ No meetings after filtering")
        return

    # 4) Parse transcripts

    all_rows = []

    for i, row in df_index.iterrows():
        print(f"[{i+1}/{len(df_index)}] Parsing {row['text_url']}")

        blocks = parse_transcript_blocks(client, row["text_url"])

        for block in blocks:
            for p in block["paragraphs"]:
                all_rows.append({
                    "legislat": row["legislat"],
                    "meeting_number": row["meeting_number"],
                    "date": row["date"],
                    "agenda_id": block.get("agenda_id"),
                    "speaker_name": block.get("speaker_name"),
                    "text": p.get("text"),
                    "lang": p.get("lang"),
                })

    if not all_rows:
        print("❌ No speech data extracted")
        return

    df = pd.DataFrame(all_rows)

    print("\nTotal rows extracted:", len(df))

    # 5) Save per legislature + timestamp

    execution_timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M")

    output_dir = Path(args.outdir)
    output_dir.mkdir(parents=True, exist_ok=True)

    for leg, df_leg in df.groupby("legislat"):

        leg = int(leg)

        # 🔹 bestandsnaam logica
        if args.meetings:
            meeting_list = sorted({m.zfill(4) for m in args.meetings})
            meeting_str = "_".join(meeting_list)
            filename = f"leg{leg}_m{meeting_str}_{execution_timestamp}.csv"

        elif args.meeting_from and args.meeting_to:
            m_from = args.meeting_from.zfill(4)
            m_to = args.meeting_to.zfill(4)
            filename = f"leg{leg}_m{m_from}-{m_to}_{execution_timestamp}.csv"

        else:
            filename = f"leg{leg}_{execution_timestamp}.csv"

        # 🔥 extra label indien definitief
        if args.only_definitive:
            filename = filename.replace(".csv", "_definitief.csv")

        output_path = output_dir / filename

        df_leg.to_csv(output_path, index=False, encoding="utf-8-sig")

        print(f"✅ Saved {len(df_leg)} rows → {output_path.resolve()}")

        lang_counter = Counter(df_leg["lang"])
        print("   Language distribution:")
        for lang, cnt in lang_counter.most_common():
            print(f"     {lang}: {cnt}")

    print("\nDone.")


# ENTRY POINT

if __name__ == "__main__":
    main()