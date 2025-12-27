"""Command-line interface for Chord Sheet Generator."""

import sys
from pathlib import Path

import click

from . import __version__
from .alignment import align_chords_with_lyrics, align_from_chord_sheet, merge_lyrics_with_chords
from .chords.scraper import search_chords, ChordScraper
from .downloader import extract_metadata, get_song_info_with_audio
from .lyrics import fetch_lyrics
from .pdf_generator import generate_pdf


def print_step(message: str, status: str = "..."):
    """Print a step with status indicator."""
    icons = {
        "...": "⏳",
        "ok": "✓",
        "warn": "⚠",
        "fail": "✗",
        "skip": "○",
    }
    icon = icons.get(status, "•")
    click.echo(f"  {icon} {message}")


@click.command()
@click.argument("url")
@click.option(
    "-o",
    "--output",
    type=click.Path(),
    help="Output PDF filename. Defaults to 'Artist - Title.pdf'",
)
@click.option(
    "--no-diagrams",
    is_flag=True,
    help="Don't include chord diagrams in the PDF",
)
@click.option(
    "--audio-fallback/--no-audio-fallback",
    default=True,
    help="Use audio analysis if online chords not found (requires audio extras)",
)
@click.option(
    "--genius-token",
    envvar="GENIUS_ACCESS_TOKEN",
    help="Genius API token for lyrics (or set GENIUS_ACCESS_TOKEN env var)",
)
@click.option(
    "-v",
    "--verbose",
    is_flag=True,
    help="Show detailed progress",
)
@click.version_option(version=__version__)
def main(
    url: str,
    output: str | None,
    no_diagrams: bool,
    audio_fallback: bool,
    genius_token: str | None,
    verbose: bool,
):
    """
    Generate a guitar chord sheet PDF from a YouTube video.

    URL should be a YouTube video URL (e.g., https://www.youtube.com/watch?v=...)

    Examples:

        chord-sheet "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

        chord-sheet "https://youtu.be/dQw4w9WgXcQ" -o "my_song.pdf"
    """
    click.echo()
    click.echo(click.style("🎸 Chord Sheet Generator", fg="green", bold=True))
    click.echo()

    # Step 1: Extract video metadata
    click.echo(click.style("Step 1: Fetching video info...", bold=True))
    try:
        song_info = extract_metadata(url)
        print_step(f"Title: {song_info.video_title}", "ok")
        print_step(f"Parsed: {song_info.artist or 'Unknown'} - {song_info.title}", "ok")
    except Exception as e:
        print_step(f"Failed to fetch video: {e}", "fail")
        sys.exit(1)

    click.echo()

    # Step 2: Search for chords online
    click.echo(click.style("Step 2: Searching for chords online...", bold=True))
    chord_sheet = None
    try:
        chord_sheet = search_chords(song_info.title, song_info.artist, verbose=verbose)
        if chord_sheet:
            print_step(f"Found chords on {chord_sheet.source}", "ok")
            print_step(f"Chords: {', '.join(chord_sheet.unique_chords[:10])}", "ok")
            if len(chord_sheet.unique_chords) > 10:
                print_step(f"  ...and {len(chord_sheet.unique_chords) - 10} more", "ok")
        else:
            print_step("No chords found online", "warn")
    except Exception as e:
        if verbose:
            print_step(f"Chord search error: {e}", "warn")
        else:
            print_step("No chords found online", "warn")

    click.echo()

    # Step 3: Fetch lyrics
    click.echo(click.style("Step 3: Fetching lyrics...", bold=True))
    lyrics = None

    # Only fetch lyrics if we don't have them from chord sheet or want to supplement
    if not chord_sheet or not any(line.lyrics.strip() for line in chord_sheet.lines if not line.is_section_header):
        try:
            lyrics = fetch_lyrics(song_info.title, song_info.artist, genius_token)
            if lyrics:
                print_step(f"Found lyrics on {lyrics.source}", "ok")
            else:
                print_step("No lyrics found", "warn")
        except Exception as e:
            if verbose:
                print_step(f"Lyrics fetch error: {e}", "warn")
            else:
                print_step("No lyrics found", "warn")
    else:
        print_step("Using lyrics from chord sheet", "skip")

    click.echo()

    # Step 4: Audio analysis fallback
    audio_chords = None
    if not chord_sheet and audio_fallback:
        click.echo(click.style("Step 4: Analyzing audio for chords...", bold=True))
        try:
            from .chords.analyzer import analyze_audio_chords

            print_step("Downloading audio...", "...")
            song_with_audio = get_song_info_with_audio(url)

            if song_with_audio.audio_path:
                print_step("Analyzing chords...", "...")
                audio_chords = analyze_audio_chords(song_with_audio.audio_path)

                if audio_chords:
                    print_step(
                        f"Detected {len(audio_chords.unique_chords)} chords "
                        f"(confidence: {audio_chords.average_confidence:.0%})",
                        "ok"
                    )
                    print_step(f"Method: {audio_chords.analysis_method}", "ok")
                else:
                    print_step("Audio analysis failed", "warn")
        except ImportError:
            print_step(
                "Audio analysis not available. Install with: pip install chord-sheet-generator[audio]",
                "warn"
            )
        except Exception as e:
            if verbose:
                print_step(f"Audio analysis error: {e}", "warn")
            else:
                print_step("Audio analysis failed", "warn")

        click.echo()
    elif not chord_sheet:
        click.echo(click.style("Step 4: Audio analysis...", bold=True))
        print_step("Skipped (--no-audio-fallback)", "skip")
        click.echo()

    # Step 5: Align and generate PDF
    click.echo(click.style("Step 5: Generating PDF...", bold=True))

    # Determine what we have to work with
    aligned_song = None

    if chord_sheet:
        # Use chord sheet (best case)
        aligned_song = align_from_chord_sheet(chord_sheet)
    elif lyrics and audio_chords:
        # Combine lyrics with detected chords
        chord_names = [c.chord for c in audio_chords.chords]
        aligned_song = align_chords_with_lyrics(lyrics, chord_names)
    elif lyrics:
        # Just lyrics, no chords
        aligned_song = merge_lyrics_with_chords(lyrics, None)
        print_step("Warning: No chords available, generating lyrics-only sheet", "warn")
    elif audio_chords:
        # Just chords, no lyrics
        from .alignment import AlignedLine, AlignedSong
        # Create a simple chord-only sheet
        lines = []
        for chord in audio_chords.chords:
            lines.append(AlignedLine(
                lyrics=f"[{chord.start_time:.1f}s - {chord.end_time:.1f}s]",
                chords=[(0, chord.chord)]
            ))
        aligned_song = AlignedSong(
            title=song_info.title,
            artist=song_info.artist,
            lines=lines,
            unique_chords=audio_chords.unique_chords,
            source="Audio Analysis",
        )
        print_step("Warning: No lyrics found, generating chord timeline", "warn")
    else:
        print_step("No chords or lyrics found. Cannot generate PDF.", "fail")
        sys.exit(1)

    # Generate output filename
    if output:
        output_path = Path(output)
    else:
        # Create filename from artist and title
        safe_artist = (song_info.artist or "Unknown").replace("/", "-").replace("\\", "-")
        safe_title = song_info.title.replace("/", "-").replace("\\", "-")
        output_path = Path(f"{safe_artist} - {safe_title}.pdf")

    try:
        result_path = generate_pdf(
            aligned_song,
            output_path,
            include_diagrams=not no_diagrams,
        )
        print_step(f"Generated: {result_path}", "ok")
    except Exception as e:
        print_step(f"PDF generation failed: {e}", "fail")
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)

    click.echo()
    click.echo(click.style("✅ Done!", fg="green", bold=True))
    click.echo(f"   Output: {result_path.absolute()}")
    click.echo()


if __name__ == "__main__":
    main()
