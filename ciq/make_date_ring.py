"""Generate the date-ring resources: the weekday and month set one letter per segment of the date
dial's outer ring, rotated to the ring (user-approved: artwork/date_ring/_compare.png, the 54 px
ring version).

The device cannot rotate text (drawText has no angle; drawRadialText needs vector fonts, which
this watch is not confirmed to have), so every word is PRE-RENDERED here:

    resources/drawables/ring/wd1..wd7.png   SUN..SAT  (Gregorian day_of_week 1 = Sunday)
    resources/drawables/ring/mo1..mo12.png  JAN..DEC
    resources/drawables/ring/ring.xml       their <bitmap> declarations
    source/DateRing.mc                      generated: patch offsets + resource-id lookups

Each word is an OPAQUE patch: a crop of the shipping background (already AMOLED-corrected) with
the rotated letters blended in, so it needs no bitmap alpha and is pixel-identical to the face
around it. All patches in a group share one rectangle (the union of every word's ink), so the
view blits them at one constant offset. They compile 16-bit (automaticPalette="false") like the
background, so no palette edge can show.

Geometry - measured on the source art and mapped through the bottom band (see the constants):
dial centre (810, 658) src -> (288.1, 283.9); letters on r 104 src (the ring band 87..121) ->
44.7 px; the 12 hand-drawn dividers read off a polar unwrap at 25, 58, 90, 122, 152.5, 179,
205, 241, 270, 299, 331, 357 deg (0 = 3 o'clock, clockwise). Dividers fall exactly on 12 and
6 o'clock, and the segments right of them run off the screen, so both words lean left, mirrored:
weekday in the segments centred 223 / 255.5 / 284.5 (tops out, read clockwise), month in
137 / 106 / 74 (tops in, read left to right like a coin's lower legend).

Usage:  python make_date_ring.py      (after prepare_resources.py, which writes the background)
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
BG = os.path.join(HERE, "resources", "drawables", "background.png")
RING = os.path.join(HERE, "resources", "drawables", "ring")
GEN_MC = os.path.join(HERE, "source", "DateRing.mc")

import prepare_artwork  # noqa: E402  (geometry follows the layout's scales)

_G = prepare_artwork.geometry()
CX, CY = _G["DATE_CENTRE"]
R_TEXT = _G["RING_R"]
TOP_SEGS = [223.0, 255.5, 284.5]      # weekday, left -> right
BOT_SEGS = [137.0, 106.0, 74.0]       # month, left -> right
CAP_PX = round(_G["RING_CAP"])        # cap height; ~11 px at layout C (band ~15 px deep)
# Bold by STROKE, not by bolting on another Windows face (Georgia Bold would add to the licensing
# debt L56 already flags): the glyph is drawn at SS x with an outline, so 0.8 px at the final size.
# At a 10 px cap that takes Georgia's ~1.2 px stems to ~2 px, which is what makes WED / SEP read
# from the wrist (user request).
BOLD_PX = 0.8
GEORGIA = r"C:\Windows\Fonts\georgia.ttf"
INK_DIM = (0xFF, 0xD8, 0xA0)           # the view's INK_DIM, as the labels used before
SS = 6                                 # supersampling for clean rotation

# Three-letter words, uppercase, no dots - the ring has three segments per word and a dot costs a whole
# segment. One entry per language this face can wear; `eng` is the fallback. The date ring is artwork, so a
# language costs 19 opaque patches (~3 KB each at 16-bit) rather than a font.
WORDS = {
    "eng": (["SUN", "MON", "TUE", "WED", "THU", "FRI", "SAT"],
            ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]),
    "deu": (["SON", "MON", "DIE", "MIT", "DON", "FRE", "SAM"],
            ["JAN", "FEB", "MÄR", "APR", "MAI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEZ"]),
    "fre": (["DIM", "LUN", "MAR", "MER", "JEU", "VEN", "SAM"],
            ["JAN", "FEV", "MAR", "AVR", "MAI", "JUI", "JUL", "AOU", "SEP", "OCT", "NOV", "DEC"]),
    "spa": (["DOM", "LUN", "MAR", "MIE", "JUE", "VIE", "SAB"],
            ["ENE", "FEB", "MAR", "ABR", "MAY", "JUN", "JUL", "AGO", "SEP", "OCT", "NOV", "DIC"]),
    "ita": (["DOM", "LUN", "MAR", "MER", "GIO", "VEN", "SAB"],
            ["GEN", "FEB", "MAR", "APR", "MAG", "GIU", "LUG", "AGO", "SET", "OTT", "NOV", "DIC"]),
    "dut": (["ZON", "MAA", "DIN", "WOE", "DON", "VRI", "ZAT"],
            ["JAN", "FEB", "MRT", "APR", "MEI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEC"]),
    "swe": (["SON", "MÅN", "TIS", "ONS", "TOR", "FRE", "LÖR"],
            ["JAN", "FEB", "MAR", "APR", "MAJ", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEC"]),
    "dan": (["SØN", "MAN", "TIR", "ONS", "TOR", "FRE", "LØR"],
            ["JAN", "FEB", "MAR", "APR", "MAJ", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEC"]),
}


def letter(ch, cap_px=CAP_PX):
    """A glyph mask whose cap height is cap_px, rendered at SS x, bolded by BOLD_PX, tight-cropped."""
    f = ImageFont.truetype(GEORGIA, int(cap_px * SS / 0.70))   # Georgia cap height ~0.70 em
    c = Image.new("L", (cap_px * SS * 3, cap_px * SS * 3), 0)
    stroke = max(1, round(BOLD_PX * SS))
    ImageDraw.Draw(c).text((cap_px * SS, cap_px * SS * 2), ch, font=f, fill=255, anchor="ls",
                           stroke_width=stroke, stroke_fill=255)
    return c.crop(c.getbbox())


def letter_mask(ch, theta_deg, outward, size, cap_px=CAP_PX):
    """Full-screen coverage mask of `ch` on the ring at theta, its top pointing out (or in)."""
    t = math.radians(theta_deg)
    x, y = CX + R_TEXT * math.cos(t), CY + R_TEXT * math.sin(t)
    up = (math.cos(t), math.sin(t)) if outward else (-math.cos(t), -math.sin(t))
    cw = math.degrees(math.atan2(up[0], -up[1]))            # clockwise rotation from upright
    g = letter(ch, cap_px).rotate(-cw, resample=Image.BICUBIC, expand=True)   # PIL: CCW
    g = g.resize((max(1, round(g.width / SS)), max(1, round(g.height / SS))), Image.LANCZOS)
    m = Image.new("L", size, 0)
    m.paste(g, (round(x - g.width / 2), round(y - g.height / 2)))
    return m


def word_mask(word, segs, outward, size):
    acc = np.zeros((size[1], size[0]), np.float32)
    for ch, th in zip(word, segs):
        acc = np.maximum(acc, np.asarray(letter_mask(ch, th, outward, size), np.float32))
    return Image.fromarray(acc.astype(np.uint8), "L")


def union_box(masks, pad=1):
    boxes = [m.getbbox() for m in masks]
    x0 = min(b[0] for b in boxes) - pad
    y0 = min(b[1] for b in boxes) - pad
    x1 = max(b[2] for b in boxes) + pad
    y1 = max(b[3] for b in boxes) + pad
    return x0, y0, x1, y1


def patches(bg, words, segs, outward, prefix, first_index, outdir, box=None):
    masks = [word_mask(w, segs, outward, bg.size) for w in words]
    if box is None:
        box = union_box(masks)
    ink = Image.new("RGB", bg.size, INK_DIM)
    names = []
    for i, m in enumerate(masks):
        frame = Image.composite(ink, bg, m)
        name = f"{prefix}{first_index + i}"
        frame.crop(box).save(os.path.join(outdir, name + ".png"), optimize=True)
        names.append(name)
    return box, names, masks


if __name__ == "__main__":
    os.makedirs(RING, exist_ok=True)
    bg = Image.open(BG).convert("RGB")
    boxes = {}
    per_lang = {}
    xml_lines = ["<resources>", "  <drawables>",
                 "    <!-- generated by ciq/make_date_ring.py: opaque date-ring patches, 16-bit like",
                 "         the background so no palette edge shows (see that script) -->"]
    # One crop rectangle for EVERY language: the words differ by a pixel here and there, and a set generated
    # against its own box would sit 1 px off the dial when the language changes.
    top_box = union_box([m for _c, (w, _mo) in WORDS.items()
                         for m in [word_mask(x, TOP_SEGS, True, bg.size) for x in w]])
    bot_box = union_box([m for _c, (_w, mo) in WORDS.items()
                         for m in [word_mask(x, BOT_SEGS, False, bg.size) for x in mo]])
    for code, (weekdays, months) in WORDS.items():
        outdir = os.path.join(RING, code)
        os.makedirs(outdir, exist_ok=True)
        _tb, wd, _m1 = patches(bg, weekdays, TOP_SEGS, True, "wd", 1, outdir, top_box)
        _bb, mo, _m2 = patches(bg, months, BOT_SEGS, False, "mo", 1, outdir, bot_box)
        boxes[code] = (top_box, bot_box)
        per_lang[code] = (wd, mo)
        for n in wd + mo:
            xml_lines.append('    <bitmap id="Ring_%s_%s" filename="%s/%s.png" automaticPalette="false" />'
                             % (code, n, code, n))
        print("%s  %d weekday + %d month patches in %dx%d / %dx%d"
              % (code, len(wd), len(mo), top_box[2] - top_box[0], top_box[3] - top_box[1],
                 bot_box[2] - bot_box[0], bot_box[3] - bot_box[1]))
    xml_lines += ["  </drawables>", "</resources>", ""]
    with open(os.path.join(RING, "ring.xml"), "w", newline="\n") as f:
        f.write("\n".join(xml_lines))

    def ids(names, code):
        return ",\n            ".join("Rez.Drawables.Ring_%s_%s" % (code, n) for n in names)

    top_box, bot_box = boxes["eng"]
    langs = "\n".join(
        '        "%s" => [\n            %s\n        ] as Array<ResourceId>,' % (c, ids(per_lang[c][0], c))
        for c in WORDS)
    months = "\n".join(
        '        "%s" => [\n            %s\n        ] as Array<ResourceId>,' % (c, ids(per_lang[c][1], c))
        for c in WORDS)
    with open(GEN_MC, "w", newline="\n") as f:
        f.write("""// GENERATED by ciq/make_date_ring.py - do not edit; re-run the script instead.
