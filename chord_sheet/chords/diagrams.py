"""Chord diagram generation with fingering database."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageDraw, ImageFont


@dataclass
class ChordFingering:
    """Chord fingering information."""

    name: str
    frets: list[int]  # Fret number for each string (E A D G B e), -1 = muted, 0 = open
    fingers: list[int]  # Finger number for each string (0 = not pressed)
    barre: int | None  # Fret number for barre, None if no barre
    start_fret: int  # Starting fret position (1 for open chords)


# Comprehensive chord database
# frets: [E, A, D, G, B, e] - low to high
# -1 = muted (X), 0 = open (O), 1-12 = fret number
CHORD_DATABASE: dict[str, ChordFingering] = {
    # Major chords
    "A": ChordFingering("A", [-1, 0, 2, 2, 2, 0], [0, 0, 1, 2, 3, 0], None, 1),
    "B": ChordFingering("B", [-1, 2, 4, 4, 4, 2], [0, 1, 2, 3, 4, 1], 2, 1),
    "C": ChordFingering("C", [-1, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0], None, 1),
    "D": ChordFingering("D", [-1, -1, 0, 2, 3, 2], [0, 0, 0, 1, 3, 2], None, 1),
    "E": ChordFingering("E", [0, 2, 2, 1, 0, 0], [0, 2, 3, 1, 0, 0], None, 1),
    "F": ChordFingering("F", [1, 3, 3, 2, 1, 1], [1, 3, 4, 2, 1, 1], 1, 1),
    "G": ChordFingering("G", [3, 2, 0, 0, 0, 3], [2, 1, 0, 0, 0, 3], None, 1),
    # Sharp major chords
    "A#": ChordFingering("A#", [-1, 1, 3, 3, 3, 1], [0, 1, 2, 3, 4, 1], 1, 1),
    "Bb": ChordFingering("Bb", [-1, 1, 3, 3, 3, 1], [0, 1, 2, 3, 4, 1], 1, 1),
    "C#": ChordFingering("C#", [-1, 4, 3, 1, 2, 1], [0, 4, 3, 1, 2, 1], 1, 1),
    "Db": ChordFingering("Db", [-1, 4, 3, 1, 2, 1], [0, 4, 3, 1, 2, 1], 1, 1),
    "D#": ChordFingering("D#", [-1, -1, 1, 3, 4, 3], [0, 0, 1, 2, 4, 3], None, 1),
    "Eb": ChordFingering("Eb", [-1, -1, 1, 3, 4, 3], [0, 0, 1, 2, 4, 3], None, 1),
    "F#": ChordFingering("F#", [2, 4, 4, 3, 2, 2], [1, 3, 4, 2, 1, 1], 2, 1),
    "Gb": ChordFingering("Gb", [2, 4, 4, 3, 2, 2], [1, 3, 4, 2, 1, 1], 2, 1),
    "G#": ChordFingering("G#", [4, 3, 1, 1, 1, 4], [3, 2, 1, 1, 1, 4], 1, 1),
    "Ab": ChordFingering("Ab", [4, 3, 1, 1, 1, 4], [3, 2, 1, 1, 1, 4], 1, 1),
    # Minor chords
    "Am": ChordFingering("Am", [-1, 0, 2, 2, 1, 0], [0, 0, 2, 3, 1, 0], None, 1),
    "Bm": ChordFingering("Bm", [-1, 2, 4, 4, 3, 2], [0, 1, 3, 4, 2, 1], 2, 1),
    "Cm": ChordFingering("Cm", [-1, 3, 5, 5, 4, 3], [0, 1, 3, 4, 2, 1], 3, 3),
    "Dm": ChordFingering("Dm", [-1, -1, 0, 2, 3, 1], [0, 0, 0, 2, 3, 1], None, 1),
    "Em": ChordFingering("Em", [0, 2, 2, 0, 0, 0], [0, 2, 3, 0, 0, 0], None, 1),
    "Fm": ChordFingering("Fm", [1, 3, 3, 1, 1, 1], [1, 3, 4, 1, 1, 1], 1, 1),
    "Gm": ChordFingering("Gm", [3, 5, 5, 3, 3, 3], [1, 3, 4, 1, 1, 1], 3, 3),
    # Sharp/flat minor chords
    "A#m": ChordFingering("A#m", [-1, 1, 3, 3, 2, 1], [0, 1, 3, 4, 2, 1], 1, 1),
    "Bbm": ChordFingering("Bbm", [-1, 1, 3, 3, 2, 1], [0, 1, 3, 4, 2, 1], 1, 1),
    "C#m": ChordFingering("C#m", [-1, 4, 6, 6, 5, 4], [0, 1, 3, 4, 2, 1], 4, 4),
    "Dbm": ChordFingering("Dbm", [-1, 4, 6, 6, 5, 4], [0, 1, 3, 4, 2, 1], 4, 4),
    "D#m": ChordFingering("D#m", [-1, -1, 1, 3, 4, 2], [0, 0, 1, 3, 4, 2], None, 1),
    "Ebm": ChordFingering("Ebm", [-1, -1, 1, 3, 4, 2], [0, 0, 1, 3, 4, 2], None, 1),
    "F#m": ChordFingering("F#m", [2, 4, 4, 2, 2, 2], [1, 3, 4, 1, 1, 1], 2, 1),
    "Gbm": ChordFingering("Gbm", [2, 4, 4, 2, 2, 2], [1, 3, 4, 1, 1, 1], 2, 1),
    "G#m": ChordFingering("G#m", [4, 6, 6, 4, 4, 4], [1, 3, 4, 1, 1, 1], 4, 4),
    "Abm": ChordFingering("Abm", [4, 6, 6, 4, 4, 4], [1, 3, 4, 1, 1, 1], 4, 4),
    # Seventh chords
    "A7": ChordFingering("A7", [-1, 0, 2, 0, 2, 0], [0, 0, 2, 0, 3, 0], None, 1),
    "B7": ChordFingering("B7", [-1, 2, 1, 2, 0, 2], [0, 2, 1, 3, 0, 4], None, 1),
    "C7": ChordFingering("C7", [-1, 3, 2, 3, 1, 0], [0, 3, 2, 4, 1, 0], None, 1),
    "D7": ChordFingering("D7", [-1, -1, 0, 2, 1, 2], [0, 0, 0, 2, 1, 3], None, 1),
    "E7": ChordFingering("E7", [0, 2, 0, 1, 0, 0], [0, 2, 0, 1, 0, 0], None, 1),
    "F7": ChordFingering("F7", [1, 3, 1, 2, 1, 1], [1, 3, 1, 2, 1, 1], 1, 1),
    "G7": ChordFingering("G7", [3, 2, 0, 0, 0, 1], [3, 2, 0, 0, 0, 1], None, 1),
    # Major 7th chords
    "Amaj7": ChordFingering("Amaj7", [-1, 0, 2, 1, 2, 0], [0, 0, 2, 1, 3, 0], None, 1),
    "Cmaj7": ChordFingering("Cmaj7", [-1, 3, 2, 0, 0, 0], [0, 3, 2, 0, 0, 0], None, 1),
    "Dmaj7": ChordFingering("Dmaj7", [-1, -1, 0, 2, 2, 2], [0, 0, 0, 1, 1, 1], None, 1),
    "Emaj7": ChordFingering("Emaj7", [0, 2, 1, 1, 0, 0], [0, 3, 1, 2, 0, 0], None, 1),
    "Fmaj7": ChordFingering("Fmaj7", [-1, -1, 3, 2, 1, 0], [0, 0, 3, 2, 1, 0], None, 1),
    "Gmaj7": ChordFingering("Gmaj7", [3, 2, 0, 0, 0, 2], [2, 1, 0, 0, 0, 3], None, 1),
    # Minor 7th chords
    "Am7": ChordFingering("Am7", [-1, 0, 2, 0, 1, 0], [0, 0, 2, 0, 1, 0], None, 1),
    "Bm7": ChordFingering("Bm7", [-1, 2, 4, 2, 3, 2], [0, 1, 3, 1, 2, 1], 2, 1),
    "Cm7": ChordFingering("Cm7", [-1, 3, 5, 3, 4, 3], [0, 1, 3, 1, 2, 1], 3, 3),
    "Dm7": ChordFingering("Dm7", [-1, -1, 0, 2, 1, 1], [0, 0, 0, 2, 1, 1], None, 1),
    "Em7": ChordFingering("Em7", [0, 2, 0, 0, 0, 0], [0, 2, 0, 0, 0, 0], None, 1),
    "Fm7": ChordFingering("Fm7", [1, 3, 1, 1, 1, 1], [1, 3, 1, 1, 1, 1], 1, 1),
    "Gm7": ChordFingering("Gm7", [3, 5, 3, 3, 3, 3], [1, 3, 1, 1, 1, 1], 3, 3),
    # Sus chords
    "Asus2": ChordFingering("Asus2", [-1, 0, 2, 2, 0, 0], [0, 0, 1, 2, 0, 0], None, 1),
    "Asus4": ChordFingering("Asus4", [-1, 0, 2, 2, 3, 0], [0, 0, 1, 2, 4, 0], None, 1),
    "Dsus2": ChordFingering("Dsus2", [-1, -1, 0, 2, 3, 0], [0, 0, 0, 1, 3, 0], None, 1),
    "Dsus4": ChordFingering("Dsus4", [-1, -1, 0, 2, 3, 3], [0, 0, 0, 1, 2, 3], None, 1),
    "Esus4": ChordFingering("Esus4", [0, 2, 2, 2, 0, 0], [0, 2, 3, 4, 0, 0], None, 1),
    "Gsus4": ChordFingering("Gsus4", [3, 3, 0, 0, 1, 3], [2, 3, 0, 0, 1, 4], None, 1),
    # Add9 chords
    "Cadd9": ChordFingering("Cadd9", [-1, 3, 2, 0, 3, 0], [0, 2, 1, 0, 3, 0], None, 1),
    "Dadd9": ChordFingering("Dadd9", [-1, -1, 0, 2, 3, 0], [0, 0, 0, 1, 3, 0], None, 1),
    "Gadd9": ChordFingering("Gadd9", [3, 2, 0, 2, 0, 3], [2, 1, 0, 3, 0, 4], None, 1),
    # Power chords
    "A5": ChordFingering("A5", [-1, 0, 2, 2, -1, -1], [0, 0, 1, 2, 0, 0], None, 1),
    "B5": ChordFingering("B5", [-1, 2, 4, 4, -1, -1], [0, 1, 3, 4, 0, 0], None, 1),
    "C5": ChordFingering("C5", [-1, 3, 5, 5, -1, -1], [0, 1, 3, 4, 0, 0], None, 1),
    "D5": ChordFingering("D5", [-1, -1, 0, 2, 3, -1], [0, 0, 0, 1, 2, 0], None, 1),
    "E5": ChordFingering("E5", [0, 2, 2, -1, -1, -1], [0, 1, 2, 0, 0, 0], None, 1),
    "F5": ChordFingering("F5", [1, 3, 3, -1, -1, -1], [1, 3, 4, 0, 0, 0], None, 1),
    "G5": ChordFingering("G5", [3, 5, 5, -1, -1, -1], [1, 3, 4, 0, 0, 0], None, 1),
    # Diminished
    "Adim": ChordFingering("Adim", [-1, 0, 1, 2, 1, -1], [0, 0, 1, 3, 2, 0], None, 1),
    "Bdim": ChordFingering("Bdim", [-1, 2, 3, 4, 3, -1], [0, 1, 2, 4, 3, 0], None, 1),
    "Cdim": ChordFingering("Cdim", [-1, 3, 4, 5, 4, -1], [0, 1, 2, 4, 3, 0], None, 1),
    "Ddim": ChordFingering("Ddim", [-1, -1, 0, 1, 0, 1], [0, 0, 0, 1, 0, 2], None, 1),
    "Edim": ChordFingering("Edim", [0, 1, 2, 0, 2, 0], [0, 1, 2, 0, 3, 0], None, 1),
    # Slash chords (chord/bass note)
    "A/C#": ChordFingering("A/C#", [-1, 4, 2, 2, 2, 0], [0, 4, 1, 2, 3, 0], None, 1),
    "A/E": ChordFingering("A/E", [0, 0, 2, 2, 2, 0], [0, 0, 1, 2, 3, 0], None, 1),
    "A/G": ChordFingering("A/G", [3, 0, 2, 2, 2, 0], [3, 0, 1, 1, 1, 0], None, 1),
    "Am/C": ChordFingering("Am/C", [-1, 3, 2, 2, 1, 0], [0, 3, 2, 4, 1, 0], None, 1),
    "Am/E": ChordFingering("Am/E", [0, 0, 2, 2, 1, 0], [0, 0, 2, 3, 1, 0], None, 1),
    "Am/G": ChordFingering("Am/G", [3, 0, 2, 2, 1, 0], [4, 0, 2, 3, 1, 0], None, 1),
    "B/D#": ChordFingering("B/D#", [-1, -1, 1, 4, 4, 4], [0, 0, 1, 2, 3, 4], None, 1),
    "B6/D#": ChordFingering("B6/D#", [-1, -1, 1, 1, 0, 2], [0, 0, 1, 2, 0, 3], None, 1),
    "C/B": ChordFingering("C/B", [-1, 2, 2, 0, 1, 0], [0, 2, 3, 0, 1, 0], None, 1),
    "C/E": ChordFingering("C/E", [0, 3, 2, 0, 1, 0], [0, 3, 2, 0, 1, 0], None, 1),
    "C/G": ChordFingering("C/G", [3, 3, 2, 0, 1, 0], [3, 4, 2, 0, 1, 0], None, 1),
    "D/A": ChordFingering("D/A", [-1, 0, 0, 2, 3, 2], [0, 0, 0, 1, 3, 2], None, 1),
    "D/B": ChordFingering("D/B", [-1, 2, 0, 2, 3, 2], [0, 1, 0, 2, 4, 3], None, 1),
    "D/C": ChordFingering("D/C", [-1, 3, 0, 2, 3, 2], [0, 2, 0, 1, 3, 1], None, 1),
    "D/C#": ChordFingering("D/C#", [-1, 4, 0, 2, 3, 2], [0, 4, 0, 1, 3, 2], None, 1),
    "D/F#": ChordFingering("D/F#", [2, 0, 0, 2, 3, 2], [1, 0, 0, 2, 4, 3], None, 1),
    "Dm/C": ChordFingering("Dm/C", [-1, 3, 0, 2, 3, 1], [0, 3, 0, 2, 4, 1], None, 1),
    "Dm/F": ChordFingering("Dm/F", [1, 0, 0, 2, 3, 1], [1, 0, 0, 2, 4, 1], None, 1),
    "E/B": ChordFingering("E/B", [-1, 2, 2, 1, 0, 0], [0, 2, 3, 1, 0, 0], None, 1),
    "E/G#": ChordFingering("E/G#", [4, 2, 2, 1, 0, 0], [4, 2, 3, 1, 0, 0], None, 1),
    "Em/B": ChordFingering("Em/B", [-1, 2, 2, 0, 0, 0], [0, 1, 2, 0, 0, 0], None, 1),
    "Em/D": ChordFingering("Em/D", [-1, -1, 0, 0, 0, 0], [0, 0, 0, 0, 0, 0], None, 1),
    "Em/G": ChordFingering("Em/G", [3, 2, 2, 0, 0, 0], [3, 1, 2, 0, 0, 0], None, 1),
    "F/A": ChordFingering("F/A", [-1, 0, 3, 2, 1, 1], [0, 0, 3, 2, 1, 1], None, 1),
    "F/C": ChordFingering("F/C", [-1, 3, 3, 2, 1, 1], [0, 3, 4, 2, 1, 1], 1, 1),
    "F/E": ChordFingering("F/E", [0, 3, 3, 2, 1, 1], [0, 3, 4, 2, 1, 1], 1, 1),
    "G/B": ChordFingering("G/B", [-1, 2, 0, 0, 0, 3], [0, 1, 0, 0, 0, 2], None, 1),
    "G/D": ChordFingering("G/D", [-1, -1, 0, 0, 0, 3], [0, 0, 0, 0, 0, 1], None, 1),
    "G/F#": ChordFingering("G/F#", [2, 2, 0, 0, 0, 3], [1, 2, 0, 0, 0, 3], None, 1),
    # Add chords
    "Dadd9": ChordFingering("Dadd9", [-1, -1, 0, 2, 3, 0], [0, 0, 0, 1, 2, 0], None, 1),
    "Dadd9/C": ChordFingering("Dadd9/C", [-1, 3, 0, 2, 3, 0], [0, 3, 0, 1, 2, 0], None, 1),
    "Dadd9/F#": ChordFingering("Dadd9/F#", [2, 0, 0, 2, 3, 0], [1, 0, 0, 2, 3, 0], None, 1),
    "Eadd9": ChordFingering("Eadd9", [0, 2, 2, 1, 0, 2], [0, 2, 3, 1, 0, 4], None, 1),
    "Aadd9": ChordFingering("Aadd9", [-1, 0, 2, 2, 0, 0], [0, 0, 1, 2, 0, 0], None, 1),
    # Minor 9 chords
    "Am9": ChordFingering("Am9", [-1, 0, 2, 2, 1, 3], [0, 0, 2, 3, 1, 4], None, 1),
    "Em9": ChordFingering("Em9", [0, 2, 0, 0, 0, 2], [0, 1, 0, 0, 0, 2], None, 1),
    "F#m9": ChordFingering("F#m9", [2, 0, 2, 2, 2, 2], [1, 0, 2, 2, 2, 2], 2, 1),
    # More 7th variations
    "A7sus4": ChordFingering("A7sus4", [-1, 0, 2, 0, 3, 0], [0, 0, 1, 0, 3, 0], None, 1),
    "D7sus4": ChordFingering("D7sus4", [-1, -1, 0, 2, 1, 3], [0, 0, 0, 2, 1, 4], None, 1),
    "E7sus4": ChordFingering("E7sus4", [0, 2, 0, 2, 0, 0], [0, 2, 0, 3, 0, 0], None, 1),
    "G7sus4": ChordFingering("G7sus4", [3, 3, 0, 0, 1, 1], [2, 3, 0, 0, 1, 1], None, 1),
}


class ChordDiagramGenerator:
    """Generate chord diagram images."""

    def __init__(
        self,
        width: int = 100,
        height: int = 120,
        frets_shown: int = 5,
    ):
        self.width = width
        self.height = height
        self.frets_shown = frets_shown

        # Layout calculations
        self.padding_top = 25
        self.padding_bottom = 10
        self.padding_left = 15
        self.padding_right = 10

        self.fretboard_width = self.width - self.padding_left - self.padding_right
        self.fretboard_height = self.height - self.padding_top - self.padding_bottom

        self.string_spacing = self.fretboard_width / 5
        self.fret_spacing = self.fretboard_height / self.frets_shown

        self.dot_radius = 6
        self.font_size = 12

    def get_fingering(self, chord_name: str) -> ChordFingering | None:
        """Get fingering data for a chord.

        First checks the static database for hand-tuned fingerings,
        then falls back to algorithmic generation for unknown chords.
        """
        # Normalize chord name
        normalized = self._normalize_chord_name(chord_name)

        # Try static database first (hand-tuned, higher quality)
        if normalized in CHORD_DATABASE:
            return CHORD_DATABASE[normalized]

        # Try original name too
        if chord_name in CHORD_DATABASE:
            return CHORD_DATABASE[chord_name]

        # Fall back to algorithmic generation
        return self._generate_fingering(chord_name)

    def _generate_fingering(self, chord_name: str) -> ChordFingering | None:
        """Generate fingering algorithmically using music theory."""
        try:
            from .theory import get_chord_fingering

            frets, fingers, barre, start_fret = get_chord_fingering(chord_name)

            # Check if we got a valid fingering (not all muted)
            if all(f == -1 for f in frets):
                return None

            return ChordFingering(
                name=chord_name,
                frets=frets,
                fingers=fingers,
                barre=barre,
                start_fret=start_fret,
            )
        except Exception:
            return None

    def _normalize_chord_name(self, chord_name: str) -> str:
        """Normalize chord name to match database keys."""
        # Handle common variations
        chord_name = chord_name.replace("minor", "m")
        chord_name = chord_name.replace("min", "m")
        chord_name = chord_name.replace("maj", "maj")
        chord_name = chord_name.replace("major", "")

        return chord_name

    def generate_diagram(self, chord_name: str) -> Image.Image:
        """
        Generate a chord diagram image.

        Args:
            chord_name: Name of the chord

        Returns:
            PIL Image of the chord diagram
        """
        fingering = self.get_fingering(chord_name)

        # Create image
        img = Image.new("RGB", (self.width, self.height), "white")
        draw = ImageDraw.Draw(img)

        # Try to load a font, fall back to default
        try:
            font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", self.font_size)
            small_font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 10)
        except OSError:
            font = ImageFont.load_default()
            small_font = font

        # Draw chord name
        text_bbox = draw.textbbox((0, 0), chord_name, font=font)
        text_width = text_bbox[2] - text_bbox[0]
        draw.text(
            ((self.width - text_width) / 2, 2),
            chord_name,
            fill="black",
            font=font,
        )

        if fingering is None:
            # Draw question mark for unknown chord
            draw.text(
                (self.width / 2 - 10, self.height / 2 - 10),
                "?",
                fill="gray",
                font=font,
            )
            return img

        # Draw fretboard
        self._draw_fretboard(draw, fingering)

        # Draw finger positions
        self._draw_fingers(draw, fingering)

        # Draw fret number if not starting at 1
        if fingering.start_fret > 1:
            draw.text(
                (2, self.padding_top + 5),
                str(fingering.start_fret),
                fill="black",
                font=small_font,
            )

        return img

    def _draw_fretboard(self, draw: ImageDraw.Draw, fingering: ChordFingering):
        """Draw the fretboard grid."""
        # Draw nut (thick line at top) or thin line if not at first fret
        nut_y = self.padding_top
        if fingering.start_fret == 1:
            draw.rectangle(
                [
                    self.padding_left - 2,
                    nut_y - 3,
                    self.padding_left + self.fretboard_width + 2,
                    nut_y,
                ],
                fill="black",
            )
        else:
            draw.line(
                [(self.padding_left, nut_y), (self.padding_left + self.fretboard_width, nut_y)],
                fill="black",
                width=1,
            )

        # Draw frets
        for i in range(1, self.frets_shown + 1):
            y = self.padding_top + i * self.fret_spacing
            draw.line(
                [(self.padding_left, y), (self.padding_left + self.fretboard_width, y)],
                fill="gray",
                width=1,
            )

        # Draw strings
        for i in range(6):
            x = self.padding_left + i * self.string_spacing
            draw.line(
                [(x, self.padding_top), (x, self.padding_top + self.fretboard_height)],
                fill="black",
                width=1,
            )

    def _draw_fingers(self, draw: ImageDraw.Draw, fingering: ChordFingering):
        """Draw finger positions on the fretboard."""
        for i, fret in enumerate(fingering.frets):
            x = self.padding_left + i * self.string_spacing

            if fret == -1:
                # Muted string - draw X above nut
                self._draw_x(draw, x, self.padding_top - 10)
            elif fret == 0:
                # Open string - draw O above nut
                self._draw_o(draw, x, self.padding_top - 10)
            else:
                # Fretted note - draw filled circle
                relative_fret = fret - fingering.start_fret + 1
                y = self.padding_top + (relative_fret - 0.5) * self.fret_spacing
                draw.ellipse(
                    [x - self.dot_radius, y - self.dot_radius, x + self.dot_radius, y + self.dot_radius],
                    fill="black",
                )

        # Draw barre if present
        if fingering.barre is not None:
            barre_fret = fingering.barre - fingering.start_fret + 1
            if 1 <= barre_fret <= self.frets_shown:
                y = self.padding_top + (barre_fret - 0.5) * self.fret_spacing

                # Find leftmost and rightmost strings in barre
                barre_strings = [
                    i for i, f in enumerate(fingering.frets)
                    if f == fingering.barre
                ]
                if len(barre_strings) >= 2:
                    left_x = self.padding_left + min(barre_strings) * self.string_spacing
                    right_x = self.padding_left + max(barre_strings) * self.string_spacing
                    draw.rounded_rectangle(
                        [left_x - self.dot_radius, y - 4, right_x + self.dot_radius, y + 4],
                        radius=4,
                        fill="black",
                    )

    def _draw_x(self, draw: ImageDraw.Draw, x: float, y: float):
        """Draw an X for muted string."""
        size = 4
        draw.line([(x - size, y - size), (x + size, y + size)], fill="black", width=2)
        draw.line([(x - size, y + size), (x + size, y - size)], fill="black", width=2)

    def _draw_o(self, draw: ImageDraw.Draw, x: float, y: float):
        """Draw an O for open string."""
        size = 4
        draw.ellipse([x - size, y - size, x + size, y + size], outline="black", width=1)

    def generate_diagram_bytes(self, chord_name: str, format: str = "PNG") -> bytes:
        """Generate chord diagram and return as bytes."""
        img = self.generate_diagram(chord_name)
        buffer = BytesIO()
        img.save(buffer, format=format)
        return buffer.getvalue()


def generate_chord_diagram(chord_name: str, width: int = 100, height: int = 120) -> Image.Image:
    """
    Convenience function to generate a chord diagram.

    Args:
        chord_name: Name of the chord
        width: Image width in pixels
        height: Image height in pixels

    Returns:
        PIL Image of the chord diagram
    """
    generator = ChordDiagramGenerator(width=width, height=height)
    return generator.generate_diagram(chord_name)
