"""Chord scraping from multiple sources."""

import html
import json
import re
from dataclasses import dataclass, field
from urllib.parse import quote, quote_plus, urlencode

import requests
from bs4 import BeautifulSoup


@dataclass
class ChordPosition:
    """A chord at a specific position in a line."""

    chord: str
    position: int  # Character position in the line


@dataclass
class ChordLine:
    """A line of lyrics with chord positions."""

    lyrics: str
    chords: list[ChordPosition] = field(default_factory=list)
    is_section_header: bool = False  # True for [Verse], [Chorus], etc.


@dataclass
class ChordSheet:
    """Complete chord sheet with metadata."""

    title: str
    artist: str
    lines: list[ChordLine]
    unique_chords: list[str]
    source: str
    capo: int | None = None
    tuning: str | None = None
    difficulty: str | None = None


class ChordScraper:
    """Scrape chord sheets from various sources."""

    # More comprehensive chord pattern
    CHORD_PATTERN = r"""
        \b
        [A-G]           # Root note
        [#b]?           # Optional sharp/flat
        (?:             # Chord quality (optional)
            m(?:aj)?|   # minor or major
            min|maj|    # alternate spellings
            dim|aug|    # diminished/augmented
            sus[24]?|   # suspended
            add|        # added tone
            M|          # Major
            \+|-        # augmented/diminished symbols
        )?
        (?:             # Extensions (optional)
            [0-9]+|     # 7, 9, 11, 13
            6/9         # six-nine chord
        )?
        (?:             # Alterations (optional)
            (?:[#b][0-9]+)*  # #5, b9, etc.
        )?
        (?:             # Bass note (optional)
            /[A-G][#b]?
        )?
        \b
    """

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/120.0.0.0 Safari/537.36"
            ),
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        })

    def _log(self, message: str):
        """Print debug message if verbose mode is on."""
        if self.verbose:
            print(f"  [scraper] {message}")

    def search(self, title: str, artist: str | None = None) -> ChordSheet | None:
        """
        Search for chord sheets, trying multiple sources.

        Args:
            title: Song title
            artist: Artist name (optional but recommended)

        Returns:
            ChordSheet or None if not found
        """
        sources = [
            ("Ultimate Guitar", self._search_ultimate_guitar),
            ("Cifra Club", self._search_cifra_club),
            ("E-Chords", self._search_echords),
        ]

        for source_name, search_func in sources:
            self._log(f"Trying {source_name}...")
            try:
                result = search_func(title, artist)
                if result:
                    self._log(f"Found on {source_name}!")
                    return result
            except Exception as e:
                self._log(f"{source_name} error: {e}")
                continue

        return None

    # -------------------------------------------------------------------------
    # Ultimate Guitar
    # -------------------------------------------------------------------------

    def _search_ultimate_guitar(self, title: str, artist: str | None) -> ChordSheet | None:
        """Search Ultimate Guitar using their API."""
        try:
            # Clean up the query - remove special characters that interfere with search
            clean_title = re.sub(r"['\"\(\)\[\]]", "", title)
            clean_artist = re.sub(r"['\"\(\)\[\]]", "", artist) if artist else ""
            query = f"{clean_artist} {clean_title}".strip()

            self._log(f"Searching UG for: {query}")

            # Try the search with type filter for chords
            response = self.session.get(
                "https://www.ultimate-guitar.com/search.php",
                params={
                    "search_type": "title",
                    "value": query,
                    "type": "300",  # 300 = Chords type filter
                },
                timeout=15,
            )

            if response.status_code != 200:
                return None

            # Extract data from the page
            soup = BeautifulSoup(response.text, "lxml")

            # UG embeds JSON data in a div with class "js-store"
            store_div = soup.find("div", class_="js-store")
            if store_div and store_div.get("data-content"):
                try:
                    data = json.loads(store_div["data-content"])
                    return self._parse_ug_search_results(data, title, artist)
                except json.JSONDecodeError:
                    pass

            # Fallback: try to find data in script tags
            for script in soup.find_all("script"):
                script_text = script.string or ""
                if "window.UGAPP.store.page" in script_text:
                    match = re.search(
                        r"window\.UGAPP\.store\.page\s*=\s*(\{.*?\});",
                        script_text,
                        re.DOTALL
                    )
                    if match:
                        try:
                            data = json.loads(match.group(1))
                            return self._parse_ug_search_results(data, title, artist)
                        except json.JSONDecodeError:
                            continue

            return None

        except Exception as e:
            self._log(f"UG search error: {e}")
            return None

    def _parse_ug_search_results(self, data: dict, title: str, artist: str | None) -> ChordSheet | None:
        """Parse UG search results and fetch the best tab."""
        try:
            # Navigate to results
            results = data.get("store", {}).get("page", {}).get("data", {}).get("results", [])
            if not results:
                results = data.get("data", {}).get("results", [])

            if not results:
                return None

            # Filter for chord tabs
            chord_tabs = [
                r for r in results
                if isinstance(r, dict) and r.get("type") in ("Chords", "chords")
            ]

            if not chord_tabs:
                # Accept any type with tab_url
                chord_tabs = [r for r in results if isinstance(r, dict) and r.get("tab_url")]

            if not chord_tabs:
                return None

            # Score tabs by relevance to search query AND rating
            def normalize(s):
                """Normalize string for comparison."""
                import unicodedata
                s = s.lower()
                # Remove accents
                s = unicodedata.normalize('NFKD', s).encode('ASCII', 'ignore').decode('ASCII')
                # Remove punctuation
                s = re.sub(r"[^\w\s]", "", s)
                # Normalize whitespace
                s = " ".join(s.split())
                return s

            def match_score(tab):
                tab_title = normalize(tab.get("song_name") or "")
                tab_artist = normalize(tab.get("artist_name") or "")
                search_title = normalize(title)
                search_artist = normalize(artist or "")

                # Penalize mashups, covers, medleys
                penalty = 0
                full_tab_title = (tab.get("song_name") or "").lower()
                if "mashup" in tab_artist or "mashup" in full_tab_title:
                    penalty = 200
                if "misc" in tab_artist:
                    penalty = 150
                if " - " in full_tab_title:  # Multiple songs in title
                    penalty = 100

                # Artist matching score (most important - must match artist field)
                artist_score = 0
                if search_artist:
                    if tab_artist == search_artist:
                        artist_score = 200  # Exact match
                    elif search_artist in tab_artist or tab_artist in search_artist:
                        artist_score = 150  # Substring match
                    elif any(word in tab_artist for word in search_artist.split() if len(word) > 2):
                        artist_score = 50  # Partial word match
                    else:
                        artist_score = -100  # Artist doesn't match at all
                else:
                    artist_score = 50  # No artist specified, neutral

                # Title matching score
                title_score = 0
                if tab_title == search_title:
                    title_score = 100  # Exact match
                elif search_title in tab_title or tab_title in search_title:
                    title_score = 75  # Substring match
                elif any(word in tab_title for word in search_title.split() if len(word) > 3):
                    title_score = 25  # Partial word match

                # Rating/votes score (0-50)
                rating = tab.get("rating", 0) or 0
                votes = tab.get("votes", 0) or 0
                quality_score = min(rating * min(votes, 100) / 100, 50)

                total = artist_score + title_score + quality_score - penalty
                return total

            chord_tabs.sort(key=match_score, reverse=True)
            best_tab = chord_tabs[0]

            # Log top matches for debugging
            if self.verbose:
                for i, tab in enumerate(chord_tabs[:3]):
                    score = match_score(tab)
                    self._log(f"  #{i+1} ({score:.0f}): {tab.get('artist_name')} - {tab.get('song_name')}")

            # Verify the best match is actually relevant
            best_score = match_score(best_tab)
            if best_score < 100:  # Need reasonable title + artist match
                self._log(f"Best match score too low: {best_score}")
                return None

            # Fetch the tab content
            tab_url = best_tab.get("tab_url")
            if not tab_url:
                return None

            return self._fetch_ug_tab(tab_url, best_tab)

        except Exception as e:
            self._log(f"UG parse error: {e}")
            return None

    def _fetch_ug_tab(self, url: str, metadata: dict) -> ChordSheet | None:
        """Fetch and parse a specific UG tab page."""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Try to get data from js-store div first
            store_div = soup.find("div", class_="js-store")
            tab_data = None

            if store_div and store_div.get("data-content"):
                try:
                    tab_data = json.loads(store_div["data-content"])
                except json.JSONDecodeError:
                    pass

            if not tab_data:
                # Try script tags
                for script in soup.find_all("script"):
                    script_text = script.string or ""
                    if "window.UGAPP.store.page" in script_text:
                        match = re.search(
                            r"window\.UGAPP\.store\.page\s*=\s*(\{.*?\});",
                            script_text,
                            re.DOTALL,
                        )
                        if match:
                            try:
                                tab_data = json.loads(match.group(1))
                                break
                            except json.JSONDecodeError:
                                continue

            if not tab_data:
                return None

            # Extract content - try multiple paths
            content = None
            capo = None
            tuning = None

            # Path 1: store.page.data.tab_view.wiki_tab.content
            tab_view = (
                tab_data.get("store", {}).get("page", {}).get("data", {}).get("tab_view", {})
            )
            if tab_view:
                wiki_tab = tab_view.get("wiki_tab", {})
                content = wiki_tab.get("content")
                meta = tab_view.get("meta", {})
                capo = meta.get("capo")
                tuning_info = meta.get("tuning", {})
                tuning = tuning_info.get("name") if isinstance(tuning_info, dict) else None

            # Path 2: data.tab_view.wiki_tab.content
            if not content:
                tab_view = tab_data.get("data", {}).get("tab_view", {})
                if tab_view:
                    wiki_tab = tab_view.get("wiki_tab", {})
                    content = wiki_tab.get("content")

            # Path 3: data.tab.content
            if not content:
                content = tab_data.get("data", {}).get("tab", {}).get("content")

            if not content:
                self._log("No content found in tab data")
                return None

            # Parse the chord content
            lines = self._parse_chord_content(content)
            unique_chords = self._extract_unique_chords(lines)

            if not unique_chords:
                self._log("No chords found in content")
                return None

            return ChordSheet(
                title=metadata.get("song_name", "Unknown"),
                artist=metadata.get("artist_name", "Unknown"),
                lines=lines,
                unique_chords=unique_chords,
                source="Ultimate Guitar",
                capo=capo,
                tuning=tuning,
                difficulty=metadata.get("difficulty"),
            )

        except Exception as e:
            self._log(f"UG tab fetch error: {e}")
            return None

    # -------------------------------------------------------------------------
    # Cifra Club (Brazilian, but has many English songs too)
    # -------------------------------------------------------------------------

    def _search_cifra_club(self, title: str, artist: str | None) -> ChordSheet | None:
        """Search Cifra Club."""
        try:
            query = f"{artist} {title}" if artist else title
            search_url = f"https://www.cifraclub.com.br/search/?q={quote_plus(query)}"

            response = self.session.get(search_url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Find song links in search results
            song_links = soup.select("a.art_music-link, a.gs-title")
            if not song_links:
                # Try alternative selectors
                song_links = soup.select("div.gs-result a[href*='/cifra/']")

            if not song_links:
                return None

            # Get first result URL
            first_link = song_links[0]
            song_url = first_link.get("href", "")
            if not song_url.startswith("http"):
                song_url = "https://www.cifraclub.com.br" + song_url

            return self._fetch_cifra_club_tab(song_url, title, artist)

        except Exception as e:
            self._log(f"Cifra Club error: {e}")
            return None

    def _fetch_cifra_club_tab(self, url: str, title: str, artist: str | None) -> ChordSheet | None:
        """Fetch tab from Cifra Club."""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Get song info
            song_title = title
            song_artist = artist

            title_elem = soup.select_one("h1.t1")
            if title_elem:
                song_title = title_elem.get_text(strip=True)

            artist_elem = soup.select_one("h2.t3 a")
            if artist_elem:
                song_artist = artist_elem.get_text(strip=True)

            # Get the chord content
            content_elem = soup.select_one("pre.cifra, div.cifra_cnt pre")
            if not content_elem:
                return None

            content = content_elem.get_text()

            # Parse chords
            lines = self._parse_chord_content(content)
            unique_chords = self._extract_unique_chords(lines)

            if not unique_chords:
                return None

            # Get capo info
            capo = None
            capo_elem = soup.select_one("span.cifra-capo")
            if capo_elem:
                capo_match = re.search(r"(\d+)", capo_elem.get_text())
                if capo_match:
                    capo = int(capo_match.group(1))

            return ChordSheet(
                title=song_title,
                artist=song_artist or "Unknown",
                lines=lines,
                unique_chords=unique_chords,
                source="Cifra Club",
                capo=capo,
            )

        except Exception as e:
            self._log(f"Cifra Club fetch error: {e}")
            return None

    # -------------------------------------------------------------------------
    # E-Chords
    # -------------------------------------------------------------------------

    def _search_echords(self, title: str, artist: str | None) -> ChordSheet | None:
        """Search E-Chords."""
        try:
            query = f"{artist} {title}" if artist else title
            search_url = f"https://www.e-chords.com/search-all/{quote(query.replace(' ', '-'))}"

            response = self.session.get(search_url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Find chord links in results
            chord_links = soup.select("a.lista-a[href*='/chords/']")
            if not chord_links:
                # Try broader selector
                chord_links = soup.select("a[href*='/chords/']")

            if not chord_links:
                return None

            # Get first result
            first_link = chord_links[0]
            song_url = first_link.get("href", "")
            if not song_url.startswith("http"):
                song_url = "https://www.e-chords.com" + song_url

            return self._fetch_echords_tab(song_url, title, artist)

        except Exception as e:
            self._log(f"E-Chords error: {e}")
            return None

    def _fetch_echords_tab(self, url: str, title: str, artist: str | None) -> ChordSheet | None:
        """Fetch tab from E-Chords."""
        try:
            response = self.session.get(url, timeout=15)
            response.raise_for_status()

            soup = BeautifulSoup(response.text, "lxml")

            # Get song info
            song_title = title
            song_artist = artist

            title_elem = soup.select_one("h1.h1-song")
            if title_elem:
                song_title = title_elem.get_text(strip=True)

            artist_elem = soup.select_one("h2.h2-song a")
            if artist_elem:
                song_artist = artist_elem.get_text(strip=True)

            # Get the chord content - e-chords uses pre#core
            content_elem = soup.select_one("pre#core")
            if not content_elem:
                content_elem = soup.select_one("pre.core")

            if not content_elem:
                return None

            # E-chords wraps chords in <u> tags
            # Replace them with the chord text plus markers
            for chord_tag in content_elem.find_all("u"):
                chord_text = chord_tag.get_text()
                chord_tag.replace_with(f"[ch]{chord_text}[/ch]")

            content = content_elem.get_text()

            # Parse chords
            lines = self._parse_chord_content(content)
            unique_chords = self._extract_unique_chords(lines)

            if not unique_chords:
                return None

            return ChordSheet(
                title=song_title,
                artist=song_artist or "Unknown",
                lines=lines,
                unique_chords=unique_chords,
                source="E-Chords",
            )

        except Exception as e:
            self._log(f"E-Chords fetch error: {e}")
            return None

    # -------------------------------------------------------------------------
    # Parsing utilities
    # -------------------------------------------------------------------------

    def _parse_chord_content(self, content: str) -> list[ChordLine]:
        """Parse chord tab content into structured lines."""
        lines = []

        # Remove common chord markers
        content = re.sub(r"\[/?ch\]", "", content)
        content = re.sub(r"\[/?tab\]", "", content)
        content = re.sub(r"<[^>]+>", "", content)  # Remove any HTML tags

        raw_lines = content.split("\n")
        i = 0

        while i < len(raw_lines):
            line = raw_lines[i].rstrip()

            # Skip empty lines but track them for spacing
            if not line.strip():
                lines.append(ChordLine(lyrics=""))
                i += 1
                continue

            # Check if this is a section header
            if self._is_section_header(line):
                lines.append(ChordLine(lyrics=line.strip(), is_section_header=True))
                i += 1
                continue

            # Check if this is a chord line
            if self._is_chord_line(line):
                chord_line = line
                lyrics_line = ""

                # Check if next line is lyrics (not a chord line and not empty)
                if i + 1 < len(raw_lines):
                    next_line = raw_lines[i + 1].rstrip()
                    if next_line.strip() and not self._is_chord_line(next_line) and not self._is_section_header(next_line):
                        lyrics_line = next_line
                        i += 1

                # Parse chord positions
                chords = self._parse_chord_positions(chord_line)
                lines.append(ChordLine(lyrics=lyrics_line, chords=chords))
            else:
                # Just lyrics or text without chords above
                lines.append(ChordLine(lyrics=line))

            i += 1

        return lines

    def _is_section_header(self, line: str) -> bool:
        """Check if line is a section header."""
        stripped = line.strip()

        # Bracketed headers: [Verse], [Chorus], etc.
        if re.match(r"^\[.+\]$", stripped):
            return True

        # Common section names
        lower = stripped.lower()
        section_patterns = [
            r"^(verse|chorus|bridge|intro|outro|pre-chorus|hook|interlude|solo|refrain|coda)\s*[:\d]*$",
            r"^(verse|chorus|bridge|intro|outro|pre-chorus|hook|interlude|solo|refrain|coda)\s+\d+\s*:?$",
        ]

        for pattern in section_patterns:
            if re.match(pattern, lower):
                return True

        return False

    def _is_chord_line(self, line: str) -> bool:
        """Check if a line contains primarily chords."""
        if not line.strip():
            return False

        # Simple chord pattern for detection
        chord_pattern = r"\b[A-G][#b]?(?:m|maj|min|dim|aug|sus|add|M|\+|-)?[0-9]*(?:/[A-G][#b]?)?\b"
        chords = re.findall(chord_pattern, line, re.IGNORECASE)

        if not chords:
            return False

        # Calculate what portion of non-whitespace is chords
        non_space = line.replace(" ", "").replace("\t", "")
        chord_chars = sum(len(c) for c in chords)

        # If most of the content is chords, it's a chord line
        ratio = chord_chars / max(len(non_space), 1)

        # Also check that we don't have too many lowercase sequences (lyrics)
        lowercase_words = re.findall(r"\b[a-z]{3,}\b", line)

        return ratio > 0.6 and len(lowercase_words) < 3

    def _parse_chord_positions(self, chord_line: str) -> list[ChordPosition]:
        """Parse chord names and their positions from a chord line."""
        positions = []
        chord_pattern = r"[A-G][#b]?(?:m|maj|min|dim|aug|sus|add|M|\+|-)?[0-9]*(?:[#b][0-9]+)?(?:/[A-G][#b]?)?"

        for match in re.finditer(chord_pattern, chord_line):
            chord = match.group()
            # Validate it looks like a real chord
            if len(chord) <= 6 or re.match(r"^[A-G][#b]?", chord):
                positions.append(ChordPosition(chord=chord, position=match.start()))

        return positions

    def _extract_unique_chords(self, lines: list[ChordLine]) -> list[str]:
        """Extract unique chord names from all lines."""
        chords = set()
        for line in lines:
            for cp in line.chords:
                chords.add(cp.chord)
        return sorted(chords)


def search_chords(title: str, artist: str | None = None, verbose: bool = False) -> ChordSheet | None:
    """
    Convenience function to search for chord sheets.

    Args:
        title: Song title
        artist: Artist name (optional but recommended)
        verbose: Print debug messages

    Returns:
        ChordSheet or None if not found
    """
    scraper = ChordScraper(verbose=verbose)
    return scraper.search(title, artist)
