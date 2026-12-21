"""Read-only review of release snapshots. This module never writes to GitHub."""

import re


def pending(snapshot, current, reviewed, *, verified):
    """Return remaining reviewed pre-2.0 IDs, stopping on any inventory drift.

    A snapshot is keyed by numeric Release ID, not by tag. Missing reviewed
    entries are already completed. A tag alone never creates a candidate.
    """
    if not verified:
        raise ValueError("verify the public 2.0.0 downloads first")
    if not any(r["tag_name"] == "v2.0.0" and not r["draft"] and not r["prerelease"]
               for r in current.values()):
        raise ValueError("public stable release missing")
    if current.keys() - snapshot.keys() or snapshot.keys() - current.keys() - reviewed:
        raise ValueError("release inventory changed")
    if any(snapshot[key] != record for key, record in current.items()):
        raise ValueError("review changed releases or assets again")
    for key in reviewed:
        if key not in snapshot or not re.fullmatch(r"v[01]\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?",
                                                   snapshot[key]["tag_name"]):
            raise ValueError(f"unrecognized or protected release: {key}")
    return sorted(reviewed & current.keys())
