"""Music theory-based chord generation.

This module can generate fingerings for ANY chord by:
1. Parsing the chord name (root, quality, extensions, bass note)
2. Calculating the notes in the chord using intervals
3. Finding valid fingerings on the guitar fretboard
"""

import re
from dataclasses import dataclass

# Chromatic scale (sharps)
NOTES_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
# Chromatic scale (flats)
NOTES_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

# Note name to semitone offset from C
NOTE_TO_SEMITONE = {
    "C": 0, "C#": 1, "Db": 1,
    "D": 2, "D#": 3, "Eb": 3,
    "E": 4, "Fb": 4, "E#": 5,
    "F": 5, "F#": 6, "Gb": 6,
    "G": 7, "G#": 8, "Ab": 8,
    "A": 9, "A#": 10, "Bb": 10,
    "B": 11, "Cb": 11, "B#": 0,
}

# Standard guitar tuning (low to high): E A D G B e
# Represented as semitones from C
STANDARD_TUNING = [4, 9, 2, 7, 11, 4]  # E, A, D, G, B, E
STRING_NAMES = ["E", "A", "D", "G", "B", "e"]

# Chord intervals (semitones from root)
CHORD_INTERVALS = {
    # Triads
    "": [0, 4, 7],           # Major: 1, 3, 5
    "m": [0, 3, 7],          # Minor: 1, b3, 5
    "min": [0, 3, 7],
    "dim": [0, 3, 6],        # Diminished: 1, b3, b5
    "aug": [0, 4, 8],        # Augmented: 1, 3, #5
    "+": [0, 4, 8],
    "sus2": [0, 2, 7],       # Suspended 2: 1, 2, 5
    "sus4": [0, 5, 7],       # Suspended 4: 1, 4, 5
    "sus": [0, 5, 7],

    # Sevenths
    "7": [0, 4, 7, 10],      # Dominant 7: 1, 3, 5, b7
    "maj7": [0, 4, 7, 11],   # Major 7: 1, 3, 5, 7
    "M7": [0, 4, 7, 11],
    "m7": [0, 3, 7, 10],     # Minor 7: 1, b3, 5, b7
    "min7": [0, 3, 7, 10],
    "dim7": [0, 3, 6, 9],    # Diminished 7: 1, b3, b5, bb7
    "m7b5": [0, 3, 6, 10],   # Half-diminished: 1, b3, b5, b7
    "7sus4": [0, 5, 7, 10],  # 7 sus4: 1, 4, 5, b7
    "7sus2": [0, 2, 7, 10],  # 7 sus2: 1, 2, 5, b7

    # Sixths
    "6": [0, 4, 7, 9],       # Major 6: 1, 3, 5, 6
    "m6": [0, 3, 7, 9],      # Minor 6: 1, b3, 5, 6

    # Extended chords
    "9": [0, 4, 7, 10, 14],  # Dominant 9: 1, 3, 5, b7, 9
    "maj9": [0, 4, 7, 11, 14],
    "m9": [0, 3, 7, 10, 14], # Minor 9
    "min9": [0, 3, 7, 10, 14],
    "add9": [0, 4, 7, 14],   # Add 9 (no 7th): 1, 3, 5, 9
    "add2": [0, 2, 4, 7],    # Add 2: 1, 2, 3, 5
    "madd9": [0, 3, 7, 14],  # Minor add 9

    "11": [0, 4, 7, 10, 14, 17],
    "m11": [0, 3, 7, 10, 14, 17],
    "13": [0, 4, 7, 10, 14, 21],

    # Power chord
    "5": [0, 7],             # Power: 1, 5
}


@dataclass
class ParsedChord:
    """Parsed chord components."""
    root: str           # Root note (C, D#, Bb, etc.)
    quality: str        # Chord quality (m, 7, maj7, etc.)
    bass: str | None    # Bass note for slash chords
    original: str       # Original chord string


def parse_chord_name(chord_name: str) -> ParsedChord:
    """
    Parse a chord name into its components.

    Examples:
        "Am" -> root=A, quality=m, bass=None
        "D/F#" -> root=D, quality="", bass=F#
        "Cmaj7" -> root=C, quality=maj7, bass=None
        "F#m7" -> root=F#, quality=m7, bass=None
    """
    original = chord_name
    chord_name = chord_name.strip()

    # Handle slash chords (e.g., D/F#, Am/G)
    bass = None
    if "/" in chord_name:
        parts = chord_name.split("/")
        chord_name = parts[0]
        bass = parts[1] if len(parts) > 1 else None

    # Extract root note (1 or 2 characters)
    root_match = re.match(r"^([A-G][#b]?)", chord_name)
    if not root_match:
        return ParsedChord(root="C", quality="", bass=bass, original=original)

    root = root_match.group(1)
    quality = chord_name[len(root):]

    # Normalize quality
    quality = quality.replace("minor", "m").replace("major", "maj")

    return ParsedChord(root=root, quality=quality, bass=bass, original=original)


def get_chord_notes(parsed: ParsedChord) -> list[int]:
    """
    Get the semitone values of notes in a chord.

    Returns list of semitones (0-11) representing the notes.
    """
    root_semitone = NOTE_TO_SEMITONE.get(parsed.root, 0)

    # Get intervals for this chord quality
    intervals = CHORD_INTERVALS.get(parsed.quality, CHORD_INTERVALS[""])

    # Calculate notes
    notes = [(root_semitone + interval) % 12 for interval in intervals]

    return notes


