"""Lyrics fetching from multiple sources."""

import os
import re
from dataclasses import dataclass

import requests
from bs4 import BeautifulSoup


@dataclass
class Lyrics:
    """Fetched lyrics with metadata."""

    text: str
    source: str
    artist: str | None = None
    title: str | None = None


class LyricsFetcher:
    """Fetch lyrics from multiple sources with fallback."""

    def __init__(self, genius_token: str | None = None):
        """
        Initialize the lyrics fetcher.

        Args:
            genius_token: Genius API token. If not provided, will check
                         GENIUS_ACCESS_TOKEN environment variable.
        """
        self.genius_token = genius_token or os.environ.get("GENIUS_ACCESS_TOKEN")
        self.session = requests.Session()
        self.session.headers.update(
            {
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/120.0.0.0 Safari/537.36"
                )
            }
        )

    def fetch(self, title: str, artist: str | None = None) -> Lyrics | None:
        """
        Fetch lyrics for a song, trying multiple sources.

        Args:
            title: Song title
            artist: Artist name (optional but recommended)

        Returns:
            Lyrics object or None if not found
        """
        # Try Genius first if we have a token
        if self.genius_token:
            lyrics = self._fetch_from_genius(title, artist)
            if lyrics:
                return lyrics

        # Try AZLyrics as fallback
        if artist:
            lyrics = self._fetch_from_azlyrics(title, artist)
            if lyrics:
                return lyrics

        return None

    def _fetch_from_genius(self, title: str, artist: str | None = None) -> Lyrics | None:
        """Fetch lyrics from Genius API."""
        if not self.genius_token:
            return None

        try:
            # Search for the song
            search_query = f"{artist} {title}" if artist else title
            search_url = "https://api.genius.com/search"
            headers = {"Authorization": f"Bearer {self.genius_token}"}

            response = self.session.get(
                search_url, headers=headers, params={"q": search_query}, timeout=10
            )
            response.raise_for_status()
            data = response.json()

            hits = data.get("response", {}).get("hits", [])
            if not hits:
                return None

            # Get the first result's URL
            song_url = hits[0]["result"]["url"]
            song_artist = hits[0]["result"]["primary_artist"]["name"]
            song_title = hits[0]["result"]["title"]

            # Scrape lyrics from the page
            lyrics_text = self._scrape_genius_lyrics(song_url)
            if lyrics_text:
                return Lyrics(
                    text=lyrics_text,
                    source="Genius",
                    artist=song_artist,
                    title=song_title,
                )
        except Exception:
            pass

        return None

    def _scrape_genius_lyrics(self, url: str) -> str | None:
        """Scrape lyrics from a Genius song page."""
        try:
            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Genius uses data-lyrics-container for lyrics sections
            lyrics_containers = soup.find_all(attrs={"data-lyrics-container": "true"})

            if not lyrics_containers:
                # Fallback to older class-based selector
                lyrics_div = soup.find("div", class_="lyrics")
                if lyrics_div:
                    return lyrics_div.get_text(separator="\n").strip()
                return None

            # Extract text from all containers
            lyrics_parts = []
            for container in lyrics_containers:
                # Replace <br> with newlines
                for br in container.find_all("br"):
                    br.replace_with("\n")
                lyrics_parts.append(container.get_text())

            lyrics_text = "\n".join(lyrics_parts)

            # Clean up the lyrics
            lyrics_text = self._clean_lyrics(lyrics_text)
            return lyrics_text

        except Exception:
            return None

    def _fetch_from_azlyrics(self, title: str, artist: str) -> Lyrics | None:
        """Fetch lyrics from AZLyrics."""
        try:
            # Format artist and title for AZLyrics URL
            artist_formatted = re.sub(r"[^a-z0-9]", "", artist.lower())
            title_formatted = re.sub(r"[^a-z0-9]", "", title.lower())

            # Remove "the" from start of artist name
            if artist_formatted.startswith("the"):
                artist_formatted = artist_formatted[3:]

            url = f"https://www.azlyrics.com/lyrics/{artist_formatted}/{title_formatted}.html"

            response = self.session.get(url, timeout=10)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Find the lyrics div (it's the one without class after the comment)
            lyrics_div = None
            for div in soup.find_all("div", class_=False):
                if div.get_text(strip=True) and len(div.get_text(strip=True)) > 200:
                    lyrics_div = div
                    break

            if lyrics_div:
                lyrics_text = lyrics_div.get_text(separator="\n").strip()
                lyrics_text = self._clean_lyrics(lyrics_text)
                return Lyrics(
                    text=lyrics_text,
                    source="AZLyrics",
                    artist=artist,
                    title=title,
                )

        except Exception:
            pass

        return None

    def _clean_lyrics(self, text: str) -> str:
        """Clean up lyrics text."""
        # Remove multiple consecutive newlines
        text = re.sub(r"\n{3,}", "\n\n", text)

        # Remove leading/trailing whitespace from each line
        lines = [line.strip() for line in text.split("\n")]
        text = "\n".join(lines)

        # Remove leading/trailing whitespace
        text = text.strip()

        return text


def fetch_lyrics(title: str, artist: str | None = None, genius_token: str | None = None) -> Lyrics | None:
    """
    Convenience function to fetch lyrics.

    Args:
        title: Song title
        artist: Artist name (optional but recommended)
        genius_token: Genius API token (optional)

    Returns:
        Lyrics object or None if not found
    """
    fetcher = LyricsFetcher(genius_token)
    return fetcher.fetch(title, artist)
