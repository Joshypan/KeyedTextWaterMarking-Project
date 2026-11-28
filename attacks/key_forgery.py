# Attack 2 forge a watermark with the key.
from fractions import Fraction

from attacks.common import OutOfBudget, ask, replace, sites
from detector import tokenize, word_color

# The fraction of green words in the text
def green_fraction(text, key):
    words = tokenize(text)
    green = 0
    for word in words:
        green += word_color(word, key)  # 1 for green, 0 for red
    return Fraction(green, len(words))

def forge(session, text, key, threshold, table):
    threshold = Fraction(str(threshold))
    current = green_fraction(text, key)

    while current <= threshold:
        best_score = None
        best_text = None
        for phrase in sites(text, table):
            for replacement in table[phrase]:
                trial = replace(text, phrase, replacement)
                if trial == text or not tokenize(trial):
                    continue
                score = green_fraction(trial, key)
                if score > current and (best_score is None or score > best_score):
                    best_score = score
                    best_text = trial
        if best_text is None:
            break
        current = best_score
        text = best_text

    try:
        response = ask(session, text)
    except OutOfBudget:
        response = None
    flagged = response is not None and response.get("decision") == "flagged"
    return {"text": text, "flagged": flagged}