def note_on_fret(string_idx: int, fret: int) -> int:
    """Get the semitone (0-11) of a note at a given string and fret."""
    open_note = STANDARD_TUNING[string_idx]
    return (open_note + fret) % 12


def find_fingering(chord_name: str, max_fret: int = 5, max_stretch: int = 4) -> tuple[list[int], int] | None:
    """
    Find a playable fingering for a chord.

    Args:
        chord_name: The chord name (e.g., "Am", "D/F#", "Cmaj7")
        max_fret: Maximum fret to consider for starting position
        max_stretch: Maximum fret stretch allowed

    Returns:
        Tuple of (frets_list, start_fret) or None if no fingering found.
        frets_list: [-1, 0, 2, 2, 1, 0] where -1=muted, 0=open
    """
    parsed = parse_chord_name(chord_name)
    chord_notes = get_chord_notes(parsed)
    root_semitone = NOTE_TO_SEMITONE.get(parsed.root, 0)
    bass_semitone = NOTE_TO_SEMITONE.get(parsed.bass, root_semitone) if parsed.bass else root_semitone

    best_fingering = None
    best_score = -1000
    best_start_fret = 1

    # Try different starting positions
    for start_pos in range(0, max_fret + 1):
        # Try to find a fingering starting from this position
        fingering = [-1] * 6  # Start with all muted

        # For each string, find the best fret
        for string_idx in range(6):
            best_fret = -1
            best_fret_score = -100

            for fret in range(0, start_pos + max_stretch + 1):
                note = note_on_fret(string_idx, fret)

                if note in chord_notes:
                    # Score this fret choice
                    score = 0

                    # Prefer open strings
                    if fret == 0:
                        score += 10

                    # Prefer frets close to start position
                    if fret > 0:
                        distance = abs(fret - start_pos - 1)
                        score -= distance * 2

                    # Prefer root on bass strings
                    if note == root_semitone and string_idx < 2:
                        score += 5

                    # For slash chords, strongly prefer bass note on lowest string
                    if note == bass_semitone and string_idx == 0:
                        score += 20
                    elif note == bass_semitone and string_idx == 1:
                        score += 15

                    if score > best_fret_score:
                        best_fret_score = score
                        best_fret = fret

            fingering[string_idx] = best_fret

        # Score the overall fingering
        score = score_fingering(fingering, chord_notes, root_semitone, bass_semitone)

        if score > best_score:
            best_score = score
            best_fingering = fingering[:]
            # Calculate start fret (lowest non-zero fret)
            non_zero_frets = [f for f in fingering if f > 0]
            best_start_fret = min(non_zero_frets) if non_zero_frets else 1

    if best_fingering and best_score > -50:
        return best_fingering, best_start_fret

    return None


def score_fingering(fingering: list[int], chord_notes: list[int], root: int, bass: int) -> int:
    """Score a fingering based on playability and completeness."""
    score = 0

    # Check which chord notes are covered
    covered_notes = set()
    for string_idx, fret in enumerate(fingering):
        if fret >= 0:
            note = note_on_fret(string_idx, fret)
            covered_notes.add(note)

    # Reward covering chord notes
    for note in chord_notes[:4]:  # Focus on first 4 notes (root, 3rd, 5th, 7th)
        if note in covered_notes:
            score += 20

    # Penalize missing root
    if root not in covered_notes:
        score -= 50

    # Check bass note (lowest sounding string)
    for string_idx in range(6):
        if fingering[string_idx] >= 0:
            lowest_note = note_on_fret(string_idx, fingering[string_idx])
            if lowest_note == bass:
                score += 30  # Correct bass note
            elif lowest_note == root:
                score += 15  # Root in bass is ok
            break

    # Penalize too many muted strings
    muted = sum(1 for f in fingering if f == -1)
    score -= muted * 5

    # Reward open strings (easier to play)
    open_strings = sum(1 for f in fingering if f == 0)
    score += open_strings * 3

    # Penalize wide stretches
    fretted = [f for f in fingering if f > 0]
    if fretted:
        stretch = max(fretted) - min(fretted)
        score -= stretch * 3

    return score


def get_chord_fingering(chord_name: str) -> tuple[list[int], list[int], int | None, int]:
    """
    Get fingering data for any chord.

    Returns:
        Tuple of (frets, fingers, barre, start_fret)
    """
    result = find_fingering(chord_name)

    if result is None:
        # Return a placeholder for unknown chords
        return [-1, -1, -1, -1, -1, -1], [0, 0, 0, 0, 0, 0], None, 1

    frets, start_fret = result

    # Generate finger assignments (simplified)
    fingers = []
    fretted_positions = [(i, f) for i, f in enumerate(frets) if f > 0]
    fretted_positions.sort(key=lambda x: x[1])

    finger_num = 1
    last_fret = -1
    fret_to_finger = {}

    for string_idx, fret in fretted_positions:
        if fret != last_fret:
            if finger_num <= 4:
                fret_to_finger[fret] = finger_num
                finger_num += 1
            last_fret = fret

    for string_idx, fret in enumerate(frets):
        if fret <= 0:
            fingers.append(0)
        else:
            fingers.append(fret_to_finger.get(fret, 1))

    # Detect barre
    barre = None
    fret_counts = {}
    for f in frets:
        if f > 0:
            fret_counts[f] = fret_counts.get(f, 0) + 1

    for fret, count in fret_counts.items():
        if count >= 2 and fret == min(f for f in frets if f > 0):
            barre = fret
            break

    return frets, fingers, barre, start_fret
