import csv
import pdfplumber

PDF_FILES = ["1.pdf", "2.pdf"]

DAYS = ["MON", "TUE", "WED", "THU", "FRI", "SAT"]
RECESS_LETTERS = ["R", "E", "C", "S"]
ROMAN = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6, "VII": 7}
TIMES = {
    1: ("10:15", "11:00"),
    2: ("11:00", "11:45"),
    3: ("11:45", "12:30"),
    4: ("13:15", "14:00"),
    5: ("14:00", "14:45"),
    6: ("15:00", "15:45"),
    7: ("15:45", "16:30"),
}



def is_teacher_code(text):
    """True if text looks like [JP] (capital letters inside brackets)."""
    if len(text) < 3:
        return False
    inside = text[1:-1]
    return text[0] == "[" and text[-1] == "]" and inside.isalpha() and inside.isupper()


def is_room_code(text):
    """True if text looks like CL09 (1 to 3 capital letters followed by digits)."""
    letters = ""
    numbers = ""
    for ch in text:
        if ch.isupper() and numbers == "":
            letters += ch
        elif ch.isdigit():
            numbers += ch
        else:
            return False
    return 1 <= len(letters) <= 3 and len(numbers) >= 1


def get_x(word):
    """Used to sort words from left to right."""
    return word["x0"]



def get_class_and_room(page_text, fallback_name):
    """Reads lines like '119 Semester : 3CS4'."""
    class_name = fallback_name
    default_room = ""

    for line in page_text.splitlines():
        if "Semester" in line and ":" in line:
            before, after = line.split("Semester", 1)

            room_text = before.strip()
            if room_text.isdigit() and 2 <= len(room_text) <= 4:
                default_room = room_text

            after_colon = after.split(":", 1)[1].strip().split()
            if after_colon:
                class_name = after_colon[0]
            break

    return class_name, default_room


def read_legend(page_text):
    """Reads bottom faculty lines like '1 CS501 OS [OS] Amit Sahu [AJ]'."""
    names = {}
    for line in page_text.splitlines():
        line = line.strip()
        parts = line.split()

        if len(parts) < 3 or not parts[0].isdigit() or "]" not in line:
            continue

        faculty_part = line.split("]", 1)[1]
        for piece in faculty_part.split("]"):
            if "[" in piece:
                name_part, code_part = piece.split("[", 1)
                code = code_part.strip()
                name = name_part.strip(" ,-/;&|")
                if code.isalpha() and code.isupper() and name:
                    names[code] = name

    return names



def find_period_columns(all_words, label):
    """Finds the horizontal center X position of each period column."""
    roman_words = []
    for word in all_words:
        if word["text"] in ROMAN:
            roman_words.append(word)

    if not roman_words:
        print(f"[CHECK] {label}: period header (I, II, III...) not found")
        return {}, 0

    header_row = []
    for candidate in roman_words:
        same_line = []
        for word in roman_words:
            if abs(word["top"] - candidate["top"]) < 3:
                same_line.append(word)
        if len(same_line) > len(header_row):
            header_row = same_line

    if len(header_row) < 5:
        print(f"[CHECK] {label}: only {len(header_row)} period headers found")
        return {}, 0

    centers = {}
    for word in header_row:
        period_num = ROMAN[word["text"]]
        centers[period_num] = (word["x0"] + word["x1"]) / 2

    header_y = header_row[0]["top"]
    return centers, header_y


def find_nearest_period(cell_center_x, centers):
    """Picks whichever period column is horizontally closest to this cell."""
    best_period = 1
    smallest_gap = 999999

    for period_num, column_x in centers.items():
        gap = abs(column_x - cell_center_x)
        if gap < smallest_gap:
            smallest_gap = gap
            best_period = period_num

    return best_period



def get_words_in_row(all_words, day_word):
    """Gets all words lined up to the right of MON/TUE/..., sorted left to right."""
    row_words = []
    for word in all_words:
        same_height = abs(word["top"] - day_word["top"]) < 6
        to_the_right = word["x0"] > day_word["x1"]
        is_recess = word["text"] in RECESS_LETTERS

        if same_height and to_the_right and not is_recess:
            row_words.append(word)

    row_words.sort(key=get_x)
    return row_words


def parse_day_row(row_words, day_name, class_name, default_room, centers, legend, label):
    """Groups words into cells. Every cell ends at a [CODE] (and optional room)."""
    slots = []
    subject_words = []
    i = 0

    while i < len(row_words):
        word = row_words[i]

        if is_teacher_code(word["text"]):
            # Join all words collected before [CODE] into the subject name
            subject_parts = []
            for w in subject_words:
                subject_parts.append(w["text"])
            subject = " ".join(subject_parts)

            left_x = subject_words[0]["x0"] if subject_words else word["x0"]
            right_x = word["x1"]

            cell_room = ""
            if i + 1 < len(row_words) and is_room_code(row_words[i + 1]["text"]):
                cell_room = row_words[i + 1]["text"]
                right_x = row_words[i + 1]["x1"]
                i += 1  

            center_x = (left_x + right_x) / 2
            period = find_nearest_period(center_x, centers)
            code = word["text"][1:-1]  

            if not subject:
                print(f"[CHECK] {label} {day_name} P{period}: empty subject")

            start_time, end_time = TIMES[period]
            slots.append({
                "class": class_name,
                "classroom": default_room,
                "day": day_name,
                "period": period,
                "start": start_time,
                "end": end_time,
                "subject": subject,
                "teacher_code": code,
                "teacher_name": legend.get(code, ""),
                "room": cell_room or default_room,
            })
            subject_words = []
        else:
            subject_words.append(word)

        i += 1

    return slots



def parse_page(page, label):
    page_text = page.extract_text() or ""
    all_words = page.extract_words()

    class_name, default_room = get_class_and_room(page_text, label)
    legend = read_legend(page_text)

    centers, header_y = find_period_columns(all_words, label)
    if not centers:
        return []

    left_edge = min(centers.values())

    day_words = []
    for word in all_words:
        if word["text"] in DAYS and word["top"] > header_y and word["x0"] < left_edge:
            day_words.append(word)

    page_slots = []
    for day_word in day_words:
        row_words = get_words_in_row(all_words, day_word)
        day_slots = parse_day_row(
            row_words, day_word["text"], class_name, default_room, centers, legend, label
        )
        page_slots += day_slots

    if not page_slots:
        print(f"[CHECK] {label}: header found but no day rows read")
    return page_slots


def parse_pdf(pdf_path):
    pdf_slots = []
    with pdfplumber.open(pdf_path) as pdf:
        total = len(pdf.pages)
        page_num = 1
        for page in pdf.pages:
            slots = parse_page(page, f"{pdf_path} page {page_num}")
            if slots:
                print(f"  page {page_num}/{total}: class {slots[0]['class']}, {len(slots)} slots")
            pdf_slots += slots
            page_num += 1
    return pdf_slots



all_slots = []
for pdf_path in PDF_FILES:
    print(pdf_path)
    all_slots += parse_pdf(pdf_path)

columns = [
    "class", "classroom", "day", "period", "start", "end",
    "subject", "teacher_code", "teacher_name", "room",
]

with open("slots.csv", "w", newline="", encoding="utf-8") as file:
    writer = csv.DictWriter(file, fieldnames=columns)
    writer.writeheader()
    writer.writerows(all_slots)

print(f"Wrote {len(all_slots)} slots to slots.csv")