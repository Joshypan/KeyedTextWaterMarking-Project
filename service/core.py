import json
import os
import sys
from pathlib import Path

from detector import EmptyInputError, load_key, score_text

ROOT = Path(__file__).resolve().parent.parent
SETTINGS = ROOT / "results" / "settings.json"

# what each role is allowed to do
ROLES = {"submitter": ["detect"], "auditor": ["detect", "read_logs"]}


# folder that holds accounts, config, counters, clock and log
def state_dir():
    if "WM_STATE_DIR" in os.environ:
        return Path(os.environ["WM_STATE_DIR"])
    return ROOT / "service_state"


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2))


# add one line to the log, then send the response back
def finish(entry, response):
    with open(state_dir() / "log.jsonl", "a") as f:
        f.write(json.dumps(entry) + "\n")
    return response


# saved to disk so it survives client restarts
def check_rate_limit(account, now):
    config = read_json(state_dir() / "config.json")
    limit = config["rate_limit"]
    if not limit["enabled"]:
        return "disabled"

    counters = read_json(state_dir() / "ratelimit.json")
    counter = counters.get(account)
    # start a new window if this is the first request or the old window is over
    if counter is None or now >= counter["window_start"] + limit["window_seconds"]:
        counter = {"window_start": now, "count": 0}

    if counter["count"] >= limit["requests"]:
        return "limited"

    counter["count"] += 1
    counters[account] = counter
    write_json(state_dir() / "ratelimit.json", counters)
    return "allowed"


def detect(text):
    settings = read_json(SETTINGS)
    config = read_json(state_dir() / "config.json")
    key = load_key(ROOT / settings["key_file"])

    score = score_text(text, key)
    if score.exceeds(settings["threshold"]):
        response = {"ok": True, "decision": "flagged"}
    else:
        response = {"ok": True, "decision": "not_flagged"}

    # binary mode returns the decision only
    if config["response_mode"] == "score":
        response["green_fraction"] = round(score.fraction, 4)
    return response


def read_logs():
    log = state_dir() / "log.jsonl"
    if not log.exists():
        return {"ok": True, "entries": []}
    entries = [json.loads(line) for line in log.read_text().splitlines()]
    return {"ok": True, "entries": entries}


def handle(request):
    now = read_json(state_dir() / "clock.json")["now"]
    action = request.get("action")
    # the log never stores the text or the score
    entry = {"time": now, "account": None, "action": action, "outcome": None, "rate_limit": None}

    # authentication
    accounts = read_json(state_dir() / "accounts.json")
    account = accounts.get(request.get("token"))
    if account is None:
        entry["outcome"] = "invalid_credentials"
        return finish(entry, {"ok": False, "error": "invalid_credentials"})
    entry["account"] = account["name"]

    # authorization
    if action not in ROLES[account["role"]]:
        entry["outcome"] = "forbidden"
        return finish(entry, {"ok": False, "error": "forbidden"})

    # rate limit
    entry["rate_limit"] = check_rate_limit(account["name"], now)
    if entry["rate_limit"] == "limited":
        entry["outcome"] = "rate_limited"
        return finish(entry, {"ok": False, "error": "rate_limited"})

    if action == "read_logs":
        entry["outcome"] = "ok"
        return finish(entry, read_logs())

    try:
        response = detect(request.get("text", ""))
    except EmptyInputError:
        entry["outcome"] = "empty_input"
        return finish(entry, {"ok": False, "error": "empty_input"})
    entry["outcome"] = response["decision"]
    return finish(entry, response)


# one JSON request comes in on stdin, one JSON response goes out on stdout
if __name__ == "__main__":
    request = json.loads(sys.stdin.read())
    print(json.dumps(handle(request)))
