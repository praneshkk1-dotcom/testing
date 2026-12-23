"""Portable file validation used by local reviews and CI. No shell execution."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import sys
import xml.etree.ElementTree as ET


def digest(path):
    value = sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def junit(paths):
    passed = skipped = 0
    for path in paths:
        if path.stat().st_size > 32 * 1024 * 1024:
            raise ValueError(f"{path.name} exceeds 32 MiB")
        raw = path.read_bytes()
        if b"<!DOCTYPE" in raw.upper() or b"\0" in raw:
            raise ValueError("Use UTF-8 JUnit XML without a DTD")
        try:
            report = ET.fromstring(raw)
        except ET.ParseError as exc:
            raise ValueError(f"Invalid XML in {path.name}") from exc
        for el in report.iter():
            el.tag = el.tag.split("}")[-1]
        if report.tag not in ("testsuite", "testsuites"):
            raise ValueError(f"Not JUnit XML: {path.name}")
        for el in report.iter():
            if el.tag in ("failure", "error", "rerunFailure", "flakyFailure", "flakyError"):
                raise ValueError(f"Failing or flaky test in {path.name}")
            if el.tag in ("testsuites", "testsuite"):
                if any(int(el.get(k, "0")) for k in ("failures", "errors")):
                    raise ValueError(f"Reported failures in {path.name}")
                if "tests" in el.attrib and int(el.get("tests")) != sum(1 for c in el.iter("testcase")):
                    raise ValueError(f"Inconsistent case count in {path.name}")
        cases = list(report.iter("testcase"))
        if any(not c.get("name", "").strip() for c in cases):
            raise ValueError(f"Missing test name in {path.name}")
        ignored = sum(c.find("skipped") is not None or c.get("status") in ("skipped", "notrun", "disabled") for c in cases)
        if len(cases) == ignored:
            raise ValueError(f"No executed cases in {path.name}")
        passed += len(cases) - ignored
        skipped += ignored
    if not passed:
        raise ValueError("No JUnit results")
    return f"{passed} passed, {skipped} skipped in {len(paths)} reports"


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def performance(paths):
    baseline, actual = [json.loads(p.read_text(encoding="utf-8-sig")) for p in paths]
    if not baseline.get("workload") or baseline["workload"] != actual.get("workload"):
        raise ValueError("Use the same workload, hardware and environment ID")
    rules = baseline["metrics"]
    if not rules or set(actual["metrics"]) != set(rules):
        raise ValueError("Missing or different benchmark metrics")
    result = []
    for key, rule in rules.items():
        expected, current = rule["value"], actual["metrics"][key]
        tolerance, direction = rule["tolerance_pct"], rule["direction"]
        if (not positive(expected) or not positive(current) or direction not in ("lower", "higher")
                or type(tolerance) not in (int, float) or not 0 <= tolerance < 100):
            raise ValueError(f"Invalid benchmark values for {key}")
        delta = 100 * (current - expected) / expected
        loss = delta if direction == "lower" else -delta
        if loss > tolerance + 1e-9:
            raise ValueError(f"{key} regression {loss:.2f}% exceeds {tolerance}%")
        result.append(f"{key} {delta:+.2f}%")
    return ", ".join(result)


def visual(paths):
    try:
        from PIL import Image, ImageChops
    except ImportError as exc:
        raise ValueError("PNG comparison needs Pillow. See README.md.") from exc
    baseline, actual = paths
    names = sorted(p.name for p in baseline.glob("*.png"))
    if not names or names != sorted(p.name for p in actual.glob("*.png")):
        raise ValueError("Screenshot sets differ or are empty")
    widths, differences = set(), []
    for name in names:
        with Image.open(baseline / name) as before, Image.open(actual / name) as after:
            widths.add(before.width)
            if before.width * before.height > 16_000_000 or before.size != after.size:
                raise ValueError(f"Check capture dimensions: {name}")
            delta = ImageChops.difference(before.convert("RGBA"), after.convert("RGBA"))
            if any(channel.getbbox() for channel in delta.split()):
                differences.append(name)
    if differences:
        raise ValueError("Changed pixels in " + ", ".join(differences))
    if not {360, 420, 1280}.issubset(widths):
        raise ValueError("Include screenshots at 360, 420 and 1280 CSS pixels, scale 1")
    return f"{len(names)} exact screenshots matched"


def validate(kind, files, since=0):
    paths = [Path(p).resolve(strict=True) for p in files]
    if len(set(paths)) != len(paths):
        raise ValueError("Use distinct evidence paths")
    if kind == "junit":
        paths = [f for p in paths for f in (sorted(p.glob("*.xml")) if p.is_dir() else [p])]
        if len(set(paths)) != len(paths):
            raise ValueError("Repeated JUnit report")
        inputs = current = paths
    else:
        if len(paths) != 2 or paths[0].samefile(paths[1]):
            raise ValueError("Supply a separate baseline and current result")
        if kind == "visual":
            current = sorted(paths[1].glob("*.png"))
            inputs = sorted(paths[0].glob("*.png")) + current
        else:
            inputs, current = paths, paths[1:]
    for path in current:
        if path.stat().st_mtime_ns < since:
            raise ValueError(f"{path.name} predates the review snapshot. Rerun the affected check.")
    signature = sha256()
    for path in inputs:
        signature.update(path.name.encode("utf-8") + b"\0" + digest(path).encode("ascii"))
    result = {"junit": junit, "visual": visual, "performance": performance}[kind](paths)
    return {"digest": signature.hexdigest(), "summary": result, "files": [str(Path(p).resolve()) for p in files]}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=["visual", "junit", "performance"])
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    try:
        print(validate(args.kind, args.files)["summary"])
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"Evidence rejected: {exc}")
