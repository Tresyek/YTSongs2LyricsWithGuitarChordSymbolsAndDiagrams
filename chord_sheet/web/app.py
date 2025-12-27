"""Simple Flask web app for Chord Sheet Generator."""

import os
import sys
import tempfile
import traceback
import uuid
from pathlib import Path

from flask import Flask, render_template, request, send_file, jsonify, make_response

from ..alignment import align_from_chord_sheet, align_chords_with_lyrics, merge_lyrics_with_chords
from ..chords.scraper import search_chords
from ..downloader import extract_metadata
from ..lyrics import fetch_lyrics
from ..pdf_generator import generate_pdf

app = Flask(__name__)
app.config['JSON_SORT_KEYS'] = False


@app.after_request
def add_headers(response):
    """Add CORS and cache control headers to all responses."""
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    # Disable caching for HTML
    if response.content_type and 'text/html' in response.content_type:
        response.headers['Cache-Control'] = 'no-cache, no-store, must-revalidate'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'
    return response


@app.route("/generate", methods=["OPTIONS"])
def generate_options():
    """Handle CORS preflight request."""
    response = make_response()
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type'
    response.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
    return response

# Store generated PDFs temporarily
TEMP_DIR = Path(tempfile.gettempdir()) / "chord_sheets"
TEMP_DIR.mkdir(exist_ok=True)


@app.route("/")
def index():
    """Render the main page."""
    return render_template("index.html")


@app.route("/generate", methods=["POST"])
def generate():
    """Generate a chord sheet from a YouTube URL."""
    data = request.get_json()
    url = data.get("url", "").strip()

    if not url:
        return jsonify({"error": "Please provide a YouTube URL"}), 400

    if "youtube.com" not in url and "youtu.be" not in url:
        return jsonify({"error": "Please provide a valid YouTube URL"}), 400

    try:
        # Step 1: Extract metadata
        song_info = extract_metadata(url)
        status_msg = f"Found: {song_info.artist or 'Unknown'} - {song_info.title}"

        # Step 2: Search for chords
        chord_sheet = search_chords(song_info.title, song_info.artist)

        # Step 3: Get lyrics if needed
        lyrics = None
        if not chord_sheet:
            lyrics = fetch_lyrics(song_info.title, song_info.artist)

        # Step 4: Create aligned song
        if chord_sheet:
            aligned_song = align_from_chord_sheet(chord_sheet)
            source = chord_sheet.source
        elif lyrics:
            aligned_song = merge_lyrics_with_chords(lyrics, None)
            source = "Lyrics only (no chords found)"
        else:
            return jsonify({"error": "Could not find chords or lyrics for this song"}), 404

        # Step 5: Generate PDF
        file_id = str(uuid.uuid4())[:8]
        safe_artist = (song_info.artist or "Unknown").replace("/", "-").replace("\\", "-")[:50]
        safe_title = song_info.title.replace("/", "-").replace("\\", "-")[:50]
        filename = f"{safe_artist} - {safe_title}.pdf"

        output_path = TEMP_DIR / f"{file_id}.pdf"
        generate_pdf(aligned_song, output_path, include_diagrams=True)

        return jsonify({
            "success": True,
            "title": song_info.title,
            "artist": song_info.artist or "Unknown",
            "chords": aligned_song.unique_chords,
            "source": source,
            "download_id": file_id,
            "filename": filename,
        })

    except Exception as e:
        # Log the full error for debugging
        print(f"Error generating chord sheet: {e}", file=sys.stderr)
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500


@app.route("/download/<file_id>")
def download(file_id):
    """Download a generated PDF."""
    # Sanitize file_id to prevent path traversal
    if not file_id.isalnum():
        return jsonify({"error": "Invalid file ID"}), 400

    pdf_path = TEMP_DIR / f"{file_id}.pdf"

    if not pdf_path.exists():
        return jsonify({"error": "File not found or expired"}), 404

    filename = request.args.get("filename", "chord_sheet.pdf")

    return send_file(
        pdf_path,
        mimetype="application/pdf",
        as_attachment=True,
        download_name=filename,
    )


def run_server(host="127.0.0.1", port=5000, debug=False):
    """Run the Flask development server."""
    app.run(host=host, port=port, debug=debug, threaded=True)


if __name__ == "__main__":
    run_server(debug=True)
