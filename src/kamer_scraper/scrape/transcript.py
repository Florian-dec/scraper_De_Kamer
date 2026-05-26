

from __future__ import annotations

import re
from typing import Optional, Any

from bs4 import BeautifulSoup

from ..fetch.http import HttpClient
from ..utils.text import clean_ws


# Regex & helpers

# Agenda marker like 01.01, 02.99, 02.100, ...
AGENDA_RE = re.compile(r"^\d{2}\.\d{2,}$")

# Info markers like 01 or 01. (but not agenda markers)
INFO_RE = re.compile(r"^\d{2}\.?$")

# Full inline intervention inside one paragraph
# Example: "03.05 Florence Reuter (MR): Monsieur le président, ..."
INLINE_INTERVENTION_RE = re.compile(
    r"^\s*(?P<agenda>\d{2}\.\d{2,})\s+"
    r"(?P<speaker>[^:]{2,200}?)\s*:\s*"
    r"(?P<text>.+?)\s*$"
)

# Leading party marker leaking into speech text
# Example: "(MR): Monsieur le président, ..."
LEADING_PARTY_PREFIX_RE = re.compile(r"^\s*\([^)]+\)\s*:\s*")

# Speaker-only line, optionally with party suffix
# Example: "Sarah Schlitz" / "Sarah Schlitz (Ecolo-Groen)"
SPEAKER_ONLY_WITH_OPTIONAL_PARTY_RE = re.compile(
    r"^\s*[A-ZÀ-ÖØ-öø-ÿ][^:]{1,180}?(?:\s*\([^)]+\))?\s*$"
)

# Only these exact president-labels are accorded
ALLOWED_CHAIR_LABELS = {
    "la présidente",
    "le président",
    "de voorzitster",
    "de voorzitter",
}


def normalize_chair_candidate(s: str) -> str:
    """
    Normaliseer een mogelijke voorzitter-label string:
    - trim whitespace
    - verwijder aanhalingstekens
    - verwijder trailing dubbele punt
    - lowercase
    """
    s = clean_ws(s).strip().strip('"')
    s = re.sub(r"\s*:\s*$", "", s)
    return s.lower()


def is_chair_speaker_label(speaker: str) -> bool:
    """
    Detecteer alleen de expliciet toegelaten speaker labels voor de voorzitter.
    """
    s = normalize_chair_candidate(speaker)
    if len(s) > 120:
        return False
    return s in ALLOWED_CHAIR_LABELS


def canonicalize_chair_label(speaker: str) -> str:
    """
    Normalize allowed chair labels to a stable exported speaker name.
    """
    s = normalize_chair_candidate(speaker)
    mapping = {
        "de voorzitter": "De voorzitter",
        "de voorzitster": "De voorzitster",
        "le président": "Le président",
        "la présidente": "La présidente",
    }
    return mapping.get(s, speaker)


def is_agenda_id(t: str) -> bool:
    return bool(AGENDA_RE.match(clean_ws(t)))


def is_info(t: str) -> bool:
    tt = clean_ws(t)
    return bool(INFO_RE.match(tt)) and not is_agenda_id(tt)


def should_keep_p_tag(p) -> bool:
    """
    Keep:
    - <p class="NormalNL"> and <p class="NormalFR">
    - <p> with no class (agenda markers)
    """
    cls = p.get("class", [])
    if not cls:
        return True
    return any(c in cls for c in ["NormalNL", "NormalFR"])


def get_paragraph_text_and_lang(p) -> tuple[str, Optional[str]]:
    """
    Read one <p> as one logical paragraph.
    Language is inferred from the paragraph class first,
    then from the first span with a lang attribute.
    """
    text = clean_ws(p.get_text(" ", strip=True))
    text = text.replace("\xa0", " ")
    text = clean_ws(text)

    cls = p.get("class", [])
    lang: Optional[str] = None

    if "NormalNL" in cls:
        lang = "NL"
    elif "NormalFR" in cls:
        lang = "FR"
    else:
        first_lang_span = p.find("span", attrs={"lang": True})
        if first_lang_span:
            raw_lang = first_lang_span.get("lang")
            if raw_lang:
                lang = raw_lang.upper()

    return text, lang


