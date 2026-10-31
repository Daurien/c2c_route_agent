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
from typing import Any
import PIL.Image as PILImage

import fpdf
from fpdf import FPDF # type: ignore

# TrueType Unicode font, embedded in the PDF (subset) with a ToUnicode CMap.
# This is what allows real UTF-8 output: accents, arrows (->), curly quotes,
# em dashes, etc. The core PDF fonts (Helvetica/Courier) are Latin-1 only and
# raise UnicodeEncodeError on anything outside that range, so we cannot use them.
FONT = 'DejaVu'
FONT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'font')
# fpdf 1.7.x API: add_font(family, style, fname, uni=True)
FONT_FILES = {
    '': os.path.join(FONT_DIR, 'DejaVuSans.ttf'),
    'B': os.path.join(FONT_DIR, 'DejaVuSans-Bold.ttf'),
    'I': os.path.join(FONT_DIR, 'DejaVuSans-Oblique.ttf'),
    'BI': os.path.join(FONT_DIR, 'DejaVuSans-BoldOblique.ttf'),
}


def register_fonts(pdf):
    """Register the Unicode font family in every style used by the document."""
    # fpdf 1.7.x caches font metrics as a .pkl next to the TTF, and that cache
    # stores the *absolute* TTF path. A moved/copied checkout would then fail
    # with a confusing error at embed time, so disable the cache (mode 1).
    fpdf.fpdf.FPDF_CACHE_MODE = 1
    for style, path in FONT_FILES.items():
        if not os.path.exists(path):
            raise FileNotFoundError(
                f'Police TTF manquante : {path}\n'
                f'Le dossier {FONT_DIR} doit contenir les fichiers DejaVuSans-*.ttf'
            )
        pdf.add_font(FONT, style, path, uni=True)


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
        """Two-column table where every row is as tall as its tallest cell.

        multi_cell() cannot do this on its own: its `h` argument is the height
        of *one line*, and it draws one bordered cell per line, so a 1-line
        cell ends up with a 1-line box next to a 2-line cell. We therefore
        compute the row height ourselves, draw the background/border rectangles
        at full height, and only paint the text with multi_cell (no border).
        """
        usable = self.w - self.l_margin - self.r_margin
        val_width = usable - key_width
        line_h = 7

        for i, (k, v) in enumerate(rows):
            fill = (i % 2 == 0)

            # Measure with the exact fonts used for drawing: the key is bold,
            # so measuring it with the regular font slightly underestimates
            # its width and can make it wrap to more lines than expected.
            self.set_font(FONT, 'B', 9)
            key_lines = self.multi_cell(key_width, line_h, k, split_only=True)
            self.set_font(FONT, '', 9)
            val_lines = self.multi_cell(val_width, line_h, v, split_only=True)
            row_height = line_h * max(len(key_lines), len(val_lines), 1)

            # Never split a row across two pages.
            if self.get_y() + row_height > self.h - self.b_margin:
                self.add_page()

            y = self.get_y()

            # Background + border spanning the full row height.
            self.set_fill_color(230, 240, 250)
            self.set_draw_color(180, 180, 180)
            style = 'DF' if fill else 'D'
            self.rect(self.l_margin, y, key_width, row_height, style)
            self.rect(self.l_margin + key_width, y, val_width, row_height, style)

            # Text only, vertically centred inside the row.
            self.set_font(FONT, 'B', 9)
            self.set_xy(self.l_margin, y + (row_height - len(key_lines) * line_h) / 2)
            self.multi_cell(key_width, line_h, k, 0, 'L', 0)

            self.set_font(FONT, '', 9)
            self.set_xy(self.l_margin + key_width, y + (row_height - len(val_lines) * line_h) / 2)
            self.multi_cell(val_width, line_h, v, 0, 'L', 0)

            self.set_xy(self.l_margin, y + row_height)


def generate_pdf(data: Any):
    route_name = data['route_name']
    image_dir = os.path.join('.', 'images', route_name)
    output_file = os.path.join(image_dir, f'{route_name}_Synthese.pdf')
    os.makedirs(image_dir, exist_ok=True)

    pdf = PDF(header_text=data['header_text'])
    register_fonts(pdf)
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
    pdf.section_title("Ce que les gens ont raté / Conseils des sorties")
    pdf.render_bullets(data['advice'])

    # Duration
    pdf.section_title("Durée recommandée")
    pdf.info_table(data['duration_rows'], key_width=60)
    pdf.ln(2)  # type: ignore[arg-type]
    pdf.render_bullets(data['duration_bullets'])

    # Gear
    pdf.section_title("Comparaison du matériel")
    pdf.sub_title("Ce que le topo conseille")
    pdf.render_bullets(data['gear_suggested'])
    pdf.sub_title("Ce que les grimpeurs ont réellement utilisé")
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
        pdf.body_text("Ces sorties disposent d'un fichier GPX que tu peux télécharger pour visualiser le tracé exact :")
        for url in gpx_outings:
            pdf.body_text(f'- {url}')

    # Detailed route description
    route_steps = data.get('route_steps', [])
    if route_steps:
        pdf.add_page()
        pdf.section_title("Description détaillée de l'itinéraire")
        for step in route_steps:
            pdf.body_text(step)

    images = data.get('images', [])
    # Sort images by numeric prefix in filename (e.g. "3-title.jpg" -> 3)
    images.sort(key=lambda item: int(item[0].split('-', 1)[0]) if item[0].split('-', 1)[0].isdigit() else 0)

    if images:
        pdf.add_page()
        pdf.section_title("Photos de la voie")
        pdf.body_text("Photos les plus utiles pour comprendre la voie et anticiper les difficultés :")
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
