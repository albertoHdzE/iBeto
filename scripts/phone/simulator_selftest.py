"""Run a phone test script on a booted iOS simulator with iBeto and its packs installed."""

import argparse
import json
import subprocess
import time
import uuid
from pathlib import Path

from check_transcript import verify


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device")
    parser.add_argument("script", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()
    app = "app.ibeto.tutor"
    simctl = ["xcrun", "simctl"]
    container = subprocess.check_output(
        [*simctl, "get_app_container", args.device, app, "data"], text=True
    ).strip()
    documents = Path(container) / "Documents"
    script = json.loads(args.script.read_text())
    script["runId"] = str(uuid.uuid4())
    (documents / "selftest.json").write_text(json.dumps(script))
    subprocess.run([*simctl, "launch", "--terminate-running-process", args.device, app], check=True)
    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        try:
            run = json.loads((documents / "selftest_out.json").read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            run = {}
        if run.get("runId") == script["runId"] and run["done"] == len(script["steps"]):
            args.out.write_text(json.dumps(run, ensure_ascii=False, indent=2))
            verify(script, run)
            print(f"Passed {run['done']} steps. Transcript: {args.out}")
            return
        time.sleep(1)
    raise SystemExit(f"No completed transcript for {script['name']!r} within {args.timeout}s")


if __name__ == "__main__":
    main()
