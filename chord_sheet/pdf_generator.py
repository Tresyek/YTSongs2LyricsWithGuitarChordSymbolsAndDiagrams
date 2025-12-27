"""PDF generation for chord sheets."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from .alignment import AlignedLine, AlignedSong, format_chord_line
from .chords.diagrams import ChordDiagramGenerator


class ChordSheetPDF:
    """Generate PDF chord sheets."""

    def __init__(self):
        self.diagram_generator = ChordDiagramGenerator(width=80, height=100)
        self._register_fonts()

    def _register_fonts(self):
        """Register monospace fonts for chord alignment."""
        try:
            # Try to register Courier (should be available on most systems)
            pdfmetrics.registerFont(TTFont("CourierNew", "/System/Library/Fonts/Courier.dfont"))
        except Exception:
            pass  # Fall back to built-in Courier

    def generate(
        self,
        song: AlignedSong,
        output_path: Path | str,
        include_diagrams: bool = True,
    ) -> Path:
        """
        Generate a PDF chord sheet.

        Args:
            song: AlignedSong with lyrics and chords
            output_path: Where to save the PDF
            include_diagrams: Whether to include chord diagrams

        Returns:
            Path to the generated PDF
        """
        output_path = Path(output_path)

        # Create document
        doc = SimpleDocTemplate(
            str(output_path),
            pagesize=LETTER,
            rightMargin=0.5 * inch,
            leftMargin=0.5 * inch,
            topMargin=0.5 * inch,
            bottomMargin=0.5 * inch,
        )

        # Build content
        story = []

        # Add title
        story.extend(self._build_header(song))

        # Add chord diagrams
        if include_diagrams and song.unique_chords:
            story.extend(self._build_chord_diagrams(song.unique_chords))

        # Add lyrics with chords
        story.extend(self._build_lyrics(song))

        # Add footer
        story.extend(self._build_footer(song))

        # Generate PDF
        doc.build(story)

        return output_path

    def _build_header(self, song: AlignedSong) -> list:
        """Build the header section with title and artist."""
        styles = getSampleStyleSheet()

        elements = []

        # Title style
        title_style = ParagraphStyle(
            "SongTitle",
            parent=styles["Heading1"],
            fontSize=24,
            spaceAfter=6,
            alignment=1,  # Center
        )

        # Artist style
        artist_style = ParagraphStyle(
            "Artist",
            parent=styles["Normal"],
            fontSize=14,
            textColor=colors.gray,
            spaceAfter=12,
            alignment=1,  # Center
        )

        # Add title
        elements.append(Paragraph(song.title, title_style))

        # Add artist if available
        if song.artist:
            elements.append(Paragraph(f"by {song.artist}", artist_style))

        # Add capo info if available
        if song.capo:
            capo_style = ParagraphStyle(
                "Capo",
                parent=styles["Normal"],
                fontSize=11,
                textColor=colors.darkblue,
                spaceAfter=6,
                alignment=1,
            )
            elements.append(Paragraph(f"Capo: Fret {song.capo}", capo_style))

        elements.append(Spacer(1, 12))

        return elements

    def _build_chord_diagrams(self, chords: list[str]) -> list:
        """Build the chord diagram section."""
        elements = []

        # Generate diagram images
        diagram_data = []
        current_row = []

        diagrams_per_row = 6

        for chord in chords:
            # Generate diagram
            img = self.diagram_generator.generate_diagram(chord)

            # Convert to bytes for ReportLab
            img_buffer = BytesIO()
            img.save(img_buffer, format="PNG")
            img_buffer.seek(0)

            # Create ReportLab image
            rl_img = RLImage(img_buffer, width=60, height=75)
            current_row.append(rl_img)

            if len(current_row) >= diagrams_per_row:
                diagram_data.append(current_row)
                current_row = []

        # Add remaining diagrams
        if current_row:
            # Pad with empty cells
            while len(current_row) < diagrams_per_row:
                current_row.append("")
            diagram_data.append(current_row)

        if diagram_data:
            # Create table for diagrams
            table = Table(diagram_data, colWidths=[70] * diagrams_per_row)
            table.setStyle(
                TableStyle(
                    [
                        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                        ("TOPPADDING", (0, 0), (-1, -1), 5),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ]
                )
            )
            elements.append(table)
            elements.append(Spacer(1, 20))

        return elements

    def _build_lyrics(self, song: AlignedSong) -> list:
        """Build the lyrics section with chords above."""
        styles = getSampleStyleSheet()
        elements = []

        # Styles for different line types
        chord_style = ParagraphStyle(
            "Chords",
            parent=styles["Normal"],
            fontName="Courier",
            fontSize=10,
            textColor=colors.darkblue,
            leading=12,
            spaceBefore=8,
        )

        lyrics_style = ParagraphStyle(
            "Lyrics",
            parent=styles["Normal"],
            fontName="Courier",
            fontSize=10,
            leading=12,
            spaceAfter=2,
        )

        section_style = ParagraphStyle(
            "Section",
            parent=styles["Normal"],
            fontName="Helvetica-Bold",
            fontSize=11,
            textColor=colors.darkgray,
            spaceBefore=15,
            spaceAfter=5,
        )

        for line in song.lines:
            if line.is_section_header:
                elements.append(Paragraph(line.lyrics, section_style))
            elif line.lyrics or line.chords:
                # Format chord line above lyrics
                chord_line, lyrics_line = format_chord_line(line.lyrics, line.chords)

                if chord_line.strip():
                    # Escape special characters and preserve spacing
                    chord_text = self._escape_for_paragraph(chord_line)
                    elements.append(Paragraph(chord_text, chord_style))

                if lyrics_line.strip():
                    lyrics_text = self._escape_for_paragraph(lyrics_line)
                    elements.append(Paragraph(lyrics_text, lyrics_style))
                elif chord_line.strip():
                    # Add small spacer if we only have chords
                    elements.append(Spacer(1, 4))
            else:
                # Empty line - add spacing
                elements.append(Spacer(1, 8))

        return elements

    def _build_footer(self, song: AlignedSong) -> list:
        """Build the footer with source attribution."""
        styles = getSampleStyleSheet()
        elements = []

        footer_style = ParagraphStyle(
            "Footer",
            parent=styles["Normal"],
            fontSize=8,
            textColor=colors.gray,
            spaceBefore=30,
            alignment=1,  # Center
        )

        elements.append(Spacer(1, 20))
        elements.append(
            Paragraph(
                f"Source: {song.source} | Generated by Chord Sheet Generator",
                footer_style,
            )
        )

        return elements

    def _escape_for_paragraph(self, text: str) -> str:
        """Escape special characters and preserve spacing for ReportLab."""
        # Replace special characters
        text = text.replace("&", "&amp;")
        text = text.replace("<", "&lt;")
        text = text.replace(">", "&gt;")

        # Preserve leading spaces using non-breaking spaces
        # Count leading spaces
        stripped = text.lstrip(" ")
        leading_spaces = len(text) - len(stripped)
        text = "&nbsp;" * leading_spaces + stripped

        # Replace multiple spaces with non-breaking spaces to preserve alignment
        # This is a simple approach - keep runs of spaces
        result = []
        space_count = 0
        for char in text:
            if char == " ":
                space_count += 1
            else:
                if space_count > 0:
                    # Use non-breaking spaces for runs > 1
                    if space_count > 1:
                        result.append("&nbsp;" * space_count)
                    else:
                        result.append(" ")
                    space_count = 0
                result.append(char)

        # Handle trailing spaces
        if space_count > 0:
            result.append("&nbsp;" * space_count)

        return "".join(result)


def generate_pdf(
    song: AlignedSong,
    output_path: Path | str,
    include_diagrams: bool = True,
) -> Path:
    """
    Convenience function to generate a PDF chord sheet.

    Args:
        song: AlignedSong with lyrics and chords
        output_path: Where to save the PDF
        include_diagrams: Whether to include chord diagrams

    Returns:
        Path to the generated PDF
    """
    generator = ChordSheetPDF()
    return generator.generate(song, output_path, include_diagrams)