import Toybox.Lang;
import Toybox.System;

// Top-left of the weekday / month patches (each group shares one rectangle, so one offset blits them all).
const RING_TOP_X = %d;
const RING_TOP_Y = %d;
const RING_BOT_X = %d;
const RING_BOT_Y = %d;

// Fixture: force a language for a capture ("deu", "swe", ...); empty follows the watch.
const RING_LANG = "";

//! The language this watch is set to, or "eng". The ring is ARTWORK, so a language is a patch set.
function ringLang() as String {
    if (RING_LANG.length() != 0) { return RING_LANG; }
    var l = System.getDeviceSettings().systemLanguage;
    if (l == System.LANGUAGE_DEU) { return "deu"; }
    if (l == System.LANGUAGE_FRE) { return "fre"; }
    if (l == System.LANGUAGE_SPA) { return "spa"; }
    if (l == System.LANGUAGE_ITA) { return "ita"; }
    if (l == System.LANGUAGE_DUT) { return "dut"; }
    if (l == System.LANGUAGE_SWE) { return "swe"; }
    if (l == System.LANGUAGE_DAN) { return "dan"; }
    return "eng";
}

//! Resource id of the weekday patch for Gregorian day_of_week (1 = Sunday .. 7 = Saturday).
function ringWeekday(dow as Number, lang as String) as ResourceId {
    var sets = {
%s
    } as Dictionary;
    var ids = sets[lang];
    if (ids == null) { ids = sets["eng"]; }
    var arr = ids as Array<ResourceId>;
    return arr[(dow - 1) %% 7];
}

//! Resource id of the month patch for Gregorian month (1 = January .. 12 = December).
function ringMonth(month as Number, lang as String) as ResourceId {
    var sets = {
%s
    } as Dictionary;
    var ids = sets[lang];
    if (ids == null) { ids = sets["eng"]; }
    var arr = ids as Array<ResourceId>;
    return arr[(month - 1) %% 12];
}
""" % (top_box[0], top_box[1], bot_box[0], bot_box[1], langs, months))
    print("wrote %d languages, ring.xml, %s" % (len(WORDS), GEN_MC))
