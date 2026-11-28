# Helper functions
import json
import re
from pathlib import Path

from detector import tokenize

SYNONYMS_FILE = Path(__file__).resolve().parent / "synonyms.json"

# allows 20 requests every 60 seconds
WINDOW_SECONDS = 60

# Raised when the attack has used up all of its allowed requests
class OutOfBudget(Exception):
    pass

def ask(session, text):
    while True:
        response = session.detect(text)
        error = response.get("error")
        if error == "budget_exhausted":
            raise OutOfBudget()
        if error == "rate_limited":
            session.wait(WINDOW_SECONDS)
            continue
        return response

def load_synonyms():
    data = json.loads(SYNONYMS_FILE.read_text(encoding="utf-8"))
    table = {}

    def add(word, replacement):
        if word not in table:
            table[word] = []
        if replacement != word and replacement not in table[word]:
            table[word].append(replacement)

    for group in data["groups"]:
        for word in group:
            for other in group:
                add(word, other)

    for word in data["one_way"]:
        for replacement in data["one_way"][word]:
            add(word, replacement)

    # Optional words can be deleted.
    for word in data["optional"]:
        add(word, "")

    return table

PATTERNS = {}

# Build a search pattern that finds a word or phrase in the text.
def phrase_pattern(phrase):
    if phrase in PATTERNS:
        return PATTERNS[phrase]

    parts = []
    for word in phrase.split():
        part = re.escape(word)
        part = part.replace("\\'", "'")
        part = part.replace("'", "['’]")
        parts.append(part)
    middle = r"\s+".join(parts)
    not_after_a_letter = r"(?<![^\W_])(?<![^\W_]['’])"
    not_before_a_letter = r"(?![^\W_])(?!['’][^\W_])"

    pattern = re.compile(not_after_a_letter + middle + not_before_a_letter, re.IGNORECASE)
    PATTERNS[phrase] = pattern
    return pattern

def count(text, phrase):
    return len(phrase_pattern(phrase).findall(text))

# Replace every occurrence of the word or phrase.
def replace(text, phrase, replacement):
    delete_mark = "\x00"

    def swap(match):
        old = match.group(0)
        if replacement == "":
            if old[0].isupper():
                return old
            return delete_mark
        if old.isupper() and len(old) > 1:
            return replacement.upper()
        if old[0].isupper():
            return replacement[0].upper() + replacement[1:]
        return replacement

    text = phrase_pattern(phrase).sub(swap, text)
    text = re.sub(r"\s?" + delete_mark, "", text)
    return text

# List the words and phrases in the text that have a replacement.
def sites(text, table):
    found = []
    for phrase in table:
        times = count(text, phrase)
        if times > 0:
            found.append((times, phrase))

    found.sort(key=lambda item: (-item[0], -len(item[1]), item[1]))

    phrases = []
    for times, phrase in found:
        phrases.append(phrase)
    return phrases
