#   python3 -m service.admin     # fresh state, accounts submitter1 and auditor1
import secrets
import shutil

from service.core import read_json, state_dir, write_json

ACCOUNTS = {"submitter1": "submitter", "auditor1": "auditor"}


# Returns {account: token}
def init():
    folder = state_dir()
    shutil.rmtree(folder, ignore_errors=True)
    (folder / "tokens").mkdir(parents=True)
    configure()
    reset()

    tokens = {}
    accounts = {}
    for name, role in ACCOUNTS.items():
        token = secrets.token_urlsafe(32)
        tokens[name] = token
        accounts[token] = {"name": name, "role": role}
        (folder / "tokens" / (name + ".token")).write_text(token)
    write_json(folder / "accounts.json", accounts)
    return tokens


# mode is "score" or "binary"
def configure(mode="score", rate_limit_on=True, requests=20, window_seconds=60):
    config = {
        "response_mode": mode,
        "rate_limit": {"enabled": rate_limit_on, "requests": requests, "window_seconds": window_seconds},
    }
    write_json(state_dir() / "config.json", config)


# Clear request counters and the log and restart the simulated clock
def reset():
    write_json(state_dir() / "ratelimit.json", {})
    write_json(state_dir() / "clock.json", {"now": 0})
    log = state_dir() / "log.jsonl"
    if log.exists():
        log.unlink()


# Move the simulated clock forward by seconds
def advance(seconds):
    clock = read_json(state_dir() / "clock.json")
    clock["now"] += seconds
    write_json(state_dir() / "clock.json", clock)


if __name__ == "__main__":
    tokens = init()
    for name in tokens:
        print(name, "token saved to", state_dir() / "tokens" / (name + ".token"))
