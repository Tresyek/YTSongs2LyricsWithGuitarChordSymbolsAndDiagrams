"""YouTube video metadata and audio extraction."""

import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

import yt_dlp


@dataclass
class SongInfo:
    """Extracted song information from YouTube video."""

    title: str
    artist: str | None
    video_title: str
    video_id: str
    duration: int  # seconds
    audio_path: Path | None = None


# Common patterns for parsing artist - song from video titles
TITLE_PATTERNS = [
    # "Artist - Song Title"
    r"^(?P<artist>.+?)\s*[-–—]\s*(?P<title>.+?)(?:\s*\(.*\))?(?:\s*\[.*\])?$",
    # "Artist - Song Title (Official Video)"
    r"^(?P<artist>.+?)\s*[-–—]\s*(?P<title>.+?)\s*\((?:Official|Music|Lyric|Audio).*\)$",
    # "Song Title by Artist"
    r"^(?P<title>.+?)\s+by\s+(?P<artist>.+?)(?:\s*\(.*\))?$",
    # "Artist: Song Title"
    r'^(?P<artist>.+?):\s*"?(?P<title>.+?)"?$',
]


def parse_song_info(video_title: str) -> tuple[str | None, str]:
    """
    Parse artist and song title from a YouTube video title.

    Returns:
        Tuple of (artist, title). Artist may be None if not parseable.
    """
    # Clean up the title
    cleaned = video_title.strip()

    # Remove common suffixes
    for suffix in [
        "(Official Video)",
        "(Official Music Video)",
        "(Official Audio)",
        "(Lyric Video)",
        "(Lyrics)",
        "(Audio)",
        "[Official Video]",
        "[Official Music Video]",
        "[Lyrics]",
        "| Official Video",
        "| Official Music Video",
    ]:
        cleaned = cleaned.replace(suffix, "").strip()

    # Try each pattern
    for pattern in TITLE_PATTERNS:
        match = re.match(pattern, cleaned, re.IGNORECASE)
        if match:
            groups = match.groupdict()
            artist = groups.get("artist", "").strip()
            title = groups.get("title", "").strip()
            if artist and title:
                return artist, title

    # Fallback: use the cleaned title as the song title
    return None, cleaned


def extract_metadata(url: str) -> SongInfo:
    """
    Extract metadata from a YouTube video without downloading.

    Args:
        url: YouTube video URL

    Returns:
        SongInfo with extracted metadata
    """
    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=False)

    video_title = info.get("title", "Unknown")
    video_id = info.get("id", "")
    duration = info.get("duration", 0)

    # Try to get artist from metadata first
    artist = info.get("artist") or info.get("creator") or info.get("uploader")
    track = info.get("track")

    if track:
        # Use metadata if available
        title = track
    else:
        # Parse from video title
        parsed_artist, title = parse_song_info(video_title)
        if not artist or artist == info.get("uploader"):
            artist = parsed_artist

    return SongInfo(
        title=title,
        artist=artist,
        video_title=video_title,
        video_id=video_id,
        duration=duration,
    )


def download_audio(url: str, output_dir: Path | None = None) -> Path:
    """
    Download audio from a YouTube video as MP3.

    Args:
        url: YouTube video URL
        output_dir: Directory to save the audio file. Uses temp dir if None.

    Returns:
        Path to the downloaded audio file
    """
    if output_dir is None:
        output_dir = Path(tempfile.mkdtemp())

    output_template = str(output_dir / "%(id)s.%(ext)s")

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            }
        ],
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(url, download=True)
        video_id = info.get("id", "audio")

    audio_path = output_dir / f"{video_id}.mp3"

    if not audio_path.exists():
        # Try finding any mp3 file in the directory
        mp3_files = list(output_dir.glob("*.mp3"))
        if mp3_files:
            audio_path = mp3_files[0]
        else:
            raise FileNotFoundError(f"Downloaded audio not found in {output_dir}")

    return audio_path


def get_song_info_with_audio(url: str, output_dir: Path | None = None) -> SongInfo:
    """
    Extract metadata and download audio from a YouTube video.

    Args:
        url: YouTube video URL
        output_dir: Directory to save the audio file

    Returns:
        SongInfo with metadata and audio path
    """
    song_info = extract_metadata(url)
    audio_path = download_audio(url, output_dir)
    song_info.audio_path = audio_path
    return song_info
