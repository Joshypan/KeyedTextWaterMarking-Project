#!/usr/bin/env python3
#   python3 client.py detect TOKEN passage.txt
#   python3 client.py logs TOKEN
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


# start the service in its own process and pass it the request
def send(request):
    result = subprocess.run([sys.executable, "-m", "service.core"], cwd=ROOT,
                            input=json.dumps(request), capture_output=True, text=True)
    if result.returncode != 0:
        return {"ok": False, "error": "service_failed"}
    return json.loads(result.stdout)


def detect(token, text):
    return send({"token": token, "action": "detect", "text": text})


def read_logs(token):
    return send({"token": token, "action": "read_logs"})


if __name__ == "__main__":
    if len(sys.argv) == 4 and sys.argv[1] == "detect":
        text = Path(sys.argv[3]).read_text(encoding="utf-8")
        print(json.dumps(detect(sys.argv[2], text)))
    elif len(sys.argv) == 3 and sys.argv[1] == "logs":
        print(json.dumps(read_logs(sys.argv[2])))
    else:
        print("usage: python3 client.py detect TOKEN FILE")
        print("       python3 client.py logs TOKEN")
