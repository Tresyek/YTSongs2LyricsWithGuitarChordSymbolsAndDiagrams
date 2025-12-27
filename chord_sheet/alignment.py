"""Chord and lyrics alignment utilities."""

import re
from dataclasses import dataclass, field

from .chords.scraper import ChordLine, ChordPosition, ChordSheet
from .lyrics import Lyrics


@dataclass
class AlignedLine:
    """A line of lyrics with positioned chords."""

    lyrics: str
    chords: list[tuple[int, str]] = field(default_factory=list)  # (position, chord_name)
    is_section_header: bool = False


@dataclass
class AlignedSong:
    """Complete aligned song with metadata."""

    title: str
    artist: str | None
    lines: list[AlignedLine]
    unique_chords: list[str]
    source: str
    capo: int | None = None


def align_from_chord_sheet(chord_sheet: ChordSheet) -> AlignedSong:
    """
    Create aligned song from a scraped chord sheet.

    The chord sheet already has chords aligned with lyrics,
    so this is mostly a format conversion.
    """
    aligned_lines = []

    for line in chord_sheet.lines:
        if line.is_section_header:
            aligned_lines.append(
                AlignedLine(
                    lyrics=line.lyrics,
                    is_section_header=True,
                )
            )
        else:
            chords = [(cp.position, cp.chord) for cp in line.chords]
            aligned_lines.append(
                AlignedLine(
                    lyrics=line.lyrics,
                    chords=chords,
                )
            )

    return AlignedSong(
        title=chord_sheet.title,
        artist=chord_sheet.artist,
        lines=aligned_lines,
        unique_chords=chord_sheet.unique_chords,
        source=chord_sheet.source,
        capo=chord_sheet.capo,
    )


def align_chords_with_lyrics(
    lyrics: Lyrics,
    chords: list[str],
    chords_per_line: int = 2,
) -> AlignedSong:
    """
    Align a list of chords with lyrics (simple even distribution).

    This is used when we have detected chords from audio but don't
    have position information. It evenly distributes chords across
    the lyrics.

    Args:
        lyrics: Lyrics object
        chords: List of chord names in order
        chords_per_line: Average number of chords per lyric line

    Returns:
        AlignedSong with evenly distributed chords
    """
    # Parse lyrics into lines
    lines = lyrics.text.split("\n")

    # Filter empty lines and identify sections
    parsed_lines = []
    for line in lines:
        stripped = line.strip()
        if not stripped:
            # Keep blank lines for spacing
            parsed_lines.append(AlignedLine(lyrics=""))
        elif _is_section_header(stripped):
            parsed_lines.append(AlignedLine(lyrics=stripped, is_section_header=True))
        else:
            parsed_lines.append(AlignedLine(lyrics=stripped))

    # Count singable lines (not headers or empty)
    singable_lines = [
        (i, line)
        for i, line in enumerate(parsed_lines)
        if line.lyrics and not line.is_section_header
    ]

    if not singable_lines or not chords:
        return AlignedSong(
            title=lyrics.title or "Unknown",
            artist=lyrics.artist,
            lines=parsed_lines,
            unique_chords=sorted(set(chords)),
            source=f"{lyrics.source} + Audio Analysis",
        )

    # Distribute chords evenly across singable lines
    chords_per_line_actual = max(1, len(chords) // len(singable_lines))
    chord_index = 0

    for line_idx, line in singable_lines:
        line_chords = []

        # Add chords for this line
        num_chords = min(chords_per_line_actual, len(chords) - chord_index)
        if num_chords > 0:
            # Distribute chords evenly across the line
            line_length = len(line.lyrics) or 1
            spacing = line_length // (num_chords + 1)

            for j in range(num_chords):
                if chord_index >= len(chords):
                    break
                position = min(spacing * (j + 1), line_length - 1)
                line_chords.append((position, chords[chord_index]))
                chord_index += 1

        parsed_lines[line_idx] = AlignedLine(
            lyrics=line.lyrics,
            chords=line_chords,
        )

    return AlignedSong(
        title=lyrics.title or "Unknown",
        artist=lyrics.artist,
        lines=parsed_lines,
        unique_chords=sorted(set(chords)),
        source=f"{lyrics.source} + Audio Analysis",
    )


def merge_lyrics_with_chords(
    lyrics: Lyrics | None,
    chord_sheet: ChordSheet | None,
) -> AlignedSong | None:
    """
    Merge lyrics and chord sheet, preferring chord sheet structure.

    If we have both, use the chord sheet's structure but potentially
    supplement with cleaner lyrics if the chord sheet lyrics are sparse.
    """
    if chord_sheet:
        # Chord sheet already has aligned chords and lyrics
        return align_from_chord_sheet(chord_sheet)

    if lyrics:
        # Just lyrics, no chords - return lyrics only
        lines = []
        for line in lyrics.text.split("\n"):
            stripped = line.strip()
            if _is_section_header(stripped):
                lines.append(AlignedLine(lyrics=stripped, is_section_header=True))
            else:
                lines.append(AlignedLine(lyrics=stripped))

        return AlignedSong(
            title=lyrics.title or "Unknown",
            artist=lyrics.artist,
            lines=lines,
            unique_chords=[],
            source=lyrics.source,
        )

    return None


def _is_section_header(text: str) -> bool:
    """Check if text is a section header like [Verse] or [Chorus]."""
    if re.match(r"^\[.+\]$", text):
        return True

    lower = text.lower()
    section_words = [
        "verse",
        "chorus",
        "bridge",
        "intro",
        "outro",
        "pre-chorus",
        "interlude",
        "solo",
        "hook",
    ]

    for word in section_words:
        if lower.startswith(word) and (
            len(lower) == len(word) or lower[len(word)] in " :1234567890"
        ):
            return True

    return False


def format_chord_line(lyrics: str, chords: list[tuple[int, str]]) -> tuple[str, str]:
    """
    Format a line with chords positioned above lyrics.

    Returns:
        Tuple of (chord_line, lyrics_line)
    """
    if not chords:
        return "", lyrics

    # Sort chords by position
    sorted_chords = sorted(chords, key=lambda x: x[0])

    # Build chord line
    chord_line = ""
    last_end = 0

    for position, chord in sorted_chords:
        # Add spacing to reach this position
        spaces_needed = max(0, position - last_end)
        chord_line += " " * spaces_needed
        chord_line += chord
        last_end = position + len(chord)

    return chord_line, lyrics
