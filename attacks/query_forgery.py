# Attack 3 forge a watermark using detector queries only.
from fractions import Fraction

from attacks.common import OutOfBudget, ask, count, replace, sites, tokenize

REPEATS = 30      # how many times the word is repeated in one color query
CHECK_EVERY = 5   # test the whole text after 5 many replacements

# Learn the color of one word.
def learn(session, word, colors, reserve=0):
    if word not in colors:
        if session.remaining() <= reserve:
            raise OutOfBudget()
        response = ask(session, " ".join([word] * REPEATS))
        if response.get("decision") == "flagged":
            colors[word] = 1
        else:
            colors[word] = 0
    return colors[word]

# Returns what the service answered for each word.
def demonstrate(session, demo_words, colors):
    shown = []
    for word in demo_words:
        response = ask(session, " ".join([word] * REPEATS))
        if response.get("decision") == "flagged":
            colors[word] = 1
            learned = "green"
        else:
            colors[word] = 0
            learned = "red"
        shown.append({"word": word, "repeats": REPEATS, "response": response, "learned": learned})
    return shown

# Look for a replacement that raises the green fraction
def find_swap(session, phrase, table, colors, reserve=0):
    old_words = tokenize(phrase)
    old_green = 0
    for word in old_words:
        old_green += learn(session, word, colors, reserve)
    old_red = len(old_words) - old_green

    for replacement in table[phrase]:
        new_words = tokenize(replacement)

        if old_red == 0 and len(new_words) <= len(old_words):
            continue

        new_green = 0
        for word in new_words:
            new_green += learn(session, word, colors, reserve)
        new_red = len(new_words) - new_green

        if new_green > old_green and new_red <= old_red:
            return replacement
        if len(new_words) == 0 and old_red > 0:
            return replacement  # deleting a red word also helps
    return None

def prepare(session, texts, table, colors):
    totals = {}
    for text in texts:
        for phrase in sites(text, table):
            totals[phrase] = totals.get(phrase, 0) + count(text, phrase)

    most_frequent_first = sorted(totals, key=lambda phrase: (-totals[phrase], phrase))
    try:
        for phrase in most_frequent_first:
            find_swap(session, phrase, table, colors)
    except OutOfBudget:
        pass  # the preparation budget is used up

def greens_needed(response, text, threshold):
    total = len(tokenize(text))
    green = round(response["green_fraction"] * total)
    flagged_at = int(Fraction(str(threshold)) * total) + 1
    return flagged_at - green

def forge(session, text, table, colors, threshold):
    flagged = False
    try:
        response = ask(session, text)
        flagged = response.get("decision") == "flagged"

        sees_score = "green_fraction" in response
        if sees_score:
            need = greens_needed(response, text, threshold)
        else:
            need = CHECK_EVERY
        unchecked = 0

        for phrase in sites(text, table):
            if flagged:
                break
            occurrences = count(text, phrase)
            if occurrences == 0:
                continue 
            replacement = find_swap(session, phrase, table, colors, reserve=2)
            if replacement is None:
                continue
            text = replace(text, phrase, replacement)
            if sees_score:
                unchecked += occurrences
            else:
                unchecked += 1

            if unchecked >= need:
                response = ask(session, text)
                flagged = response.get("decision") == "flagged"
                unchecked = 0
                if sees_score and not flagged:
                    need = greens_needed(response, text, threshold)

        # A last check if there are changes the service has not seen yet.
        if unchecked > 0 and not flagged:
            response = ask(session, text)
            flagged = response.get("decision") == "flagged"
    except OutOfBudget:
        pass  # out of requests
    return {"text": text, "flagged": flagged}
