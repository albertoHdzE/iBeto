"""Beta UI check on a new iOS simulator (no Simulator window needed): XCUITest taps the Release app
(mobile/ios/IBetoUITests/BetaUITests.swift). The counterpart of android_beta_ui.py.

- test3CoursePaths (default): the released German pack laid out in the app; French first, middle and last chapters,
  the Japanese preview and the German quiz on screen, following scripts/phone/course_plan.py; relaunch.
- test4PilotUpgrade (--pilot): build 3's state (the French pilot pack, settings on its lesson fi-02, Spanish
  replies) laid out; the app moves it to chapter 1's topic and keeps the settings.
- test1FreshInstall (--fresh): clean install, the German pack downloaded in the app (needs the network).
- test2UpdateFromV1 (--v1): the update from a German v1 pack.

    .venv/bin/python -m scripts.phone.ios_beta_ui --de DE_V2_PACK --shots DIR [--pilot FR_PILOT_PACK] [--fresh] [--v1 V1]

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
from scripts.phone.course_plan import plan

ROOT = Path(__file__).resolve().parents[2]
APP = "app.ibeto.tutor"


def run(*cmd, **kw):
    print("$", " ".join(map(str, cmd))[:200], flush=True)
    return subprocess.run(list(map(str, cmd)), check=kw.pop("check", True), text=True, **kw)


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


def documents(sim) -> Path:
    return Path(simctl("get_app_container", sim, APP, "data", capture_output=True).stdout.strip()) / "Documents"


def lay_out(sim, derived, files: dict[str, Path], settings: dict | None = None):
    """A clean install, launched once (the bundled packs are installed), then `files` (relative to Documents)
    and settings.json written as an earlier build would have left them."""
    simctl("uninstall", sim, APP, check=False)
    simctl("install", sim, derived / "Build/Products/Release-iphonesimulator/IBeto.app")
    simctl("launch", sim, APP, capture_output=True)
    time.sleep(12)
    simctl("terminate", sim, APP)
    docs = documents(sim)
    for rel, src in files.items():
        (docs / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, docs / rel)
    if settings is not None:
        (docs / "settings.json").write_text(json.dumps(settings))
    print("laid out in", docs, sorted(files), settings)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--de", type=Path, required=True, help="the released German pack (v2)")
    ap.add_argument("--pilot", type=Path, help="the French pilot pack of build 3: also run test4PilotUpgrade")
    ap.add_argument("--fresh", action="store_true", help="also run test1FreshInstall (downloads the German pack)")
    ap.add_argument("--v1", type=Path, help="German v1 pack: also run test2UpdateFromV1")
    ap.add_argument("--shots", type=Path, required=True)
    ap.add_argument("--device-type", default="iPhone 17")
    ap.add_argument("--derived", type=Path, default=ROOT / "mobile/ios/build/uitests")
    ap.add_argument("--keep", action="store_true", help="keep the simulator")
    ap.add_argument("--no-paths", action="store_true", help="skip test3CoursePaths (run only the tests asked for)")
    args = ap.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)

    (args.shots / "plan.json").write_text(json.dumps(plan(args.de), ensure_ascii=False, indent=1))
    (args.shots / "answers.json").write_text(json.dumps({"dib-01": dict(quiz_items(open_pack(str(args.de)), "dib-01"))},
                                                        ensure_ascii=False, indent=1))
    env = {**os.environ, "TEST_RUNNER_IBETO_ANSWERS": str(args.shots / "answers.json"),
           "TEST_RUNNER_IBETO_PLAN": str(args.shots / "plan.json"), "TEST_RUNNER_IBETO_SHOTS": str(args.shots)}

    sim = simctl("create", f"ibeto-qa-{uuid.uuid4().hex[:8]}", args.device_type,
                 capture_output=True).stdout.strip()
    print("simulator", sim)
    results = {}
    try:
        simctl("boot", sim)
        simctl("bootstatus", sim, "-b", capture_output=True)
        xcodebuild("build-for-testing", sim, args.derived)
        if not args.no_paths:
            lay_out(sim, args.derived, {"packs/de.pack.sqlite": args.de})
            results["test3CoursePaths"] = ui_test("test3CoursePaths", sim, args.derived, args.shots, env)
        if args.pilot:
            lay_out(sim, args.derived, {"packs/de.pack.sqlite": args.de, "packs/fr.pack.sqlite": args.pilot},
                    {"language": "Spanish", "unit": "fi-02", "target": "fr"})
            results["test4PilotUpgrade"] = ui_test("test4PilotUpgrade", sim, args.derived, args.shots, env)
        if args.fresh:
            simctl("uninstall", sim, APP)
            results["test1FreshInstall"] = ui_test("test1FreshInstall", sim, args.derived, args.shots, env)
        if args.v1:
            lay_out(sim, args.derived, {"packs/de.pack.sqlite": args.v1})
            results["test2UpdateFromV1"] = ui_test("test2UpdateFromV1", sim, args.derived, args.shots, env)
    finally:
        if not args.keep:
            subprocess.run(["xcrun", "simctl", "shutdown", sim], capture_output=True, check=False)
            subprocess.run(["xcrun", "simctl", "delete", sim], capture_output=True, check=False)
    for name, ok in results.items():
        print(f"{'PASS' if ok else 'FAIL'} {name}")
    raise SystemExit(0 if results and all(results.values()) else 1)


if __name__ == "__main__":
    main()
