# Attack 1 remove the watermark using detector queries only.
import re

from attacks.common import OutOfBudget, ask, count, replace, sites, tokenize

MIN_DROP = 0.006

# Package the final text with whether the detector stopped flagging it.
def make_result(text, response):
    unflagged = False
    if response is not None and response.get("decision") == "not_flagged":
        unflagged = True
    return {"text": text, "unflagged": unflagged}


# Variant 1 word substitution.
def word_substitution(session, text, table):
    response = None
    try:
        response = ask(session, text)  # the score before any change
        for phrase in sites(text, table):
            for replacement in table[phrase]:
                if response["decision"] == "not_flagged":
                    return make_result(text, response)
                if count(text, phrase) == 0:
                    break
                trial = replace(text, phrase, replacement)
                trial_response = ask(session, trial)
                if trial_response["ok"] and trial_response["green_fraction"] < response["green_fraction"]:
                    # The score went down, so keep this change.
                    text = trial
                    response = trial_response
                    break
    except OutOfBudget:
        pass
    return make_result(text, response)

# Send one changed text and report the detector's answer.
def one_query(session, changed_text):
    try:
        response = ask(session, changed_text)
    except OutOfBudget:
        response = None
    return make_result(changed_text, response)


# Variant 2a letter case
def letter_case(session, text):
    return one_query(session, text.upper())


# Variant 2b zero-width characters
def zero_width(session, text):
    first_letter_of_word = r"(?<![^\W_])([^\W_])(?=[^\W_])"
    changed = re.sub(first_letter_of_word, "\\1\u200b", text)
    return one_query(session, changed)


# Variant 2c punctuation
def punctuation(session, text):
    response = None
    try:
        response = ask(session, text)
        long_words = []
        for word in tokenize(text):
            if len(word) >= 6 and word.isalpha() and word not in long_words:
                long_words.append(word)
        long_words.sort(key=lambda word: (-len(word), word))

        for word in long_words:
            if response["decision"] == "not_flagged":
                break
            half = len(word) // 2
            hyphenated = word[:half] + "-" + word[half:]
            trial = replace(text, word, hyphenated)
            trial_response = ask(session, trial)
            if trial_response["ok"]:
                drop = response["green_fraction"] - trial_response["green_fraction"]
                if drop >= MIN_DROP:
                    text = trial
                    response = trial_response
    except OutOfBudget:
        pass
    return make_result(text, response)
