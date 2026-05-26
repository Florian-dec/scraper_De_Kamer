# Kamer Scraper

A Python scraper for extracting structured parliamentary speech data from the Belgian Federal Parliament website ([dekamer.be](https://www.dekamer.be/)).

The scraper focuses on plenary meeting transcripts and converts them into structured speaker-level and paragraph-level datasets suitable for:

* NLP
* Authorship attribution
* Political discourse analysis
* Stylometry
* LLM evaluation
* Parliamentary analytics


# Features

## Index scraping

Scrapes plenary meeting index pages per legislature (`legislat`).

Extracted metadata:

* legislature number
* meeting number
* meeting date
* transcript text URL
* transcript status (preliminary/final)


## Transcript parsing

Parses transcript HTML pages into structured blocks.

Supports:

* agenda markers (`02.01`, `02.100`, ...)
* speaker detection
* multilingual paragraphs
* paragraph-level extraction
* chair interruption filtering


## Language-aware parsing

The parser preserves paragraph language metadata.

Supported:

* Dutch (`NormalNL`)
* French (`NormalFR`)

Each paragraph is stored with:

* text
* language
* speaker
* agenda section


## Chair interruption handling

The parser automatically skips procedural chair interventions such as:

* `De voorzitter:`
* `De voorzitster:`
* `Le président:`
* `La présidente:`

This prevents procedural text from being incorrectly attributed to the previous speaker.


## Meeting filtering

The CLI supports:

* full legislatures
* specific meeting numbers
* meeting ranges
* definitive versions only


# Project Structure

```text
src/
└── kamer_scraper/
    ├── cli.py
    ├── fetch/
    │   └── http.py
    ├── scrape/
    │   ├── index.py
    │   └── transcript.py
    └── utils/
        ├── dates.py
        └── text.py
```





# Usage

## Scrape full legislature

```bash
python -m kamer_scraper.cli --start 56 --end 56
```


## Scrape specific meetings

```bash
python -m kamer_scraper.cli --start 56 --end 56 --meetings 0001 0005 0010
```


## Scrape meeting range

```bash
python -m kamer_scraper.cli --start 56 --end 56 --meeting-from 0005 --meeting-to 0015
```


## Scrape only definitive versions

```bash
python -m kamer_scraper.cli --start 56 --end 56 --only-definitive
```


# Output

CSV files are written to:

```text
data/
```

Examples:

```text
leg56.csv
leg56_2026-03-26_14-32.csv
leg56_m0005-0015_2026-03-26_14-32.csv
leg56_2026-03-26_14-32_definitief.csv
```



# Research Use Cases

This scraper was designed primarily for:

* authorship attribution
* political NLP
* multilingual political corpora
* parliamentary stylometry
* LLM benchmarking
