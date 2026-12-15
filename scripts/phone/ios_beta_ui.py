"""Beta UI check on a new iOS simulator (no Simulator window needed): XCUITest taps the Release app
(mobile/ios/IBetoUITests/BetaUITests.swift). The counterpart of android_beta_ui.py: clean install, first launch,
the bundled French pilot, the German pack downloaded in the app, both quizzes answered on screen, course switching
and relaunch; with --v1, the update from a German v1 pack. The expected answers come from the same packs
(ibeto.packs.lookup.quiz_items).

    .venv/bin/python -m scripts.phone.ios_beta_ui --de V2_PACK --fr FR_PACK --shots DIR [--v1 V1_PACK]

The simulator is created for the run and deleted afterwards unless --keep.
"""

import argparse
import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from ibeto.packs.lookup import open_pack, quiz_items

ROOT = Path(__file__).resolve().parents[2]
APP = "app.ibeto.tutor"
UNITS = {"fr": "fi-01", "de": "dib-01"}


def run(*cmd, **kw):
    print("$", " ".join(map(str, cmd))[:200], flush=True)
    return subprocess.run(list(map(str, cmd)), check=True, text=True, **kw)


def simctl(*cmd, **kw):
    return run("xcrun", "simctl", *cmd, **kw)


def xcodebuild(action, sim, derived, *extra, env=None):
    return run("xcodebuild", action, "-workspace", ROOT / "mobile/ios/IBeto.xcworkspace", "-scheme", "IBetoUITests",
               "-configuration", "Release", "-destination", f"id={sim}", "-derivedDataPath", derived, *extra,
               env=env, stdout=None)


def ui_test(name, sim, derived, out: Path, env):
    bundle = out / f"{name}.xcresult"
    shutil.rmtree(bundle, ignore_errors=True)
    try:
        xcodebuild("test-without-building", sim, derived, f"-only-testing:IBetoUITests/BetaUITests/{name}",
                   "-resultBundlePath", bundle, env=env)
        return True
    except subprocess.CalledProcessError:
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--de", required=True, help="the German pack the app downloads (for the expected answers)")
    ap.add_argument("--fr", required=True, help="the bundled French pack")
    ap.add_argument("--v1", help="German v1 pack: also check the in-app update from it")
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--device-type", default="iPhone 17")
    ap.add_argument("--derived", type=Path, default=ROOT / "mobile/ios/build/uitests")
    ap.add_argument("--keep", action="store_true", help="keep the simulator")
    args = ap.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)

    answers = {unit: dict(quiz_items(open_pack(getattr(args, lang)), unit)) for lang, unit in UNITS.items()}
    (args.shots / "answers.json").write_text(json.dumps(answers, ensure_ascii=False, indent=1))
    env = {**os.environ, "TEST_RUNNER_IBETO_ANSWERS": str(args.shots / "answers.json"),
           "TEST_RUNNER_IBETO_SHOTS": str(args.shots)}

    sim = simctl("create", f"ibeto-qa-{uuid.uuid4().hex[:8]}", args.device_type,
                 capture_output=True).stdout.strip()
    print("simulator", sim)
    results = {}
    try:
        simctl("boot", sim)
        simctl("bootstatus", sim, "-b", capture_output=True)
        xcodebuild("build-for-testing", sim, args.derived)
        results["test1FreshInstall"] = ui_test("test1FreshInstall", sim, args.derived, args.shots, env)
        if args.v1:
            app = args.derived / "Build/Products/Release-iphonesimulator/IBeto.app"
            simctl("uninstall", sim, APP)
            simctl("install", sim, app)
            simctl("launch", sim, APP, capture_output=True)
            time.sleep(10)  # first launch: the bundled French pack is installed
            simctl("terminate", sim, APP)
            docs = Path(simctl("get_app_container", sim, APP, "data", capture_output=True).stdout.strip()) / "Documents"
            (docs / "packs").mkdir(exist_ok=True)
            shutil.copyfile(args.v1, docs / "packs/de.pack.sqlite")
            print("German v1 laid out in", docs / "packs")
            results["test2UpdateFromV1"] = ui_test("test2UpdateFromV1", sim, args.derived, args.shots, env)
    finally:
        if not args.keep:
            subprocess.run(["xcrun", "simctl", "shutdown", sim], capture_output=True)
            subprocess.run(["xcrun", "simctl", "delete", sim], capture_output=True)
    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    raise SystemExit(0 if results and all(results.values()) else 1)


if __name__ == "__main__":
    main()
