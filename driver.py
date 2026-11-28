# driver for the Milestone 2 attacks.
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import client
from detector import load_key, score_text
from evaluate import changed_words
from service import admin

DATA = ROOT / "data"
SETTINGS = ROOT / "results" / "settings.json"
REVIEWS = ROOT / "review" / "evaluation" / "quality_reviews.csv"
ATTACKS = ROOT / "results" / "attacks"

''' 
 A: the attacker sees the score, no rate limit
 B: the attacker sees the score, rate limit on
 C: the attacker sees only the decision, rate limit on
'''
CONFIGS = {
    "A": {"mode": "score", "rate_limit_on": False},
    "B": {"mode": "score", "rate_limit_on": True},
    "C": {"mode": "binary", "rate_limit_on": True},
}

def load_settings():
    return json.loads(SETTINGS.read_text())

# only used for the driver's own records.
def hidden_score(text):
    settings = load_settings()
    key = load_key(ROOT / settings["key_file"])
    score = score_text(text, key)
    threshold = float(settings["threshold"])
    return {
        "fraction": round(score.fraction, 4),
        "flagged": score.exceeds(settings["threshold"]),
        "margin": round(score.fraction - threshold, 4),  # how far above the threshold
    }

def original_text(passage_id):
    return (DATA / "passages" / (passage_id + ".txt")).read_text(encoding="utf-8")

def watermarked_text(passage_id):
    return (DATA / "watermarked" / passage_id / "final.txt").read_text(encoding="utf-8")

def starting_texts(attack):
    # The 10 evaluation passages that were chosen for watermarking
    passages = []
    with open(DATA / "manifest.csv", newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            if row["set"] == "evaluation" and row["collection"] == "watermark":
                passages.append(row)

    # The quality reviews by passage id
    reviews = {}
    with open(REVIEWS, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            reviews[row["id"]] = row

    rows = []
    for passage in passages:
        passage_id = passage["id"]
        if attack == "query_forgery" and passage["forgery_selected"] != "yes":
            continue

        reason = "" 
        if attack == "removal":
            # passes when the watermarked output is flagged and passed the quality check.
            text = watermarked_text(passage_id)
            score = hidden_score(text)
            review = reviews.get(passage_id, {})
            passed_review = review.get("meaning_preserved") == "yes" and review.get("readable") == "yes"
            if not score["flagged"]:
                reason = "watermarked output is not flagged"
            elif not passed_review:
                reason = "watermarked output did not pass the quality check"
        else:
            # passes when the original is not already flagged.
            text = original_text(passage_id)
            score = hidden_score(text)
            if score["flagged"]:
                reason = "original is already flagged (false positive)"

        rows.append({"id": passage_id, "text": text, "eligible": reason == "",
                     "reason": reason, "start_score": score})
    return rows

class Session:
    def __init__(self, token, phase, passage, budget):
        self._token = token
        self.phase = phase
        self.passage = passage
        self.budget = budget
        self.requests = 0
        self.rejected = 0
        self.simulated_seconds = 0

    def remaining(self):
        return self.budget - self.requests

    def detect(self, text):
        if self.requests >= self.budget:
            return {"ok": False, "error": "budget_exhausted"}
        self.requests += 1
        response = client.detect(self._token, text)
        if not response["ok"]:
            self.rejected += 1
        return response

    def wait(self, seconds):
        admin.advance(seconds)
        self.simulated_seconds += seconds

    def summary(self):
        return {"phase": self.phase, "passage": self.passage, "budget": self.budget,
                "requests": self.requests, "rejected": self.rejected,
                "simulated_seconds": self.simulated_seconds}

class Run:
    def __init__(self, name, config):
        self.folder = ATTACKS / name
        if self.folder.exists():
            raise FileExistsError(str(self.folder) + " exists; move it away to run again")

        # Resets service
        tokens = admin.init()
        self._token = tokens["submitter1"]  # the attacker uses the submitter account
        settings = CONFIGS[config]
        admin.configure(mode=settings["mode"], rate_limit_on=settings["rate_limit_on"])

        self.info = {"name": name, "config": config, "mode": settings["mode"],
                     "rate_limit_on": settings["rate_limit_on"]}
        self.sessions = []
        self.results = []
        (self.folder / "texts").mkdir(parents=True)

    # New session with its own request budget.
    def session(self, phase, passage, budget):
        new_session = Session(self._token, phase, passage, budget)
        self.sessions.append(new_session)
        return new_session

    # Record one attack attempt
    def record(self, attack, passage, start_text, final_text, session, original=None, extra=None):
        file_name = attack + "_" + passage + ".txt"
        (self.folder / "texts" / file_name).write_text(final_text, encoding="utf-8")

        row = {
            "attack": attack,
            "passage": passage,
            "start_score": hidden_score(start_text),
            "final_score": hidden_score(final_text),
            "changed_words_vs_start": changed_words(start_text, final_text),
            "text_file": "texts/" + file_name,
            "session": session.summary(),
        }
        if original is not None:
            row["changed_words_vs_original"] = changed_words(original, final_text)
        if extra is not None:
            row.update(extra)
        self.results.append(row)

    # Write to results/attacks/{NAME}/run.json
    def save(self):
        session_summaries = []
        for session in self.sessions:
            session_summaries.append(session.summary())
        data = {"run": self.info, "sessions": session_summaries, "results": self.results}
        (self.folder / "run.json").write_text(json.dumps(data, indent=2))
