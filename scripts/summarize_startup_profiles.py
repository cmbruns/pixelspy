"""
Summarize startup-profile JSON files from repeated launches.

Usage: python scripts/summarize_startup_profiles.py profile-1.json ...

The first profile is reported separately (cold-ish: first launch in a
fresh VM / after install); the rest are warm launches, summarized by
min and median per waypoint.  Min is the least noisy estimator on a
shared-CPU CI runner.
"""

import json
import statistics
import sys


def load_profiles(paths):
    profiles = []
    for path in paths:
        with open(path, encoding="utf-8") as fh:
            profiles.append(json.load(fh))
    return profiles


def summarize(profiles):
    """Return (waypoint_names, {name: (cold_ms, warm_min_ms, warm_median_ms)})."""
    names = []
    for profile in profiles:
        for waypoint in profile["waypoints"]:
            if waypoint["name"] not in names:
                names.append(waypoint["name"])
    summary = {}
    for name in names:
        offsets = []
        for profile in profiles:
            for waypoint in profile["waypoints"]:
                if waypoint["name"] == name:
                    offsets.append(waypoint["offset_ms"])
                    break
            else:
                offsets.append(None)
        cold = offsets[0] if offsets else None
        warm = [o for o in offsets[1:] if o is not None]
        summary[name] = (
            cold,
            min(warm) if warm else None,
            statistics.median(warm) if warm else None,
        )
    return names, summary


def main(argv):
    profiles = load_profiles(argv[1:])
    if not profiles:
        print("No profiles given.", file=sys.stderr)
        return 2
    names, summary = summarize(profiles)
    print(f"{'waypoint':38s} {'cold ms':>10s} {'warm min':>10s} {'warm med':>10s}")
    for name in names:
        cold, warm_min, warm_median = summary[name]
        def fmt(value):
            return f"{value:10.1f}" if value is not None else f"{'--':>10s}"
        print(f"{name:38s} {fmt(cold)} {fmt(warm_min)} {fmt(warm_median)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
