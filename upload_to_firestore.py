import csv
import firebase_admin
from firebase_admin import credentials, firestore

firebase_admin.initialize_app(credentials.Certificate("serviceAccountKey.json"))
db = firestore.client()

TITLES = ["dr", "prof", "mr", "mrs", "ms", "miss", "er", "shri", "smt"]



def clean_spaces(text):
    """Removes extra spaces, e.g. '  Amit   Sahu ' -> 'Amit Sahu'."""
    if not text:
        return ""
    return " ".join(text.split())


def make_slug(text):
    """Turns text into a clean Firestore ID, e.g. 'Amit Sahu' -> 'amit_sahu'."""
    cleaned = ""
    for ch in text.lower():
        if ch.isalnum():
            cleaned += ch
        else:
            cleaned += " "
    return "_".join(cleaned.split())


def make_teacher_id(name):
    """Removes titles like Prof./Dr. so 'Prof. Amit Sahu' and 'Amit Sahu' get the same ID."""
    words = clean_spaces(name).split()



    while len(words) > 1 and words[0].lower().rstrip(".") in TITLES:
        words.pop(0)

    tid = make_slug(" ".join(words))
    if not tid:
        tid = make_slug(name)
    return tid




def pick_best_name(name_counts):
    """Picks the most common spelling of a teacher's name (if tied, picks the longer one)."""
    best_name = ""
    best_count = -1

    for name, count in name_counts.items():
        if count > best_count or (count == best_count and len(name) > len(best_name)):
            best_name = name
            best_count = count

    return best_name





def read_csv_rows(filename="slots.csv"):
    rows = []
    with open(filename, newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            rows.append(row)
    return rows




def learn_teachers(rows):
    """Scans all rows once to map each teacher code to known teacher IDs and clean display names."""
    ids_by_code = {}     
    name_counts = {}      

    for row in rows:
        code = row["teacher_code"].strip().upper()
        name = clean_spaces(row["teacher_name"])

     
        if name and name.upper() != code:
            tid = make_teacher_id(name)

            if code not in ids_by_code:
                ids_by_code[code] = []
            if tid not in ids_by_code[code]:
                ids_by_code[code].append(tid)

            if tid not in name_counts:
                name_counts[tid] = {}
            name_counts[tid][name] = name_counts[tid].get(name, 0) + 1

  
    best_names = {}
    for tid, counts in name_counts.items():
        best_names[tid] = pick_best_name(counts)


    for code in sorted(ids_by_code):
        known_ids = ids_by_code[code]
        if len(known_ids) > 1:
            shared_names = []
            for tid in sorted(known_ids):
                shared_names.append(best_names[tid])
            print(f"[SHARED CODE] '{code}' belongs to multiple teachers: {shared_names} (kept separate)")

    return ids_by_code, best_names




def build_collections(rows, ids_by_code, best_names):
    teachers = {}
    slots = {}

    for row in rows:
        code = row["teacher_code"].strip().upper()
        raw_name = clean_spaces(row["teacher_name"])
        known_ids = ids_by_code.get(code, [])

        if raw_name and raw_name.upper() != code:
   
            tid = make_teacher_id(raw_name)
            name = best_names[tid]
        elif len(known_ids) == 1:
 
            tid = known_ids[0]
            name = best_names[tid]
        else:
           
            tid = "code_" + code.lower()
            name = code
            if len(known_ids) > 1:
                choices = []
                for known_tid in sorted(known_ids):
                    choices.append(best_names[known_tid])
                print(
                    f"[AMBIGUOUS] Blank name for shared code '{code}' on "
                    f"{row['class']} {row['day']} P{row['period']} — could be {choices}"
                )
            else:
                print(
                    f"[NO NAME] '{code}' never matched any legend "
                    f"({row['class']} {row['day']} P{row['period']})"
                )

        teachers[tid] = {"name": name, "code": code}

        doc_id = f"{tid}_{row['day']}_{row['period']}"
        if doc_id in slots:
            print(
                f"[CLASH] {name} ({code}) double-booked on {row['day']} P{row['period']} "
                f"({slots[doc_id]['class']} and {row['class']})"
            )

        slots[doc_id] = {
            "teacherId": tid,
            "teacherName": name,
            "class": row["class"],
            "day": row["day"],
            "period": int(row["period"]),
            "start": row["start"],
            "end": row["end"],
            "subject": row["subject"],
            "room": row["room"],
        }

    return teachers, slots




def delete_collection(collection_name):
    """Deletes all documents from a Firestore collection in batches of 400."""
    total = 0
    while True:
        docs = list(db.collection(collection_name).limit(400).stream())
        if not docs:
            break

        batch = db.batch()
        for doc in docs:
            batch.delete(doc.reference)
        batch.commit()
        total += len(docs)

    print(f"Deleted {total} old documents from '{collection_name}'")




def upload_collection(collection_name, docs):
    """Uploads a dictionary of {doc_id: data} in batches of 400 (Firestore limit is 500)."""
    items = list(docs.items())

    for start in range(0, len(items), 400):
        chunk = items[start:start + 400]
        batch = db.batch()
        for doc_id, data in chunk:
            doc_ref = db.collection(collection_name).document(doc_id)
            batch.set(doc_ref, data)
        batch.commit()

    print(f"Uploaded {len(items)} fresh documents to '{collection_name}'")




def main():
    rows = read_csv_rows("slots.csv")
    if not rows:
        print("slots.csv is empty — stopping so existing Firestore data is NOT deleted.")
        return

    ids_by_code, best_names = learn_teachers(rows)
    teachers, slots = build_collections(rows, ids_by_code, best_names)

    delete_collection("teachers")
    delete_collection("slots")
    upload_collection("teachers", teachers)
    upload_collection("slots", slots)


if __name__ == "__main__":
    main()