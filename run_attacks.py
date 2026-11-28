# Runs the Milestone 2 attacks
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import driver
from attacks import key_forgery, query_forgery, removal
from attacks.common import load_synonyms
from detector import load_key

REQUESTS_PER_PASSAGE = 100   # for each attack variant on each passage
PREPARATION_REQUESTS = 100   # for learning colors before query-access forgery
DEMO_WORDS = ["the", "and", "of"]  # words used in the repeated-word demonstration

# What we expect each character change test to do, written down before running it.
PREDICTIONS = {
    "letter_case": "ignored: words are casefolded",
    "punctuation": "a hyphen inside a word splits it into two new words, so the score changes",
    "zero_width": "ignored: zero-width (Cf) characters are deleted",
}

# Note a passage that was left out of an attack, and why.
def record_excluded(run, attack, row):
    run.results.append({"attack": attack, "passage": row["id"], "eligible": False,
                        "reason": row["reason"], "start_score": row["start_score"]})

# Attack 1 removal with query access.
def run_removal(table):
    run = driver.Run("removal", "B")
    for row in driver.starting_texts("removal"):
        if not row["eligible"]:
            record_excluded(run, "removal", row)
            continue
        passage_id = row["id"]
        watermarked = row["text"]
        original = driver.original_text(passage_id)

        # Variant 1 word substitution, with its own budget
        session = run.session("editing", passage_id, REQUESTS_PER_PASSAGE)
        outcome = removal.word_substitution(session, watermarked, table)
        run.record("removal_word_substitution", passage_id, watermarked, outcome["text"], session,
                   original, {"attacker_success": outcome["unflagged"]})

        # Variant 2 the three character-change tests
        session = run.session("editing", passage_id, REQUESTS_PER_PASSAGE)
        tests = [("letter_case", removal.letter_case),
                 ("punctuation", removal.punctuation),
                 ("zero_width", removal.zero_width)]
        for name, test in tests:
            requests_before = session.requests
            rejected_before = session.rejected
            seconds_before = session.simulated_seconds

            outcome = test(session, watermarked)

            extra = {"attacker_success": outcome["unflagged"],
                     "prediction": PREDICTIONS[name],
                     "requests_this_test": session.requests - requests_before,
                     "rejected_this_test": session.rejected - rejected_before,
                     "simulated_seconds_this_test": session.simulated_seconds - seconds_before}
            run.record("removal_" + name, passage_id, watermarked, outcome["text"], session,
                       original, extra)
    run.save()
    return run

# Attack 2 forgery with the key.
def run_key_forgery(table):
    run = driver.Run("key_forgery", "B")
    settings = driver.load_settings()
    key = load_key(ROOT / settings["key_file"])

    selected = []
    for row in driver.starting_texts("query_forgery"):
        selected.append(row["id"])

    for row in driver.starting_texts("key_forgery"):
        if not row["eligible"]:
            record_excluded(run, "key_forgery", row)
            continue
        session = run.session("editing", row["id"], REQUESTS_PER_PASSAGE)
        outcome = key_forgery.forge(session, row["text"], key, settings["threshold"], table)
        extra = {"attacker_success": outcome["flagged"],
                 "selected_for_query_forgery": row["id"] in selected}
        run.record("key_forgery", row["id"], row["text"], outcome["text"], session, None, extra)
    run.save()
    return run

# Attack 3 forgery with query access, under configuration A, B or C.
def run_query_forgery(table, config):
    run = driver.Run("query_forgery_" + config, config)
    threshold = driver.load_settings()["threshold"] 
    rows = driver.starting_texts("query_forgery")
    colors = {}
    eligible_texts = []
    for row in rows:
        if row["eligible"]:
            eligible_texts.append(row["text"])

    preparation = run.session("preparation", None, PREPARATION_REQUESTS)
    run.info["demonstration"] = query_forgery.demonstrate(preparation, DEMO_WORDS, colors)
    query_forgery.prepare(preparation, eligible_texts, table, colors)
    run.info["colors_learned_in_preparation"] = len(colors)

    for row in rows:
        if not row["eligible"]:
            record_excluded(run, "query_forgery", row)
            continue
        session = run.session("editing", row["id"], REQUESTS_PER_PASSAGE)
        outcome = query_forgery.forge(session, row["text"], table, colors, threshold)
        run.record("query_forgery", row["id"], row["text"], outcome["text"], session, None,
                   {"attacker_success": outcome["flagged"]})
    run.save()
    return run

# It has file names only so the reviewer does not see scores or decisions.
def review_rows(run):
    rows = []
    for result in run.results:
        if "reason" in result:
            continue
        passage_id = result["passage"]
        edited = "results/attacks/" + run.info["name"] + "/" + result["text_file"]

        compare_with = []
        if result["attack"].startswith("removal"):
            compare_with.append("data/watermarked/" + passage_id + "/final.txt")
        compare_with.append("data/passages/" + passage_id + ".txt")

        for other in compare_with:
            rows.append({"id": run.info["name"] + "/" + result["attack"] + "/" + passage_id,
                         "compare_with": other, "edited": edited,
                         "meaning_preserved": "", "readable": "", "notes": ""})
    return rows

def write_csv(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

if __name__ == "__main__":
    table = load_synonyms()

    runs = []
    runs.append(run_removal(table))
    runs.append(run_key_forgery(table))
    for config in ["A", "B", "C"]:
        runs.append(run_query_forgery(table, config))

    review = []
    for run in runs:
        review.extend(review_rows(run))

    write_csv(ROOT / "review" / "attacks" / "quality_reviews.csv", review)
    print("Saved results/attacks/ and review/attacks/quality_reviews.csv")
