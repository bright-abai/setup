"""
PDF with Edupage logins  ->  Excel (optional)  ->  PNG cards sorted into class folders.

Usage:
    python make_student_cards.py passwords.pdf
    python make_student_cards.py passwords.pdf --example login_example.jpeg --out student_cards_mobile

Requires: pip install pypdf pandas openpyxl pillow
"""

import argparse
import os
import re
import sys

import pandas as pd
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
NO_CLASS = "Без класса"

# ---------------------------------------------------------------- PDF parsing

DELIMITER_RE = re.compile(r"\.{10,}")
# Class codes like "1/12-А"; tolerant to spaces around / and -
CLASS_RE = re.compile(r"\d+\s*/\s*\d+\s*-\s*[^\W\d_]+")


def split_name_and_class(header):
    """'Айдин Абакиров 1/12-А' (optionally with '| ...') -> ('Айдин Абакиров', '1/12-А')."""
    class_name = ""
    m = CLASS_RE.search(header)
    if m:
        class_name = re.sub(r"\s+", "", m.group(0))
        header = header.replace(m.group(0), " ")

    name = re.sub(r"\s+", " ", header.split("|", 1)[0]).strip()

    # Fallback for other class formats ("5-А", "10Б"): last word with a digit,
    # either at the end of the name or after the '|'
    if not class_name:
        tokens = [t for t in re.split(r"[\s|]+", header) if t]
        digit_tokens = [t for t in tokens[1:] if any(ch.isdigit() for ch in t)]
        if digit_tokens:
            class_name = digit_tokens[-1]
            words = [w for w in name.split() if w != class_name]
            name = " ".join(words)
    return name, class_name


def parse_students(text):
    """Return a list of dicts: Student Name, Class, Login Name, Password."""
    students = []
    for block in DELIMITER_RE.split(text):
        if "Имя пользователя:" not in block or "Пароль:" not in block:
            continue

        lines = [ln.strip() for ln in block.splitlines() if ln.strip()]
        name, class_name = split_name_and_class(lines[0])

        user_m = re.search(r"Имя пользователя:\s*(\S+)", block)
        pass_m = re.search(r"Пароль:\s*(\S+)", block)
        username = user_m.group(1) if user_m else ""
        password = pass_m.group(1) if pass_m else ""

        if not name or not username or not password:
            print(f"⚠️ Skipped an incomplete block: {lines[0]!r}")
            continue

        students.append(
            {
                "Student Name": name,
                "Class": class_name,
                "Login Name": username,
                "Password": password,
            }
        )
    return students


def extract_students_from_pdf(pdf_path, excel_path=None):
    reader = PdfReader(pdf_path)
    full_text = "\n".join((page.extract_text() or "") for page in reader.pages)

    students = parse_students(full_text)
    if not students:
        sys.exit("❌ No students found in the PDF. Check the file or the parsing rules.")

    if excel_path:
        # dtype is str already, so passwords like "007" stay intact
        pd.DataFrame(students).to_excel(excel_path, index=False)
        print(f"📄 Exported {len(students)} students to '{excel_path}'")
    return students


# ------------------------------------------------------------------- Fonts

REGULAR_CANDIDATES = [
    os.path.join(SCRIPT_DIR, "JetBrainsMono-Regular.ttf"),
    "JetBrainsMono-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "C:/Windows/Fonts/consola.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/Library/Fonts/Arial.ttf",
]
BOLD_CANDIDATES = [
    os.path.join(SCRIPT_DIR, "JetBrainsMono-Bold.ttf"),
    "JetBrainsMono-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "C:/Windows/Fonts/consolab.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
    "/Library/Fonts/Arial Bold.ttf",
]


def first_existing(paths):
    return next((p for p in paths if os.path.exists(p)), None)


REGULAR_PATH = first_existing(REGULAR_CANDIDATES)
BOLD_PATH = first_existing(BOLD_CANDIDATES) or REGULAR_PATH


def get_font(size, bold=False):
    path = BOLD_PATH if bold else REGULAR_PATH
    if path:
        return ImageFont.truetype(path, size)
    return ImageFont.load_default(size=size)  # Pillow >= 10.1; may lack Cyrillic


def fit_font(draw, text, max_width, start_size, min_size=22, bold=False):
    """Shrink the font until the text fits the given width (long names / logins)."""
    size = start_size
    while size > min_size:
        font = get_font(size, bold)
        if draw.textlength(text, font=font) <= max_width:
            return font
        size -= 2
    return get_font(min_size, bold)


# ---------------------------------------------------------------- Helpers

def wrap_text(draw, text, font, max_width):
    """Word-wrap text by pixel width."""
    lines, line = [], ""
    for word in text.split():
        trial = f"{line} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width:
            line = trial
        else:
            lines.append(line)
            line = word
    lines.append(line)
    return "\n".join(lines)


def clean_for_path(text):
    """Make a string safe to use as a file or folder name."""
    text = str(text).replace("/", "_")
    return "".join(c for c in text if c.isalnum() or c in (" ", "_", "-")).strip(" .")


def prepare_example(example_path, target_w):
    """Scale the example screenshot and compute badge positions."""
    if not example_path or not os.path.exists(example_path):
        print(f"⚠️ Example image '{example_path}' not found. Cards will have no example.")
        return None, []

    src = Image.open(example_path).convert("RGB")
    scale = target_w / src.width
    img = src.resize((target_w, int(src.height * scale)), Image.LANCZOS)

    # Badge centres as fractions of the image size (works for any screenshot size
    # with the same layout: 3 fields, the third one is the short "bright" field).
    fractions = [(0.945, 0.13), (0.945, 0.37), (0.90, 0.62)]
    badges = [(int(fx * img.width), int(fy * img.height)) for fx, fy in fractions]
    return img, badges


