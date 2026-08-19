# -*- coding: utf-8 -*-
"""
PDF generator for c2c-smuggler route summaries.

Usage:
    python generate_pdf.py data.json          (read JSON from file)
    python generate_pdf.py -                  (read JSON from stdin)
    python generate_pdf.py '<json_string>'    (inline JSON, Unix only)
"""
import sys
import os
import json
import unicodedata
from typing import Any
import PIL.Image as PILImage

from fpdf import FPDF # type: ignore

FONT = 'Helvetica'

# Characters NOT representable in Latin-1 that Helvetica/fpdf2 cannot encode.
# These must be replaced before the NFKD decomposition step.
_NON_LATIN1 = {
    '\u0153': 'oe',   # Œ -> oe
    '\u0152': 'OE',   # Œ -> OE
    '\u0178': 'Y',    # Ÿ -> Y
    '\u2013': '-',    # –  en dash
    '\u2014': '--',   # —  em dash
    '\u2018': "'",    # '  left single quote
    '\u2019': "'",    # '  right single quote
    '\u201c': '"',    # "  left double quote
    '\u201d': '"',    # "  right double quote
    '\u2026': '...',  # …  ellipsis
    '\u2022': '-',    # •  bullet
}


def strip_accents(s):
    """Replace non-Latin-1 chars, then decompose and strip accents."""
    if not isinstance(s, str):
        return s
    for bad, good in _NON_LATIN1.items():
        s = s.replace(bad, good)
    nfkd = unicodedata.normalize('NFKD', s)
    return ''.join(c for c in nfkd if not unicodedata.combining(c))


