#!/usr/bin/env python3
"""Build presentation/Harpocrates.pptx — the major-project deck.

Widescreen, near-black, crimson and gold. Infographics are native shapes.
Regenerate with:  python presentation/build_deck.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

# 16:9
SW = 13.333333
SH = 7.5

BG = RGBColor(0x09, 0x09, 0x09)
CARD = RGBColor(0x0E, 0x0E, 0x0E)
RAISED = RGBColor(0x16, 0x11, 0x13)
HAIR = RGBColor(0x3A, 0x2C, 0x30)
CRIMSON = RGBColor(0xD2, 0x22, 0x43)
CRIMSON_DEEP = RGBColor(0x5C, 0x18, 0x28)
GOLD = RGBColor(0xF0, 0xB7, 0x5C)
GOLD_DIM = RGBColor(0x8A, 0x64, 0x30)
PAPER = RGBColor(0xF3, 0xF0, 0xEA)
MUTED = RGBColor(0xA0, 0x8C, 0x8E)
DIM = RGBColor(0x6E, 0x5C, 0x5E)
CELL = RGBColor(0x1C, 0x16, 0x18)
TRACK = RGBColor(0x1A, 0x14, 0x16)
INK = RGBColor(0x09, 0x09, 0x09)
SWATCH = RGBColor(0x6E, 0x3A, 0x42)

SERIF = "Georgia"
SANS = "Arial"
MONO = "Courier New"

GUIDE = "Dr. Lalit Kumar Vasishtha"
OUT = Path(__file__).resolve().parent / "Harpocrates.pptx"
TOTAL = 20

LEFT = 0.55
RIGHT = 12.78
WIDTH = RIGHT - LEFT  # 12.23
TOP = 1.36


def _rgb_run(run, name, size, color, bold, italic):
    run.font.name = name
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = color
    r_pr = run._r.get_or_add_rPr()
    for tag in ("a:latin", "a:ea", "a:cs"):
        node = r_pr.find(qn(tag))
        if node is None:
            node = etree.SubElement(r_pr, qn(tag))
        node.set("typeface", name)


def add_slide(prs):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    slide._element.set("showMasterSp", "0")
    return slide


def shape(slide, kind, x, y, w, h, fill=None, line=None, lw=1.0, radius=None):
    shp = slide.shapes.add_shape(kind, Inches(x), Inches(y), Inches(w), Inches(h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = Pt(lw)
    if radius is not None and kind == MSO_SHAPE.ROUNDED_RECTANGLE:
        try:
            shp.adjustments[0] = radius
        except Exception:
            pass
    return shp


def rect(slide, x, y, w, h, fill, line=None, lw=1.0):
    return shape(slide, MSO_SHAPE.RECTANGLE, x, y, w, h, fill, line, lw)


def rrect(slide, x, y, w, h, fill=CARD, line=HAIR, lw=1.0, radius=0.08):
    return shape(slide, MSO_SHAPE.ROUNDED_RECTANGLE, x, y, w, h, fill, line, lw, radius)


def oval(slide, x, y, w, h, fill=None, line=None, lw=1.25):
    return shape(slide, MSO_SHAPE.OVAL, x, y, w, h, fill, line, lw)


def text(slide, x, y, w, h, paragraphs, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.auto_size = None
    tf.anchor = anchor
    tf.margin_left = Emu(0)
    tf.margin_right = Emu(0)
    tf.margin_top = Emu(0)
    tf.margin_bottom = Emu(0)
    for i, para in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = para.get("align", align)
        p.space_before = Pt(para.get("before", 0))
        p.space_after = Pt(para.get("after", 0))
        p.line_spacing = para.get("leading", 1.0)
        runs = para["runs"] if "runs" in para else [para]
        for spec in runs:
            run = p.add_run()
            run.text = spec.get("text", "")
            _rgb_run(
                run,
                spec.get("font", SANS),
                spec["size"],
                spec["color"],
                spec.get("bold", False),
                spec.get("italic", False),
            )
    return box


def P(value, size, color, font=SANS, bold=False, italic=False, align=None, before=0, after=0, leading=None):
    spec = {
        "text": value,
        "size": size,
        "color": color,
        "font": font,
        "bold": bold,
        "italic": italic,
        "before": before,
        "after": after,
    }
    if align is not None:
        spec["align"] = align
    if leading is not None:
        spec["leading"] = leading
    return spec


def paint(slide):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = BG
    rect(slide, 0, 0, SW, SH, BG)


def slots(n, x, w, gap):
    cw = (w - gap * (n - 1)) / n
    return [(x + i * (cw + gap), cw) for i in range(n)]


def footer(slide, num, left="HARPOCRATES"):
    text(slide, LEFT, 7.14, 8.6, 0.26, [P(left, 11, DIM, MONO)], anchor=MSO_ANCHOR.MIDDLE)
    text(
        slide,
        9.4,
        7.14,
        3.38,
        0.26,
        [P(f"{num:02d}   /   {TOTAL:02d}", 11, DIM, MONO, align=PP_ALIGN.RIGHT)],
        align=PP_ALIGN.RIGHT,
        anchor=MSO_ANCHOR.MIDDLE,
    )


def chrome(slide, num, kicker, title, footer_left="HARPOCRATES"):
    paint(slide)
    rect(slide, 0, 0, SW, 0.06, CRIMSON)
    rect(slide, 0, 0, 0.07, SH, CRIMSON)
    text(slide, LEFT, 0.18, 10.5, 0.26, [P(kicker, 12, GOLD, MONO)])
    text(slide, LEFT, 0.44, 12.2, 0.56, [P(title, 32, PAPER, SERIF)])
    rect(slide, LEFT, 1.08, 1.4, 0.028, GOLD)
    footer(slide, num, footer_left)


def bubble(slide, x, y, d, label, fill=CRIMSON, fg=PAPER, size=12):
    shp = oval(slide, x, y, d, d, fill)
    tf = shp.text_frame
    tf.word_wrap = False
    tf.auto_size = None
    tf.anchor = MSO_ANCHOR.MIDDLE
    tf.margin_left = Emu(0)
    tf.margin_right = Emu(0)
    tf.margin_top = Emu(0)
    tf.margin_bottom = Emu(0)
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    run = p.add_run()
    run.text = label
    _rgb_run(run, MONO, size, fg, True, False)
    return shp


def chip(slide, x, y, w, h, label, fill=GOLD, fg=INK):
    rrect(slide, x, y, w, h, fill, None, radius=0.5)
    text(
        slide,
        x,
        y,
        w,
        h,
        [P(label, 10, fg, MONO, bold=True, align=PP_ALIGN.CENTER)],
        align=PP_ALIGN.CENTER,
        anchor=MSO_ANCHOR.MIDDLE,
    )


def orbit(slide, x, y, s=0.38):
    oval(slide, x, y, s, s, None, GOLD, 1.35)
    inner = s * 0.28
    oval(slide, x + (s - inner) / 2, y + (s - inner) / 2, inner, inner, CRIMSON)


def pixels(slide, x, y, cols, rows, size, gap):
    for r in range(rows):
        for c in range(cols):
            i = r * cols + c
            if i % 9 == 0:
                color = CRIMSON
            elif i % 17 == 0:
                color = GOLD
            else:
                color = CELL
            rect(slide, x + c * (size + gap), y + r * (size + gap), size, size, color)


def meter(slide, x, y, w, h, fraction, fill):
    rect(slide, x, y, w, h, TRACK)
    rect(slide, x, y, max(0.08, w * fraction), h, fill)


def tick(slide, x, y, w=0.38, color=CRIMSON):
    rect(slide, x, y, w, 0.03, color)


# ---------------------------------------------------------------------------
# Slides
# ---------------------------------------------------------------------------

def slide_title(prs):
    s = add_slide(prs)
    paint(s)
    rect(s, 0, 0, SW, 0.06, CRIMSON)

    text(s, LEFT, 0.40, 6.5, 0.28, [P("MAJOR PROJECT", 13, GOLD, MONO)])
    text(s, LEFT, 0.72, 7.3, 0.95, [P("HARPOCRATES", 54, PAPER, SERIF)])
    text(
        s,
        LEFT,
        1.72,
        7.1,
        0.46,
        [P("The Art of Concealed Communication", 22, GOLD, SERIF, italic=True)],
    )
    rect(s, LEFT, 2.28, 2.5, 0.03, GOLD)
    chip(s, LEFT, 2.46, 1.7, 0.32, "LOSSLESS PNG")
    text(
        s,
        LEFT,
        2.92,
        6.9,
        0.7,
        [P("Place a secret inside an ordinary image. No accounts. No trace. A quiet exchange between pixels and the people you trust.", 16, MUTED, leading=1.05)],
    )

    text(s, LEFT, 3.70, 6.5, 0.24, [P("MAJOR PROJECT GUIDE", 12, GOLD, MONO)])
    text(s, LEFT, 3.98, 6.8, 0.46, [P(GUIDE, 22, PAPER, SERIF)])

    text(s, LEFT, 4.55, 6.5, 0.24, [P("CREATED BY", 12, GOLD, MONO)])
    for i in range(4):
        y = 4.90 + i * 0.42
        text(s, LEFT, y - 0.06, 0.55, 0.32, [P(f"0{i + 1}", 13, DIM, MONO)], anchor=MSO_ANCHOR.MIDDLE)
        rect(s, 1.25, y + 0.08, 5.85, 0.02, GOLD)

    # Right panel — the site's pixel field
    rrect(s, 8.15, 0.42, 4.62, 6.48, CARD, HAIR, radius=0.06)
    orbit(s, 8.42, 0.68, 0.36)
    text(s, 8.92, 0.70, 3.5, 0.32, [P("PRIVATE INSTRUMENT", 12, GOLD, MONO)], anchor=MSO_ANCHOR.MIDDLE)
    pixels(s, 8.72, 1.35, 8, 6, 0.38, 0.09)
    rect(s, 8.72, 4.28, 3.44, 0.015, CRIMSON)
    text(s, 8.50, 4.50, 3.9, 0.28, [P("CARRIER   //   PNG", 13, GOLD, MONO, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER)
    text(s, 8.50, 4.88, 3.9, 0.7, [
        P("MESSAGE PRESENT", 14, PAPER, MONO, align=PP_ALIGN.CENTER),
        P("MESSAGE INVISIBLE", 14, PAPER, MONO, align=PP_ALIGN.CENTER, before=4),
    ], align=PP_ALIGN.CENTER)
    text(s, 8.50, 5.70, 3.9, 0.7, [
        P("01001000  01101001", 13, MUTED, MONO, align=PP_ALIGN.CENTER),
        P("NO SERVER  ·  NO TRACE", 12, DIM, MONO, align=PP_ALIGN.CENTER, before=6),
    ], align=PP_ALIGN.CENTER)

    text(s, LEFT, 7.14, 8.0, 0.26, [P("quiet tools for loud times", 12, DIM, SERIF, italic=True)], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 9.4, 7.14, 3.38, 0.26, [P(f"01   /   {TOTAL:02d}", 11, DIM, MONO, align=PP_ALIGN.RIGHT)], align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)


def slide_map(prs):
    s = add_slide(prs)
    chrome(s, 2, "01  /  MAP", "The path through the work")
    stations = [
        ("01", "IDEA", "Two kinds of hiding, and why this project uses both."),
        ("02", "INSTRUMENT", "Encode, decode, and analyze. One private tool."),
        ("03", "CONTAINER", "Hash, correct, then encrypt the bytes."),
        ("04", "BITS", "The last bit of a pixel, saved as a PNG."),
        ("05", "DETECTION", "Classical tests, then a single verdict."),
        ("06", "LIMITS", "What a calm result still leaves open."),
    ]
    rect(s, 1.15, 2.55, 11.05, 0.02, GOLD_DIM)
    cols = slots(6, LEFT, WIDTH, 0.16)
    for (x, w), (num, name, body) in zip(cols, stations):
        bubble(s, x + (w - 0.52) / 2, 2.30, 0.52, num, size=11)
        rrect(s, x, 3.05, w, 2.35, CARD, HAIR)
        text(s, x + 0.12, 3.22, w - 0.24, 0.55, [P(name, 15, PAPER, SERIF, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER)
        text(s, x + 0.12, 3.82, w - 0.24, 1.4, [P(body, 13, MUTED, align=PP_ALIGN.CENTER, leading=1.05)], align=PP_ALIGN.CENTER)


def slide_conceal(prs):
    s = add_slide(prs)
    chrome(s, 3, "02  /  MANIFESTO", "Conceal what matters")
    text(s, LEFT, 1.55, 6.3, 1.7, [
        P("A message can be", 28, PAPER, SERIF),
        P("everywhere", 28, GOLD, SERIF, italic=True, before=2),
        P("and nowhere.", 28, PAPER, SERIF, before=2),
    ])
    text(
        s,
        LEFT,
        3.55,
        6.15,
        1.5,
        [P("Harpocrates puts a secret in a picture that still looks ordinary. The person you trust has the password. Everyone else sees the picture.", 16, MUTED, leading=1.08)],
    )
    text(s, LEFT, 5.25, 6.15, 1.3, [
        P("NO ACCOUNTS", 13, GOLD, MONO),
        P("Nothing to sign up for. Nothing stored under a name.", 15, PAPER, before=6),
    ])

    promises = [
        ("01", "AES-256", "A password keeps the message unreadable, even when the image is shared."),
        ("02", "LOSSLESS PNG", "The carrier stays visually the same. A direct copy keeps the hidden bits."),
        ("03", "NO ACCOUNT", "No tracking and no sign-in. The ritual is drag, drop, done."),
        ("04", "INSTANT REVEAL", "Bring the marked image back. One password surfaces the secret."),
    ]
    for i, (num, title, body) in enumerate(promises):
        y = 1.40 + i * 1.32
        rrect(s, 7.15, y, 5.63, 1.20, CARD, HAIR)
        text(s, 7.35, y + 0.16, 0.6, 0.28, [P(num, 12, CRIMSON, MONO)])
        text(s, 8.05, y + 0.14, 4.5, 0.32, [P(title, 15, PAPER, SERIF)])
        text(s, 7.35, y + 0.52, 5.2, 0.55, [P(body, 13, MUTED, leading=1.0)])


def slide_two_secrets(prs):
    s = add_slide(prs)
    chrome(s, 4, "03  /  IDEA", "Two different secrets")
    # Cryptography
    rrect(s, LEFT, 1.42, 6.0, 4.35, CARD, HAIR)
    tick(s, 0.78, 1.64)
    text(s, 0.78, 1.82, 5.4, 0.26, [P("CRYPTOGRAPHY", 12, GOLD, MONO)])
    text(s, 0.78, 2.12, 5.4, 0.4, [P("Hides the contents", 22, PAPER, SERIF)])
    # lock
    oval(s, 0.95, 2.75, 0.62, 0.52, None, GOLD, 2.0)
    rrect(s, 0.78, 3.08, 0.96, 0.72, CRIMSON, None, radius=0.12)
    oval(s, 1.14, 3.26, 0.22, 0.22, GOLD)
    rect(s, 1.21, 3.44, 0.08, 0.18, GOLD)
    text(s, 2.00, 2.85, 4.2, 1.5, [
        P("The lock is the point.", 16, PAPER),
        P("Anyone can see that a secret is sitting there.", 15, MUTED, before=8),
    ])
    text(s, 0.78, 4.85, 5.4, 0.6, [P("A locked box announces itself.", 14, DIM, SERIF, italic=True)])

    # Steganography
    rrect(s, 6.78, 1.42, 6.0, 4.35, CARD, HAIR)
    tick(s, 7.02, 1.64, color=GOLD)
    text(s, 7.02, 1.82, 5.4, 0.26, [P("STEGANOGRAPHY", 12, GOLD, MONO)])
    text(s, 7.02, 2.12, 5.4, 0.4, [P("Hides the fact", 22, PAPER, SERIF)])
    pixels(s, 7.05, 2.75, 6, 3, 0.22, 0.06)
    text(s, 8.85, 2.85, 3.6, 1.4, [
        P("The file looks ordinary.", 16, PAPER),
        P("The message is in the picture, and the picture does not say so.", 15, MUTED, before=8),
    ])
    text(s, 7.02, 4.85, 5.4, 0.6, [P("An ordinary picture keeps the secret quiet.", 14, DIM, SERIF, italic=True)])

    rrect(s, LEFT, 5.95, WIDTH, 1.00, RAISED, HAIR)
    rect(s, LEFT, 5.95, 0.08, 1.00, CRIMSON)
    text(s, 0.85, 6.08, 11.6, 0.28, [P("HARPOCRATES DOES BOTH", 13, GOLD, MONO)])
    text(s, 0.85, 6.40, 11.6, 0.4, [P("The bits are invisible. The payload is still encrypted.", 16, PAPER, SERIF)])


def slide_pixel(prs):
    s = add_slide(prs)
    chrome(s, 5, "04  /  PIXEL", "Everywhere and nowhere")
    text(s, LEFT, 1.36, 7.4, 0.24, [P("ONE COLOR CHANNEL, EIGHT BITS", 12, GOLD, MONO)])

    cell_w, gap = 0.78, 0.07
    row_w = 8 * cell_w + 7 * gap

    def bit_row(y, bits, hot_last):
        for i, bit in enumerate(bits):
            x = LEFT + i * (cell_w + gap)
            hot = hot_last and i == 7
            rect(s, x, y, cell_w, 0.62, CRIMSON if hot else RAISED, GOLD if hot else HAIR, 1.15)
            text(
                s, x, y, cell_w, 0.62,
                [P(bit, 20, INK if hot else PAPER, MONO, bold=True, align=PP_ALIGN.CENTER)],
                align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE,
            )
        text(s, LEFT, y + 0.66, 1.3, 0.22, [P("MSB  7", 11, DIM, MONO)])
        text(
            s, LEFT + row_w - 1.3, y + 0.66, 1.3, 0.22,
            [P("LSB  0", 11, GOLD if hot_last else DIM, MONO, align=PP_ALIGN.RIGHT)],
            align=PP_ALIGN.RIGHT,
        )

    text(s, LEFT, 1.68, 4.0, 0.22, [P("COVER", 12, DIM, MONO)])
    bit_row(1.94, "01111000", False)
    text(s, LEFT, 2.92, 5.0, 0.22, [P("STEGO    ·    LAST BIT FLIPPED", 12, GOLD, MONO)])
    bit_row(3.18, "01111001", True)

    text(s, LEFT, 4.22, 1.5, 0.2, [P("COVER", 11, DIM, MONO)])
    text(s, 2.35, 4.22, 1.5, 0.2, [P("STEGO", 11, DIM, MONO)])
    rect(s, LEFT, 4.46, 1.2, 0.95, SWATCH)
    rect(s, 2.35, 4.46, 1.2, 0.95, SWATCH)
    text(s, 3.75, 4.46, 3.7, 1.0, [
        P("Same swatch, on purpose.", 15, PAPER, SERIF),
        P("One count in one channel sits below what the eye keeps.", 13, MUTED, before=4),
    ])

    rrect(s, 8.05, 1.68, 4.73, 3.73, CARD, HAIR)
    text(s, 8.28, 1.86, 4.3, 0.24, [P("THREE CHANNELS", 12, GOLD, MONO)])
    for i, name in enumerate(("R", "G", "B")):
        y = 2.30 + i * 0.72
        text(s, 8.28, y, 0.36, 0.36, [P(name, 14, PAPER, MONO, bold=True)], anchor=MSO_ANCHOR.MIDDLE)
        for b in range(8):
            rect(s, 8.72 + b * 0.44, y + 0.02, 0.38, 0.32, CRIMSON if b == 7 else CELL)
    text(s, 8.28, 4.55, 4.3, 0.6, [P("The crimson cell is the bit this path spends, on every channel.", 13, MUTED, leading=1.02)])

    rrect(s, LEFT, 5.62, WIDTH, 1.30, RAISED, HAIR)
    text(s, 0.78, 5.78, 11.7, 0.95, [
        P("A photograph is already a field of small decisions. Harpocrates uses the least significant of them.", 16, PAPER, SERIF),
        P("The live path writes one bit per channel, then saves a PNG.", 14, MUTED, before=3),
    ])


def slide_payloads(prs):
    s = add_slide(prs)
    chrome(s, 6, "05  /  PAYLOAD", "What can travel inside")
    cards = [
        ("01", "TEXT MESSAGE", "Typed straight into the instrument.", "Up to 4,000 characters.", "lines"),
        ("02", "TEXT FILE", "A document, carried whole.", ".txt    .md    .html    .json    .csv", "file"),
        ("03", "IMAGE", "A smaller picture, inside the cover.", "A same-size PNG often will not fit.", "grid"),
    ]
    cols = slots(3, LEFT, WIDTH, 0.2)
    for (x, w), (num, title, line, detail, icon) in zip(cols, cards):
        rrect(s, x, 1.45, w, 4.15, CARD, HAIR)
        text(s, x + 0.28, 1.68, w - 0.5, 0.28, [P(num, 13, CRIMSON, MONO)])
        if icon == "lines":
            for i in range(4):
                rect(s, x + 0.28, 2.25 + i * 0.28, w * (0.72 - i * 0.08), 0.08, GOLD if i == 0 else CELL)
        elif icon == "file":
            rrect(s, x + 0.28, 2.20, 1.15, 1.35, RAISED, GOLD, lw=1.25, radius=0.08)
            shape(s, MSO_SHAPE.RIGHT_TRIANGLE, x + 0.95, 2.20, 0.48, 0.48, GOLD)
            rect(s, x + 1.05, 2.28, 0.30, 0.08, CARD)
        else:
            pixels(s, x + 0.28, 2.20, 5, 3, 0.22, 0.06)
        text(s, x + 0.28, 3.85, w - 0.5, 0.4, [P(title, 18, PAPER, SERIF)])
        text(s, x + 0.28, 4.35, w - 0.5, 0.9, [
            P(line, 14, MUTED),
            P(detail, 14, GOLD, before=6),
        ])
    rrect(s, LEFT, 5.80, WIDTH, 1.12, RAISED, HAIR)
    text(s, 0.80, 5.98, 11.7, 0.78, [
        P("THE COVER STAYS A PICTURE", 12, GOLD, MONO),
        P("The file you hand someone still looks like the picture you started with.", 16, PAPER, SERIF, before=4),
    ])


def slide_instrument(prs):
    s = add_slide(prs)
    chrome(s, 7, "06  /  INSTRUMENT", "The instrument")
    modes = [
        ("00", "MANIFESTO", "Why it exists", "The argument: a message can sit in the open and still stay private."),
        ("01", "ENCODE", "Place the secret", "Cover, payload, optional password. Out comes a PNG."),
        ("02", "DECODE", "Bring it back", "The marked image and the password. Out comes the secret."),
        ("03", "ANALYZE", "Ask the file", "Does this picture, or this text, look like it is carrying something?"),
    ]
    cols = slots(4, LEFT, WIDTH, 0.18)
    for (x, w), (num, name, title, body) in zip(cols, modes):
        rrect(s, x, 1.50, w, 4.55, CARD, HAIR)
        rect(s, x, 1.50, w, 0.08, CRIMSON if num != "00" else GOLD)
        text(s, x + 0.22, 1.78, w - 0.4, 0.4, [P(num, 20, GOLD, MONO)])
        text(s, x + 0.22, 2.35, w - 0.4, 0.7, [P(name, 18, PAPER, SERIF)])
        text(s, x + 0.22, 3.15, w - 0.4, 0.55, [P(title, 15, GOLD, SERIF, italic=True)])
        text(s, x + 0.22, 3.80, w - 0.4, 1.8, [P(body, 14, MUTED, leading=1.05)])
    text(s, LEFT, 6.25, WIDTH, 0.5, [P("Same four words as the navigation on the site.", 14, DIM, SERIF, italic=True)])


def slide_system(prs):
    s = add_slide(prs)
    chrome(s, 8, "07  /  SYSTEM", "How the system is split")
    panels = [
        ("BROWSER", "React instrument", [
            "Raster covers come in here.",
            "Spatial LSB runs in the page.",
            "The file that leaves is a PNG.",
            "This path stays on the device.",
        ]),
        ("SHARED WIRE", "HSTG version 2", [
            "Same magic. Same header.",
            "Same AES-256-GCM layout.",
            "Same byte order, both sides.",
            "Either side can read it.",
        ]),
        ("PYTHON", "Library and FastAPI", [
            "The research engines live here.",
            "Steganalysis lives here.",
            "The detectors live here.",
            "The bytes match the browser.",
        ]),
    ]
    gap = 0.55
    card_w = (WIDTH - 2 * gap) / 3
    xs = [LEFT, LEFT + card_w + gap, LEFT + 2 * (card_w + gap)]
    for x, (kicker, title, lines) in zip(xs, panels):
        rrect(s, x, 1.45, card_w, 4.35, CARD, HAIR)
        tick(s, x + 0.24, 1.68, color=GOLD if kicker == "SHARED WIRE" else CRIMSON)
        text(s, x + 0.24, 1.88, card_w - 0.45, 0.26, [P(kicker, 12, GOLD, MONO)])
        text(s, x + 0.24, 2.22, card_w - 0.45, 0.7, [P(title, 20, PAPER, SERIF)])
        for i, line in enumerate(lines):
            y = 3.15 + i * 0.55
            oval(s, x + 0.28, y + 0.06, 0.14, 0.14, CRIMSON if i == 0 else GOLD)
            text(s, x + 0.56, y, card_w - 0.8, 0.45, [P(line, 14, PAPER)])
    # arrows into the center
    shape(s, MSO_SHAPE.RIGHT_ARROW, xs[0] + card_w + 0.08, 3.35, gap - 0.16, 0.22, GOLD)
    shape(s, MSO_SHAPE.LEFT_ARROW, xs[1] + card_w + 0.08, 3.35, gap - 0.16, 0.22, GOLD)
    text(s, LEFT, 6.00, WIDTH, 0.7, [P("PNG encode and decode do not need the server. Analyze, and a capacity check, still call it.", 15, MUTED)])


def slide_encode(prs):
    s = add_slide(prs)
    chrome(s, 9, "08  /  ENCODE", "The encode ritual")
    steps = [
        ("01", "COVER", "Drop the picture that will carry the secret."),
        ("02", "PAYLOAD", "A typed message, a text file, or a smaller image."),
        ("03", "PASSWORD", "Optional. When it is set, it becomes the AES key."),
        ("04", "EMBED", "The container is measured first. Too big, and nothing is written."),
        ("05", "PNG", "The marked file downloads. The picture looks unchanged."),
    ]
    rect(s, 1.15, 2.15, 11.1, 0.018, GOLD_DIM)
    cols = slots(5, LEFT, WIDTH, 0.14)
    for (x, w), (num, title, body) in zip(cols, steps):
        bubble(s, x + (w - 0.58) / 2, 1.88, 0.58, num, size=12)
        rrect(s, x, 2.70, w, 2.55, CARD, HAIR)
        text(s, x + 0.14, 2.90, w - 0.28, 0.55, [P(title, 16, PAPER, SERIF, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER)
        text(s, x + 0.14, 3.55, w - 0.28, 1.5, [P(body, 13, MUTED, align=PP_ALIGN.CENTER, leading=1.05)], align=PP_ALIGN.CENTER)


def slide_container(prs):
    s = add_slide(prs)
    chrome(s, 10, "09  /  CONTAINER", "Inside the container")
    steps = [
        ("01", "RAW", "The secret, as typed text or as a file."),
        ("02", "SHA-256", "A hash of those original bytes. Decode has to match it."),
        ("03", "REED-SOLOMON", "RS(255,223). 32 parity bytes in each block."),
        ("04", "HEADER", "Fifty fixed bytes, then the filename and the MIME type."),
        ("05", "AES-256-GCM", "A password wraps the header and the body together."),
        ("06", "CRC FRAME", "Fourteen readable bytes, so the reader knows the length."),
    ]
    gap_x, gap_y = 0.18, 0.18
    card_w = (WIDTH - 2 * gap_x) / 3
    card_h = 2.20
    for i, (num, title, body) in enumerate(steps):
        col, row = i % 3, i // 3
        x = LEFT + col * (card_w + gap_x)
        y = 1.40 + row * (card_h + gap_y + 0.28)
        rrect(s, x, y, card_w, card_h, CARD, HAIR)
        bubble(s, x + 0.18, y + 0.22, 0.42, num, size=11)
        text(s, x + 0.72, y + 0.26, card_w - 0.9, 0.38, [P(title, 16, PAPER, SERIF)], anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 0.2, y + 0.85, card_w - 0.4, 1.15, [P(body, 14, MUTED, leading=1.05)])
        if col < 2:
            shape(s, MSO_SHAPE.RIGHT_ARROW, x + card_w + 0.02, y + card_h / 2 - 0.08, gap_x - 0.02, 0.16, GOLD)
    text(s, LEFT, 6.45, WIDTH, 0.45, [P("Decode walks this list from the end, back to the start.", 15, DIM, SERIF, italic=True)])


def slide_header(prs):
    s = add_slide(prs)
    chrome(s, 11, "10  /  HEADER", "The 50-byte header")
    segments = [
        (4, "HSTG", CRIMSON, True),
        (1, "", GOLD, False),
        (1, "", GOLD_DIM, False),
        (1, "", RGBColor(0xC4, 0x84, 0x3C), False),
        (1, "", GOLD_DIM, False),
        (1, "", RGBColor(0x8C, 0x5A, 0x28), False),
        (1, "", CRIMSON_DEEP, False),
        (4, "SIZE", CRIMSON, True),
        (2, "", RGBColor(0x6E, 0x38, 0x44), False),
        (2, "", RGBColor(0x8A, 0x48, 0x52), False),
        (32, "SHA-256", GOLD, True),
    ]
    x = LEFT
    bar_y, bar_h = 1.42, 0.62
    for n, label, color, show in segments:
        w = WIDTH * n / 50
        rect(s, x, bar_y, w - 0.015, bar_h, color)
        if show:
            text(s, x, bar_y, w - 0.02, bar_h, [P(label, 12, INK, MONO, bold=True, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
        x += w
    text(s, LEFT, 2.12, WIDTH, 0.26, [P("EACH STRIPE IS A FIELD. THE HASH IS MOST OF THE HEAD.", 12, DIM, MONO)])

    rows = [
        (CRIMSON, "MAGIC", "4", "The letters HSTG"),
        (GOLD, "VERSION", "1", "Always 2"),
        (GOLD_DIM, "FLAGS", "1", "Encrypted, and the error-correcting code"),
        (RGBColor(0xC4, 0x84, 0x3C), "PAYLOAD", "1", "Text, text file, or image"),
        (GOLD_DIM, "ECC", "1", "None, or RS(255,223)"),
        (RGBColor(0x8C, 0x5A, 0x28), "PRESET", "1", "Lossless"),
        (CRIMSON_DEEP, "RESERVED", "1", "Held at zero"),
        (CRIMSON, "SIZE", "4", "Original length, in bytes"),
        (RGBColor(0x6E, 0x38, 0x44), "NAME LEN", "2", "Filename, in bytes"),
        (RGBColor(0x8A, 0x48, 0x52), "MIME LEN", "2", "MIME type, in bytes"),
        (GOLD, "SHA-256", "32", "Hash of the original secret"),
        (RGBColor(0xC4, 0xB4, 0xA4), "AFTER 50", "var", "Filename, then MIME, as UTF-8"),
    ]
    for i, (color, name, n, meaning) in enumerate(rows):
        col = i // 6
        row = i % 6
        x = LEFT + col * 6.15
        y = 2.52 + row * 0.62
        rect(s, x, y + 0.06, 0.22, 0.22, color)
        text(s, x + 0.36, y, 1.7, 0.36, [P(name, 13, PAPER, MONO)], anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 2.1, y, 0.7, 0.36, [P(n, 13, GOLD, MONO)], anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 2.8, y, 3.1, 0.36, [P(meaning, 13, MUTED)], anchor=MSO_ANCHOR.MIDDLE)


def slide_lock(prs):
    s = add_slide(prs)
    chrome(s, 12, "11  /  CRYPTO", "The lock")
    rrect(s, LEFT, 1.42, 6.35, 5.35, CARD, HAIR)
    text(s, 0.80, 1.60, 5.8, 0.26, [P("FROM A PASSWORD TO A KEY", 12, GOLD, MONO)])
    steps = [
        ("01", "PASSWORD", "The phrase you choose. It is optional."),
        ("02", "SALT", "16 random bytes, new every time."),
        ("03", "PBKDF2", "HMAC-SHA256, 100,000 rounds."),
        ("04", "KEY", "32 bytes. That is AES-256."),
        ("05", "GCM", "A 12-byte nonce, and a 16-byte tag."),
    ]
    for i, (num, title, body) in enumerate(steps):
        y = 2.05 + i * 0.88
        bubble(s, 0.82, y, 0.42, num, size=10)
        if i < len(steps) - 1:
            rect(s, 1.00, y + 0.42, 0.025, 0.46, CRIMSON_DEEP)
        text(s, 1.42, y - 0.02, 5.1, 0.28, [P(title, 15, PAPER, SERIF)])
        text(s, 1.42, y + 0.30, 5.1, 0.36, [P(body, 13, MUTED)])

    rrect(s, 7.10, 1.42, 5.68, 5.35, CARD, HAIR)
    text(s, 7.34, 1.60, 5.2, 0.26, [P("ON THE WIRE", 12, GOLD, MONO)])
    blobs = [
        ("SALT", "16 bytes", "Random. Stored with the ciphertext."),
        ("NONCE", "12 bytes", "The GCM nonce for this message."),
        ("CIPHERTEXT", "variable", "Header and body, encrypted together."),
        ("TAG", "16 bytes", "Checked before any plaintext returns."),
    ]
    for i, (name, size, body) in enumerate(blobs):
        y = 2.10 + i * 0.85
        rrect(s, 7.34, y, 5.2, 0.74, RAISED, HAIR, radius=0.1)
        rect(s, 7.34, y, 0.08, 0.74, GOLD if name != "CIPHERTEXT" else CRIMSON)
        text(s, 7.58, y + 0.08, 2.3, 0.28, [P(name, 13, PAPER, MONO)])
        text(s, 9.9, y + 0.08, 2.4, 0.28, [P(size, 13, GOLD, MONO, align=PP_ALIGN.RIGHT)], align=PP_ALIGN.RIGHT)
        text(s, 7.58, y + 0.38, 4.7, 0.28, [P(body, 12, MUTED)])
    text(s, 7.34, 5.55, 5.2, 0.95, [P("A wrong password fails the tag. Nothing partial comes back.", 14, PAPER, SERIF, italic=True)])


def slide_bits(prs):
    s = add_slide(prs)
    chrome(s, 13, "12  /  EMBED", "Where the bits sit")
    text(s, LEFT, 1.40, 8, 0.26, [P("SPATIAL LSB  /  ONE BIT PER CHANNEL  /  SAVED AS PNG", 12, GOLD, MONO)])

    def pixel_strip(x, y, label, hot_indexes, caption):
        text(s, x, y, 4.5, 0.24, [P(label, 12, DIM, MONO)])
        for i in range(10):
            color = CRIMSON if i in hot_indexes else RGBColor(0x2A, 0x18, 0x1C)
            rect(s, x + i * 0.58, y + 0.36, 0.5, 0.5, color, HAIR, 0.75)
        text(s, x, y + 0.98, 6.4, 0.28, [P(caption, 12, MUTED)])

    pixel_strip(LEFT, 1.85, "COVER", set(), "Ten pixels, before a single bit is touched.")
    pixel_strip(LEFT, 3.35, "AFTER THE EMBED", {2, 5, 8}, "Crimson marks a last bit that changed.")

    rrect(s, 7.55, 1.85, 5.23, 2.55, CARD, HAIR)
    text(s, 7.78, 2.05, 4.8, 0.24, [P("WHY PNG", 12, GOLD, MONO)])
    points = [
        "PNG keeps the bits exact.",
        "A direct copy still extracts.",
        "The picture on screen does not change.",
    ]
    for i, line in enumerate(points):
        y = 2.50 + i * 0.52
        oval(s, 7.82, y + 0.06, 0.14, 0.14, GOLD)
        text(s, 8.12, y, 4.4, 0.4, [P(line, 15, PAPER)])

    rrect(s, LEFT, 5.05, WIDTH, 1.85, RAISED, HAIR)
    rect(s, LEFT, 5.05, 0.08, 1.85, GOLD)
    text(s, 0.85, 5.22, 11.6, 0.3, [P("LOSSLESS, END TO END", 12, GOLD, MONO)])
    text(s, 0.85, 5.58, 11.6, 1.05, [P("Any cover is drawn out to colour samples, then saved as PNG. A direct copy of that PNG still extracts. The picture on screen does not announce the secret.", 16, PAPER, leading=1.05)])


def slide_library(prs):
    s = add_slide(prs)
    chrome(s, 14, "13  /  LIBRARY", "Beside the live page")
    columns = [
        ("AUDIO", [
            ("PCM LSB", "Last bits of 16-bit samples. The password picks the order."),
            ("FREQUENCY", "The same parity idea, on magnitudes in a quiet band."),
            ("WAV", "A lossless sound file, when the bits must stay exact."),
        ]),
        ("LINKS", [
            ("QUERY ORDER", "N parameters can be arranged in N! ways."),
            ("ZERO-WIDTH", "Invisible Unicode characters between the visible ones."),
            ("STILL A LINK", "The string still reads as a normal URL."),
        ]),
        ("PICTURE", [
            ("ONE BIT", "The live path. One least bit per colour sample."),
            ("PNG", "The file that leaves is lossless."),
            ("TEXTURE", "A lab writer prefers busy parts of the picture."),
        ]),
    ]
    cols = slots(3, LEFT, WIDTH, 0.18)
    for (x, w), (title, items) in zip(cols, columns):
        rrect(s, x, 1.42, w, 4.35, CARD, HAIR)
        chip(s, x + 0.22, 1.62, 1.85, 0.32, "LIBRARY  /  CLI", fill=RAISED, fg=GOLD)
        text(s, x + 0.22, 2.10, w - 0.44, 0.4, [P(title, 18, PAPER, SERIF)])
        for i, (name, body) in enumerate(items):
            y = 2.70 + i * 0.95
            text(s, x + 0.22, y, w - 0.44, 0.26, [P(name, 13, GOLD, MONO)])
            text(s, x + 0.22, y + 0.28, w - 0.44, 0.55, [P(body, 13, MUTED, leading=1.0)])
    rrect(s, LEFT, 5.95, WIDTH, 0.98, RAISED, HAIR)
    text(s, 0.80, 6.10, 11.7, 0.7, [
        P("NOT THE BUTTON ON THE LIVE PAGE", 12, GOLD, MONO),
        P("Same password, same AES-256-GCM, same short frame. The picture a person downloads is still the lossless PNG.", 14, PAPER, before=3),
    ])


def slide_decode(prs):
    s = add_slide(prs)
    chrome(s, 15, "14  /  DECODE", "Getting it back")
    steps = [
        ("01", "READ BITS", "The PNG yields the colour samples, and the last bits."),
        ("02", "DECRYPT", "AES-GCM checks the tag. A wrong password stops here."),
        ("03", "READ HEADER", "Flags, type, lengths, and the stored hash."),
        ("04", "CORRECT", "Reed-Solomon rebuilds a block when the flag says it is there."),
        ("05", "VERIFY", "The length and the SHA-256 have to match the original secret."),
        ("06", "RETURN", "Text, a file, or an image comes back."),
    ]
    for i, (num, title, body) in enumerate(steps):
        y = 1.40 + i * 0.88
        bubble(s, LEFT, y, 0.46, num, size=11)
        if i < len(steps) - 1:
            rect(s, LEFT + 0.21, y + 0.46, 0.025, 0.42, CRIMSON_DEEP)
        text(s, 1.20, y - 0.02, 2.3, 0.42, [P(title, 16, PAPER, SERIF)], anchor=MSO_ANCHOR.MIDDLE)
        text(s, 3.55, y, 4.3, 0.7, [P(body, 13, MUTED)])

    rrect(s, 8.15, 1.42, 4.63, 5.28, CARD, HAIR)
    text(s, 8.40, 1.64, 4.2, 0.26, [P("THE REVEAL STOPS", 12, GOLD, MONO)])
    stops = [
        ("WRONG KEY", "The tag fails. No partial secret."),
        ("SHORT FILE", "The header or the body is cut off."),
        ("TOO MUCH DAMAGE", "Reed-Solomon cannot rebuild the block."),
    ]
    for i, (title, body) in enumerate(stops):
        y = 2.20 + i * 1.35
        rect(s, 8.40, y, 0.35, 0.06, CRIMSON)
        text(s, 8.40, y + 0.2, 4.1, 0.35, [P(title, 16, PAPER, SERIF)])
        text(s, 8.40, y + 0.58, 4.1, 0.55, [P(body, 14, MUTED)])


def slide_analyze(prs):
    s = add_slide(prs)
    chrome(s, 16, "15  /  ANALYZE", "Analyze")
    columns = [
        ("LOSSLESS IMAGE", "Decoded RGB", [
            "Chi-square",
            "Sample pairs",
            "RS analysis",
            "Primary sets",
            "Sequential Weighted Stego",
            "Unencrypted HSTG v1 header",
        ], "The spatial suite. Run on the pixels."),
        ("THE CALL", "One word back", [
            "lsb_suspected",
            "stego_suspected",
            "inconclusive",
            "likely_clean",
        ], "A quiet call lists what was not tested. It is not a proof the file is empty."),
        ("TEXT", "A pasted string", [
            "Zero-width character count",
            "The mark a link hider leaves",
        ], "Four invisible Unicode characters are enough to carry a pattern."),
    ]
    cols = slots(3, LEFT, WIDTH, 0.18)
    for (x, w), (title, sub, items, note) in zip(cols, columns):
        rrect(s, x, 1.42, w, 4.35, CARD, HAIR)
        text(s, x + 0.22, 1.60, w - 0.44, 0.34, [P(title, 16, PAPER, SERIF)])
        text(s, x + 0.22, 2.00, w - 0.44, 0.28, [P(sub, 12, GOLD, MONO)])
        for i, item in enumerate(items):
            y = 2.50 + i * 0.42
            rect(s, x + 0.24, y + 0.06, 0.12, 0.12, CRIMSON if i == len(items) - 1 else GOLD)
            text(s, x + 0.48, y, w - 0.7, 0.36, [P(item, 13, PAPER)])
        text(s, x + 0.22, 2.55 + len(items) * 0.42, w - 0.44, 1.15, [P(note, 13, MUTED, leading=1.02)])


def slide_verdict(prs):
    s = add_slide(prs)
    chrome(s, 17, "16  /  VERDICT", "How a verdict is reached")
    rules = [
        ("VOTES ALONE", [
            "The unencrypted HSTG v1 header.",
            "Sequential Weighted Stego.",
            "Either one can accuse.",
        ]),
        ("VOTE TOGETHER", [
            "Sample pairs and RS analysis.",
            "Only as a pair.",
            "Both rates must reach at least 0.15.",
        ]),
        ("SHOWN, NO VOTE", [
            "Chi-square.",
            "Primary sets.",
            "They stay on the report. They do not accuse.",
        ]),
    ]
    cols = slots(3, LEFT, WIDTH, 0.16)
    for (x, w), (title, lines) in zip(cols, rules):
        rrect(s, x, 1.40, w, 2.55, CARD, HAIR)
        text(s, x + 0.2, 1.56, w - 0.4, 0.3, [P(title, 13, GOLD, MONO)])
        for i, line in enumerate(lines):
            text(s, x + 0.2, 2.05 + i * 0.52, w - 0.4, 0.48, [P(line, 14, PAPER if i < 2 else MUTED)])

    text(s, LEFT, 4.12, WIDTH, 0.26, [P("FOUR POSSIBLE CALLS", 12, GOLD, MONO)])
    outcomes = [
        ("lsb_suspected", "Spatial LSB"),
        ("stego_suspected", "Some other mode"),
        ("inconclusive", "A clean call is blocked"),
        ("likely_clean", "Voters stayed quiet"),
    ]
    cols = slots(4, LEFT, WIDTH, 0.14)
    for (x, w), (name, meaning) in zip(cols, outcomes):
        rrect(s, x, 4.46, w, 1.05, RAISED, HAIR, radius=0.1)
        text(s, x + 0.12, 4.56, w - 0.24, 0.4, [P(name, 12, GOLD, MONO, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER)
        text(s, x + 0.12, 4.98, w - 0.24, 0.4, [P(meaning, 13, PAPER, align=PP_ALIGN.CENTER)], align=PP_ALIGN.CENTER)

    rrect(s, LEFT, 5.70, WIDTH, 1.20, CARD, HAIR)
    text(s, 0.78, 5.86, 11.7, 0.28, [P("LISTED, AND NEVER FILED AS CLEAN", 12, GOLD, MONO)])
    text(s, 0.78, 6.20, 11.7, 0.5, [P("A writer that hides in the busy parts of a picture stays on the not-tested list.", 15, PAPER)])


def slide_privacy(prs):
    s = add_slide(prs)
    chrome(s, 18, "17  /  PRIVACY", "Nothing leaves the device")
    rrect(s, LEFT, 1.42, WIDTH, 4.15, CARD, HAIR, radius=0.06)
    text(s, 0.85, 1.62, 4.0, 0.26, [P("THIS DEVICE", 12, GOLD, MONO)])
    chip(s, 9.55, 1.62, 2.55, 0.34, "LOCAL  /  PRIVATE")

    loop = [
        ("ENCODE", "The PNG is built in the browser."),
        ("STAYS", "No account. No upload required."),
        ("DECODE", "The same browser can open it."),
    ]
    cols = slots(3, 0.85, 11.6, 0.2)
    for (x, w), (title, body) in zip(cols, loop):
        rrect(s, x, 2.25, w, 1.7, RAISED, HAIR, radius=0.1)
        text(s, x + 0.2, 2.42, w - 0.4, 0.35, [P(title, 16, PAPER, SERIF)])
        text(s, x + 0.2, 2.90, w - 0.4, 0.75, [P(body, 14, MUTED)])
    # return path
    rect(s, 1.3, 4.20, 10.7, 0.02, GOLD)
    shape(s, MSO_SHAPE.LEFT_ARROW, 1.05, 4.12, 0.28, 0.18, GOLD)
    text(s, 0.85, 4.45, 11.6, 0.7, [P("Offline, the browser path still encodes and decodes a PNG. The loop closes on the machine in front of you.", 15, PAPER)])

    rrect(s, LEFT, 5.75, WIDTH, 1.15, RAISED, HAIR)
    rect(s, LEFT, 5.75, 0.08, 1.15, GOLD)
    text(s, 0.85, 5.92, 11.6, 0.28, [P("THE PATH THAT STILL CALLS THE SERVER", 12, GOLD, MONO)])
    text(s, 0.85, 6.26, 11.6, 0.45, [P("Analyze, and a capacity check against the service. The PNG itself can be built on the device.", 15, PAPER)])


def slide_proof(prs):
    s = add_slide(prs)
    chrome(s, 19, "18  /  PROOF", "How it is checked")
    rrect(s, LEFT, 1.42, 4.35, 3.35, CARD, HAIR)
    text(s, 0.78, 1.60, 3.9, 0.26, [P("PYTEST", 12, GOLD, MONO)])
    text(s, 0.78, 2.00, 3.9, 0.5, [P("The library’s own checks", 18, PAPER, SERIF)])
    text(s, 0.78, 2.65, 3.9, 1.8, [P("Container, image engines, capacity, the API, and the detectors. A broken round trip fails here.", 15, MUTED, leading=1.05)])

    rrect(s, 5.10, 1.42, 7.68, 3.35, CARD, HAIR)
    text(s, 5.34, 1.60, 7.2, 0.26, [P("OFFLINE EVALUATION", 12, GOLD, MONO)])
    scripts = [
        "evaluation/generate_lsb_pairs.py",
        "evaluation/benchmark_sequential_ws.py",
        "pytest  ·  container, image, detectors",
        "playwright  ·  the PNG stays lossless",
    ]
    for i, name in enumerate(scripts):
        y = 2.10 + i * 0.58
        rect(s, 5.38, y + 0.08, 0.12, 0.12, GOLD)
        text(s, 5.64, y, 6.8, 0.4, [P(name, 15, PAPER, MONO)])

    metrics = [
        ("PSNR", "Peak signal, cover against stego"),
        ("SSIM", "Structure, cover against stego"),
        ("BER", "Bit errors after an extract"),
        ("SNR", "The sound path’s noise measure"),
    ]
    cols = slots(4, LEFT, WIDTH, 0.16)
    for (x, w), (name, body) in zip(cols, metrics):
        rrect(s, x, 4.95, w, 1.75, RAISED, HAIR)
        text(s, x + 0.18, 5.12, w - 0.36, 0.4, [P(name, 18, GOLD, SERIF)])
        text(s, x + 0.18, 5.58, w - 0.36, 0.85, [P(body, 13, MUTED, leading=1.02)])


def slide_close(prs):
    s = add_slide(prs)
    chrome(
        s, 20, "19  /  LIMITS", "What it will not promise",
        footer_left=f"Major Project Guide   ·   {GUIDE}",
    )
    limits = [
        ("01", "KEEP THE PNG", "The hidden bits live in the samples. Hand on the PNG that the pipeline wrote."),
        ("02", "A REAL PASSWORD", "A blank field still seals the outer frame. A chosen password hides the container."),
        ("03", "SHORT MESSAGES", "A short secret can miss Weighted Stego. The HSTG header can still show it is there."),
        ("04", "A QUIET VERDICT", "likely_clean means the tests that vote did not accuse the file. It is not a proof of innocence."),
    ]
    cols = slots(2, LEFT, WIDTH, 0.18)
    for i, (num, title, body) in enumerate(limits):
        x, w = cols[i % 2]
        y = 1.40 + (i // 2) * 1.72
        rrect(s, x, y, w, 1.58, CARD, HAIR)
        text(s, x + 0.22, y + 0.18, 0.55, 0.3, [P(num, 13, CRIMSON, MONO)])
        text(s, x + 0.85, y + 0.16, w - 1.1, 0.34, [P(title, 16, PAPER, SERIF)])
        text(s, x + 0.22, y + 0.62, w - 0.44, 0.8, [P(body, 14, MUTED, leading=1.02)])

    rrect(s, LEFT, 4.95, WIDTH, 1.95, RAISED, HAIR, radius=0.06)
    orbit(s, 0.85, 5.55, 0.7)
    text(s, 1.85, 5.25, 10.5, 0.7, [P("What will you leave unseen?", 32, PAPER, SERIF, italic=True)])
    text(s, 1.85, 6.05, 10.5, 0.45, [P("quiet tools for loud times", 16, GOLD, SERIF, italic=True)])


def build():
    prs = Presentation()
    prs.slide_width = Inches(SW)
    prs.slide_height = Inches(SH)
    prs.core_properties.title = "Harpocrates"
    prs.core_properties.subject = "The Art of Concealed Communication"
    prs.core_properties.category = "Major project"
    prs.core_properties.author = ""
    # Blank layout is index 6 on the default template.
    if len(prs.slide_layouts) < 7:
        raise RuntimeError("Expected the default template’s blank layout at index 6")

    slide_title(prs)
    slide_map(prs)
    slide_conceal(prs)
    slide_two_secrets(prs)
    slide_pixel(prs)
    slide_payloads(prs)
    slide_instrument(prs)
    slide_system(prs)
    slide_encode(prs)
    slide_container(prs)
    slide_header(prs)
    slide_lock(prs)
    slide_bits(prs)
    slide_library(prs)
    slide_decode(prs)
    slide_analyze(prs)
    slide_verdict(prs)
    slide_privacy(prs)
    slide_proof(prs)
    slide_close(prs)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    return OUT


def _slide_text(slide):
    parts = []
    for shp in slide.shapes:
        if shp.has_text_frame:
            parts.append(shp.text_frame.text)
    return "\n".join(parts)


def audit(path: Path):
    prs = Presentation(str(path))
    slides = list(prs.slides)
    if len(slides) != TOTAL:
        raise SystemExit(f"expected {TOTAL} slides, found {len(slides)}")
    blob = "\n".join(_slide_text(s) for s in slides)
    title = _slide_text(slides[0])
    problems = []
    if title.count(GUIDE) < 1:
        problems.append("guide name missing on the title slide")
    if blob.count(GUIDE) < 2:
        problems.append("guide name should appear on the title and the close")
    for token in ("HARPOCRATES", "The Art of Concealed Communication", "CREATED BY", "quiet tools for loud times"):
        if token not in title:
            problems.append(f"title slide missing {token!r}")
    for n in ("01", "02", "03", "04"):
        if n not in title:
            problems.append(f"creator slot {n} missing")
    for banned in ("Your Name", "Student Name", "John Doe", "Jane Doe", "Creator One", "Lorem", "accuracy"):
        if banned.lower() in blob.lower():
            problems.append(f"unwanted text {banned!r}")
    if re.search(r"\d+(?:\.\d+)?\s*%", blob):
        problems.append("a percentage slipped in")
    if re.search(r"\b\d+(?:\.\d+)?\s*dB\b", blob, re.I):
        problems.append("a decibel figure slipped in")
    if re.search(r"PSNR[^\n]{0,16}\d", blob):
        problems.append("PSNR is paired with a number")
    if re.search(r"SSIM[^\n]{0,16}\d", blob):
        problems.append("SSIM is paired with a number")
    required = [
        "The path through the work",
        "Conceal what matters",
        "Two different secrets",
        "Everywhere and nowhere",
        "What can travel inside",
        "The instrument",
        "How the system is split",
        "The encode ritual",
        "Inside the container",
        "The 50-byte header",
        "The lock",
        "Where the bits sit",
        "Beside the live page",
        "Getting it back",
        "How a verdict is reached",
        "Nothing leaves the device",
        "How it is checked",
        "What it will not promise",
        "What will you leave unseen?",
        "lsb_suspected",
        "likely_clean",
        "RS(255,223)",
        "100,000",
        "PBKDF2",
        "LOCAL  /  PRIVATE",
        "generate_lsb_pairs.py",
        "benchmark_sequential_ws.py",
        "playwright",
        "LOSSLESS PNG",
        "Weighted Stego",
        "HSTG",
        "0.15",
    ]
    for token in required:
        if token not in blob:
            problems.append(f"missing {token!r}")
    # The four creator slots are indexes plus rules, not filled-in names.
    if "CREATED BY" not in title:
        problems.append("created-by label missing")
    if problems:
        raise SystemExit("audit failed:\n- " + "\n- ".join(problems))
    print(f"wrote {path} ({len(slides)} slides)")


if __name__ == "__main__":
    audit(build())
    sys.exit(0)