# ------------------------------------------------------------------- Cards

def draw_card(student, example_img, badges, width=1000):
    bg, text_c, accent, badge_c = (255, 255, 255), (0, 0, 0), (70, 80, 95), (230, 140, 30)
    font_title = get_font(42, bold=True)
    font_body = get_font(32)
    font_label = get_font(30, bold=True)
    font_badge = get_font(30, bold=True)
    font_hint = get_font(28)
    hint_c = (190, 90, 0)
    max_w = width - 120

    # ---- Vertical layout: the card grows with the hint, nothing can overlap ----
    hint = (
        "Сначала введите логин и пароль: появится ошибка "
        "«аккаунт не найден» — это нормально. Затем впишите 3-е поле."
    )
    scratch = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    hint_text = wrap_text(scratch, hint, font_hint, max_w)
    hint_y = 1150
    hint_bottom = scratch.multiline_textbbox((60, hint_y), hint_text, font=font_hint, spacing=10)[3]
    label_y = hint_bottom + 40
    img_y = label_y + 55
    if example_img is not None:
        height = img_y + example_img.height + 60
    else:
        height = hint_bottom + 60

    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    draw.text((60, 70), "Уважаемый ученик/родитель!", font=fit_font(draw, "Уважаемый ученик/родитель!", max_w, 42, bold=True), fill=text_c)

    intro = (
        "Международная Школа «Брайт»\n"
        "создала для вас аккаунт в системе\n"
        "Edupage. Для входа скачайте\n"
        "мобильное приложение Edupage."
    )
    draw.text((60, 160), intro, font=font_body, fill=text_c, spacing=14)
    draw.line([(60, 390), (width - 60, 390)], fill=accent, width=3)

    fields = [
        (440, "Имя ученика:", student["Student Name"]),
        (580, "Логин:", student["Login Name"]),
        (720, "Пароль:", student["Password"]),
    ]
    for y, label, value in fields:
        draw.text((60, y), label, font=font_label, fill=accent)
        draw.text((60, y + 45), value, font=fit_font(draw, value, max_w, 38), fill=text_c)

    draw.line([(60, 860), (width - 60, 860)], fill=accent, width=3)

    draw.text((60, 900), "Как войти:", font=font_label, fill=accent)
    steps = (
        "В приложении заполните 3 поля:\n"
        "1. Логин\n"
        "2. Пароль\n"
        "3. bright (.edupage.org уже стоит)"
    )
    draw.text((60, 950), steps, font=font_body, fill=text_c, spacing=14)

    # Hint about the expected error
    draw.multiline_text((60, hint_y), hint_text, font=font_hint, fill=hint_c, spacing=10)

    if example_img is not None:
        img_x = 60
        draw.text((60, label_y), "Пример:", font=font_label, fill=accent)
        img.paste(example_img, (img_x, img_y))
        for i, (bx, by) in enumerate(badges, start=1):
            cx, cy = img_x + bx, img_y + by
            r = 20
            draw.ellipse([(cx - r, cy - r), (cx + r, cy + r)], fill=badge_c)
            draw.text((cx, cy), str(i), font=font_badge, fill=(255, 255, 255), anchor="mm")

    draw.rectangle([(25, 25), (width - 25, height - 25)], outline=(220, 225, 230), width=6)
    return img


def create_cards(students, example_path, output_dir):
    os.makedirs(output_dir, exist_ok=True)
    example_img, badges = prepare_example(example_path, 1000 - 120)

    if REGULAR_PATH is None:
        print("⚠️ No TrueType font found: Cyrillic text may not render. "
              "Put JetBrainsMono-Regular.ttf and -Bold.ttf next to the script.")

    used_paths = set()
    counts = {}

    for i, student in enumerate(students, start=1):
        class_name = clean_for_path(student["Class"]) or NO_CLASS
        class_dir = os.path.join(output_dir, class_name)
        os.makedirs(class_dir, exist_ok=True)

        base = clean_for_path(student["Student Name"]) or f"student_{i}"
        path = os.path.join(class_dir, f"{base}.png")
        if path in used_paths:  # same name twice in one class
            path = os.path.join(class_dir, f"{base}_{clean_for_path(student['Login Name'])}.png")
        used_paths.add(path)

        draw_card(student, example_img, badges).save(path, "PNG")
        counts[class_name] = counts.get(class_name, 0) + 1

    print(f"🎉 Done! {sum(counts.values())} cards saved in '{output_dir}/':")
    for cls, n in sorted(counts.items()):
        print(f"   {cls}: {n}")


# -------------------------------------------------------------------- Main

def main():
    parser = argparse.ArgumentParser(description="Create Edupage login cards from a PDF.")
    parser.add_argument("pdf", help="PDF file with logins and passwords")
    parser.add_argument("--example", default=os.path.join(SCRIPT_DIR, "login_example.jpeg"),
                        help="cropped screenshot of the login screen")
    parser.add_argument("--out", default="student_cards_mobile", help="output folder")
    parser.add_argument("--excel", default="student_logins.xlsx",
                        help="also save the parsed data here ('' to skip)")
    args = parser.parse_args()

    if not os.path.exists(args.pdf):
        sys.exit(f"❌ File not found: {args.pdf}")

    students = extract_students_from_pdf(args.pdf, args.excel or None)
    create_cards(students, args.example, args.out)


if __name__ == "__main__":
    main()