def sanitize(obj):
    if isinstance(obj, str):
        return strip_accents(obj)
    if isinstance(obj, dict):
        return {k: sanitize(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [sanitize(x) for x in obj]
    if isinstance(obj, tuple):
        return tuple(sanitize(x) for x in obj)
    return obj


class PDF(FPDF):
    def __init__(self, header_text=''):
        super().__init__()
        self.header_text = header_text

    def header(self):
        self.set_font(FONT, 'B', 10)
        self.set_text_color(100, 100, 100)
        self.cell(0, 8, self.header_text, 0, 1, 'C')
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)  # type: ignore[arg-type]

    def footer(self):
        self.set_y(-15)
        self.set_font(FONT, 'I', 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', 0, 0, 'C')

    def section_title(self, title):
        self.set_font(FONT, 'B', 14)
        self.set_text_color(30, 80, 140)
        self.ln(4)  # type: ignore[arg-type]
        self.cell(0, 10, title, 0, 1, 'L')
        self.set_draw_color(30, 80, 140)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(3)  # type: ignore[arg-type]

    def sub_title(self, title):
        self.set_font(FONT, 'B', 11)
        self.set_text_color(60, 60, 60)
        self.ln(2)  # type: ignore[arg-type]
        self.cell(0, 8, title, 0, 1, 'L')
        self.ln(1)  # type: ignore[arg-type]

    def body_text(self, text):
        self.set_font(FONT, '', 9)
        self.set_text_color(30, 30, 30)
        self.multi_cell(0, 5, text)
        self.ln(1)  # type: ignore[arg-type]

    def bullet(self, text):
        """Bullet with proper multi-line indentation."""
        self.set_font(FONT, '', 9)
        self.set_text_color(30, 30, 30)
        x_start = self.get_x()
        self.cell(6, 5, '- ', 0, 0)
        self.multi_cell(0, 5, text)
        self.set_x(x_start)

    def render_bullets(self, items):
        for item in items:
            self.bullet(item)

    def info_table(self, rows, key_width=50):
        """Table with multi_cell wrapping in both key and value columns."""
        self.set_fill_color(230, 240, 250)
        usable = self.w - self.l_margin - self.r_margin
        val_width = usable - key_width
        for i, (k, v) in enumerate(rows):
            fill = (i % 2 == 0)
            y_start = self.get_y()
            # Draw value first to determine row height
            self.set_xy(self.l_margin + key_width, y_start)
            self.set_font(FONT, '', 9)
            self.multi_cell(val_width, 7, v, 1, 'L', fill)
            y_after_val = self.get_y()
            row_height = max(7, y_after_val - y_start)
            # Draw key with the computed row height so both cells align
            self.set_xy(self.l_margin, y_start)
            self.set_font(FONT, 'B', 9)
            self.multi_cell(key_width, row_height, k, 1, 'L', fill)
            self.set_xy(self.l_margin, y_start + row_height)

    def two_col_table(self, rows, col1_width=60):
        """Two-column table with multi_cell wrapping in both columns."""
        self.set_fill_color(230, 240, 250)
        usable = self.w - self.l_margin - self.r_margin
        val_width = usable - col1_width
        for i, (k, v) in enumerate(rows):
            fill = (i % 2 == 0)
            y_start = self.get_y()
            # Draw value first to determine row height
            self.set_xy(self.l_margin + col1_width, y_start)
            self.set_font(FONT, '', 9)
            self.multi_cell(val_width, 7, v, 1, 'L', fill)
            y_after_val = self.get_y()
            row_height = max(7, y_after_val - y_start)
            # Draw key with the computed row height so both cells align
            self.set_xy(self.l_margin, y_start)
            self.set_font(FONT, 'B', 9)
            self.multi_cell(col1_width, row_height, k, 1, 'L', fill)
            self.set_xy(self.l_margin, y_start + row_height)


def generate_pdf(data: Any):
    data = sanitize(data)

    route_name = data['route_name']
    image_dir = os.path.join('.', 'images', route_name)
    output_file = os.path.join(image_dir, f'{route_name}_Synthese.pdf')
    os.makedirs(image_dir, exist_ok=True)

    pdf = PDF(header_text=data['header_text'])
    pdf.alias_nb_pages()
    pdf.set_auto_page_break(auto=True, margin=20)

    # Overview
    pdf.add_page()
    pdf.section_title("Vue d'ensemble de la route")
    pdf.info_table(data['overview_rows'])
    pdf.ln(3)  # type: ignore[arg-type]
    pdf.body_text(data['description'])

    # Key info
    pdf.section_title("Ce qu'il faut savoir")
    for subtitle, bullets in data['key_info']:
        pdf.sub_title(subtitle)
        pdf.render_bullets(bullets)

    # Advice
    pdf.section_title("Ce que les gens ont rate / Conseils des sorties")
    pdf.render_bullets(data['advice'])

    # Duration
    pdf.section_title("Duree recommandee")
    pdf.two_col_table(data['duration_rows'])
    pdf.ln(2)  # type: ignore[arg-type]
    pdf.render_bullets(data['duration_bullets'])

    # Gear
    pdf.section_title("Comparaison du materiel")
    pdf.sub_title("Ce que le topo conseille")
    pdf.render_bullets(data['gear_suggested'])
    pdf.sub_title("Ce que les grimpeurs ont reellement utilise")
    pdf.render_bullets(data['gear_used'])

    # Practical
    pdf.section_title("Notes pratiques")
    pdf.sub_title("Liens externes utiles")
    for link in data['external_links']:
        pdf.body_text(f'- {link}')
    pdf.sub_title("Conseils pratiques")
    pdf.render_bullets(data['practical_tips'])

    # GPX outings
    gpx_outings = data.get('gpx_outings', [])
    if gpx_outings:
        pdf.sub_title(f"Sorties avec trace GPX ({len(gpx_outings)})")
        pdf.body_text("Ces sorties disposent d'un fichier GPX que tu peux telecharger pour visualiser le trace exact :")
        for url in gpx_outings:
            pdf.body_text(f'- {url}')

    # Detailed route description
    route_steps = data.get('route_steps', [])
    if route_steps:
        pdf.add_page()
        pdf.section_title("Description detaillee de l'itineraire")
        for step in route_steps:
            pdf.body_text(step)

    images = data.get('images', [])
    # Sort images by numeric prefix in filename (e.g. "3-title.jpg" -> 3)
    images.sort(key=lambda item: int(item[0].split('-', 1)[0]) if item[0].split('-', 1)[0].isdigit() else 0)

    if images:
        pdf.add_page()
        pdf.section_title("Photos de la voie")
        pdf.body_text("Photos les plus utiles pour comprendre la voie et anticiper les difficultes :")
        for fname, caption in images:
            fpath = os.path.join(image_dir, fname)
            if not os.path.exists(fpath):
                print(f'[WARNING] Image manquante: {fname}')
                continue

            img_w = 170
            
            try:
                with PILImage.open(fpath) as img:
                    orig_w, orig_h = img.size
                aspect = orig_w / orig_h
                img_h = img_w / aspect
                if img_h > 250:  # If height exceeds page limit, scale down
                    img_w = int(250 * aspect)
                    img_h = 250
                x = (210 - img_w) / 2
                if (pdf.get_y()+img_h) > 290:
                    pdf.add_page()
                pdf.image(fpath, x=x, w=img_w)
            except Exception as e:
                print(f'[WARNING] Image non disponible: {caption} ({e})')
                pdf.body_text(f'[Image non disponible : {caption}]')
                continue
            pdf.set_font(FONT, 'I', 8)
            pdf.set_text_color(80, 80, 80)
            pdf.cell(0, 6, caption, 0, 1, 'C')
            pdf.ln(4)  # type: ignore[arg-type]

    pdf.output(output_file)
    print(f'PDF generated: {output_file}')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print('Usage:')
        print('  python generate_pdf.py data.json          (read JSON from file)')
        print('  python generate_pdf.py -                  (read JSON from stdin)')
        print("  python generate_pdf.py '<json_string>'    (inline JSON, Unix only)")
        sys.exit(1)

    arg = sys.argv[1]
    if arg == '-':
        data = json.load(sys.stdin)
    elif os.path.isfile(arg):
        # File path input — works around PowerShell stripping double quotes
        with open(arg, encoding='utf-8') as f:
            data = json.load(f)
    else:
        # Try inline JSON string (works on Unix, broken on PowerShell)
        data = json.loads(arg)

    generate_pdf(data)
