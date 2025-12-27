"""Audio-based chord detection using autochord or librosa."""

from dataclasses import dataclass
from pathlib import Path


@dataclass
class DetectedChord:
    """A chord detected at a specific timestamp."""

    chord: str
    start_time: float  # seconds
    end_time: float  # seconds
    confidence: float  # 0.0 to 1.0


@dataclass
class ChordAnalysisResult:
    """Result of audio chord analysis."""

    chords: list[DetectedChord]
    unique_chords: list[str]
    average_confidence: float
    analysis_method: str


def analyze_audio_chords(audio_path: Path) -> ChordAnalysisResult | None:
    """
    Analyze an audio file to detect chords.

    This function attempts to use autochord first, then falls back
    to a librosa-based approach if autochord is not available.

    Args:
        audio_path: Path to the audio file (MP3, WAV, etc.)

    Returns:
        ChordAnalysisResult or None if analysis fails
    """
    # Try autochord first
    result = _analyze_with_autochord(audio_path)
    if result:
        return result

    # Try librosa-based analysis as fallback
    result = _analyze_with_librosa(audio_path)
    if result:
        return result

    return None


def _analyze_with_autochord(audio_path: Path) -> ChordAnalysisResult | None:
    """Analyze chords using autochord library."""
    try:
        import autochord

        # autochord returns list of (start_time, end_time, chord_name)
        raw_chords = autochord.recognize(str(audio_path))

        if not raw_chords:
            return None

        chords = []
        for start, end, chord_name in raw_chords:
            # autochord doesn't provide confidence, assume 0.7
            chords.append(
                DetectedChord(
                    chord=_normalize_chord_name(chord_name),
                    start_time=start,
                    end_time=end,
                    confidence=0.7,
                )
            )

        unique_chords = sorted(set(c.chord for c in chords))

        return ChordAnalysisResult(
            chords=chords,
            unique_chords=unique_chords,
            average_confidence=0.7,
            analysis_method="autochord",
        )

    except ImportError:
        return None
    except Exception:
        return None


def _analyze_with_librosa(audio_path: Path) -> ChordAnalysisResult | None:
    """
    Analyze chords using librosa chromagram analysis.

    This is a simpler approach that extracts chroma features
    and matches them to chord templates.
    """
    try:
        import librosa
        import numpy as np

        # Load audio
        y, sr = librosa.load(str(audio_path), sr=22050)

        # Compute chromagram
        hop_length = 512
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=hop_length)

        # Define chord templates (simplified major/minor)
        chord_templates = _get_chord_templates()

        # Analyze each frame
        times = librosa.times_like(chroma, sr=sr, hop_length=hop_length)

        detected = []
        current_chord = None
        current_start = 0.0
        confidences = []

        for i, t in enumerate(times):
            frame = chroma[:, i]

            # Find best matching chord
            best_chord = None
            best_score = 0.0

            for chord_name, template in chord_templates.items():
                # Compute correlation with template
                score = np.dot(frame, template) / (np.linalg.norm(frame) * np.linalg.norm(template) + 1e-10)

                if score > best_score:
                    best_score = score
                    best_chord = chord_name

            # Only accept if confidence is reasonable
            if best_score < 0.5:
                best_chord = "N"  # No chord

            if best_chord != current_chord:
                # Save previous chord
                if current_chord is not None and current_chord != "N":
                    detected.append(
                        DetectedChord(
                            chord=current_chord,
                            start_time=current_start,
                            end_time=t,
                            confidence=np.mean(confidences) if confidences else 0.5,
                        )
                    )
                    confidences = []

                current_chord = best_chord
                current_start = t

            confidences.append(best_score)

        # Add final chord
        if current_chord is not None and current_chord != "N" and times.size > 0:
            detected.append(
                DetectedChord(
                    chord=current_chord,
                    start_time=current_start,
                    end_time=times[-1],
                    confidence=np.mean(confidences) if confidences else 0.5,
                )
            )

        # Merge short segments
        merged = _merge_short_segments(detected, min_duration=1.0)

        if not merged:
            return None

        unique_chords = sorted(set(c.chord for c in merged))
        avg_conf = np.mean([c.confidence for c in merged]) if merged else 0.0

        return ChordAnalysisResult(
            chords=merged,
            unique_chords=unique_chords,
            average_confidence=float(avg_conf),
            analysis_method="librosa",
        )

    except ImportError:
        return None
    except Exception:
        return None


def _get_chord_templates() -> dict[str, list[float]]:
    """Get chroma templates for common chords."""
    import numpy as np

    templates = {}

    # Note indices: C=0, C#=1, D=2, D#=3, E=4, F=5, F#=6, G=7, G#=8, A=9, A#=10, B=11
    note_names = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]

    for i, note in enumerate(note_names):
        # Major chord template (root, major 3rd, perfect 5th)
        major = np.zeros(12)
        major[i] = 1.0  # root
        major[(i + 4) % 12] = 0.8  # major 3rd
        major[(i + 7) % 12] = 0.9  # perfect 5th
        templates[note] = major.tolist()

        # Minor chord template (root, minor 3rd, perfect 5th)
        minor = np.zeros(12)
        minor[i] = 1.0  # root
        minor[(i + 3) % 12] = 0.8  # minor 3rd
        minor[(i + 7) % 12] = 0.9  # perfect 5th
        templates[f"{note}m"] = minor.tolist()

    return templates


def _merge_short_segments(chords: list[DetectedChord], min_duration: float) -> list[DetectedChord]:
    """Merge chord segments shorter than min_duration."""
    if not chords:
        return []

    merged = []
    current = chords[0]

    for next_chord in chords[1:]:
        duration = current.end_time - current.start_time

        if duration < min_duration and current.chord == next_chord.chord:
            # Extend current chord
            current = DetectedChord(
                chord=current.chord,
                start_time=current.start_time,
                end_time=next_chord.end_time,
                confidence=(current.confidence + next_chord.confidence) / 2,
            )
        else:
            if duration >= min_duration or not merged:
                merged.append(current)
            current = next_chord

    merged.append(current)
    return merged


def _normalize_chord_name(chord: str) -> str:
    """Normalize chord name to standard format."""
    # Handle common variations
    chord = chord.replace("min", "m")
    chord = chord.replace("maj", "")
    chord = chord.replace("M", "")

    # Handle N (no chord) and similar
    if chord in ("N", "NC", "X", ""):
        return "N"

    return chord