# Speaker label normalization

def normalize_speaker_label(label: str) -> str:
    """
    Normalize speaker label formatting and remove Word-HTML artifacts.

    Examples:
      "Luk Van Biesen , rapporteur" -> "Luk Van Biesen, rapporteur"
      "Luk Van Biesen Luk Van Biesen , rapporteur" -> "Luk Van Biesen, rapporteur"
      "Minister Pierre-Yves Dermagne Pierre-Yves Dermagne" -> "Minister Pierre-Yves Dermagne"
    """
    label = clean_ws(label).strip().strip('"')

    # normalize comma spacing early
    label = re.sub(r"\s+,", ",", label)
    label = re.sub(r",\s*", ", ", label)

    # split into main part + optional rest
    if "," in label:
        left, rest = label.split(",", 1)
        rest = rest.strip()
        rest = ", " + rest if rest else ""
    else:
        left, rest = label, ""

    left = clean_ws(left)

    # dedupe exact repeated token sequence
    # "Jan Jambon Jan Jambon" -> "Jan Jambon"
    tokens = left.split()
    m = len(tokens)
    for n in range(m // 2, 0, -1):
        if tokens[:n] == tokens[n:2 * n]:
            left = " ".join(tokens[:n])
            break

    # dedupe repeated trailing person name while keeping title
    # "Minister Pierre-Yves Dermagne Pierre-Yves Dermagne"
    # -> "Minister Pierre-Yves Dermagne"
    tokens = left.split()
    if len(tokens) >= 3:
        for n in range(1, len(tokens) // 2 + 1):
            if tokens[-2 * n:-n] == tokens[-n:]:
                left = " ".join(tokens[:-n])
                break

    label = clean_ws(left + rest)

    # final comma cleanup
    label = re.sub(r"\s+,", ",", label)
    label = re.sub(r",\s*", ", ", label)

    return label


# Speaker header parsing

def parse_speaker_header_text(text: str) -> tuple[Optional[str], Optional[str]]:
    """
    Parse a paragraph that starts with a speaker header.

    Examples:
      'Florence Reuter (MR): Monsieur le président, ...'
      'Florence Reuter : Monsieur le président, ...'
      'De voorzitter: ...'

    Returns:
      - speaker label
      - first speech text
    """
    text = clean_ws(text)
    if ":" not in text:
        return None, None

    left, right = text.split(":", 1)

    speaker = normalize_speaker_label(left)
    if is_chair_speaker_label(speaker):
        speaker = canonicalize_chair_label(speaker)

    first_text = clean_ws(right)
    first_text = LEADING_PARTY_PREFIX_RE.sub("", first_text)
    first_text = clean_ws(first_text)

    return speaker, first_text or None


# Main parser

def parse_transcript_blocks(client: HttpClient, text_url: str) -> list[dict[str, Any]]:
    """
    Returns blocks:
    {
      agenda_id,
      speaker_name,
      paragraphs: [{text, lang}, ...]
    }

    Parsing logic:
    - agenda IDs like 02.01, 02.99, 02.100 start a new agenda block
    - after an agenda ID, a speaker header is expected
    - a chair speaker (De voorzitter / Le président / ...) is kept as a normal speaker
    - inline interventions like "03.05 Florence Reuter (MR): ..." start a new block
    - one speaker can continue over multiple consecutive paragraphs
    """
    html_bytes = client.get_text(text_url)
    soup = BeautifulSoup(html_bytes, "lxml")

    blocks: list[dict[str, Any]] = []

    current_agenda_id: Optional[str] = None
    current_speaker: Optional[str] = None
    paragraphs: list[dict[str, Optional[str]]] = []

    expecting_header = False

    def flush() -> None:
        nonlocal current_speaker, paragraphs
        if current_agenda_id and current_speaker and paragraphs:
            blocks.append(
                {
                    "agenda_id": current_agenda_id,
                    "speaker_name": current_speaker,
                    "paragraphs": paragraphs.copy(),
                }
            )
        current_speaker = None
        paragraphs = []

    def append_paragraph(text: str, lang: Optional[str]) -> None:
        nonlocal paragraphs
        text = clean_ws(text)
        text = LEADING_PARTY_PREFIX_RE.sub("", text)
        text = clean_ws(text)

        if not text:
            return

        # prevent exact duplicate consecutive paragraphs during parsing
        if paragraphs and paragraphs[-1]["text"] == text and paragraphs[-1]["lang"] == lang:
            return

        paragraphs.append({"text": text, "lang": lang})

    for p in soup.find_all("p"):
        if not should_keep_p_tag(p):
            continue

        text, lang = get_paragraph_text_and_lang(p)
        if not text:
            continue

        # Skip empty / formatting-only Word paragraphs
        if text in {"\xa0", "&nbsp;", "nbsp;"}:
            continue

        # 1. Agenda marker paragraph
        if is_agenda_id(text):
            flush()
            current_agenda_id = text.rstrip(".")
            expecting_header = True
            continue

        # 2. Expected speaker header right after agenda
        if expecting_header:
            speaker, first_text = parse_speaker_header_text(text)
            if speaker is None:
                # Sometimes there is noise between agenda and actual header
                continue

            expecting_header = False
            current_speaker = speaker

            if first_text:
                append_paragraph(first_text, lang)

            continue

        # 3. Inline new intervention inside paragraph
        # Example: "03.05 Florence Reuter (MR): ..."
        m_inline = INLINE_INTERVENTION_RE.match(text)
        if m_inline:
            flush()
            current_agenda_id = m_inline.group("agenda").rstrip(".")
            current_speaker = normalize_speaker_label(m_inline.group("speaker"))

            if is_chair_speaker_label(current_speaker):
                current_speaker = canonicalize_chair_label(current_speaker)

            paragraphs = []

            inline_text = clean_ws(m_inline.group("text"))
            append_paragraph(inline_text, lang)

            expecting_header = False
            continue

        # 4. Speaker header appearing inline without a new agenda
        # Example: "De voorzitter: Dank u wel."
        # Keep it as a new speaker block under the same agenda.
        if ":" in text:
            possible_speaker = normalize_speaker_label(text.split(":", 1)[0])

            if is_chair_speaker_label(possible_speaker):
                flush()
                current_speaker = canonicalize_chair_label(possible_speaker)
                paragraphs = []

                chair_text = clean_ws(text.split(":", 1)[1])
                append_paragraph(chair_text, lang)
                continue

        # 5. Skip speaker-only lines left in body
        # Example: "Sarah Schlitz" / "Sarah Schlitz (Ecolo-Groen)"
        if current_speaker:
            normalized_body = normalize_speaker_label(
                re.sub(r"\s*\([^)]+\)\s*$", "", text)
            )
            normalized_current = normalize_speaker_label(
                re.sub(r"\s*\([^)]+\)\s*$", "", current_speaker)
            )

            if (
                SPEAKER_ONLY_WITH_OPTIONAL_PARTY_RE.match(text)
                and normalized_body == normalized_current
            ):
                continue

        # 6. Skip pure formatting garbage at scraping stage
        if len(text) <= 2 and not re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]{2,}", text):
            continue

        # 7. Skip paragraphs without real text content
        if not re.search(r"[A-Za-zÀ-ÖØ-öø-ÿ]", text):
            continue

        # 8. Normal continuation paragraph for current speaker
        if current_agenda_id and current_speaker:
            append_paragraph(text, lang)

    flush()
    return blocks