"""Conservative, tenant-scoped classification of archived call legs.

Only explicit route evidence can establish an IVR or staff outcome. An
answered CDR leg alone does not establish that a person answered.
"""
from collections import defaultdict
from datetime import datetime
from zoneinfo import ZoneInfo


def _value(row, key):
    return row.get(key) if hasattr(row, "get") else row[key]


def correlate(rows):
    """Assign roots from IDs and links within one already-scoped tenant set."""
    by_id = {_value(row, "leg_id"): row for row in rows}
    parent = {leg: leg for leg in by_id}

    def find(leg):
        while parent[leg] != leg:
            parent[leg] = parent[parent[leg]]
            leg = parent[leg]
        return leg

    for leg, row in by_id.items():
        for field in ("bridge_uuid", "originating_leg_uuid"):
            target = _value(row, field)
            if target is not None and target != leg:
                parent.setdefault(target,target)
                parent[find(leg)] = find(target)
    return [{**dict(row), "root_id": find(_value(row, "leg_id"))} for row in rows]


def summarize(rows, tz_name="UTC"):
    """Return per-call counts and a Monday-first, local-hour heat map.

    Rows must already be restricted to one server and domain. `root_id` is a
    verified correlation ID; when absent a leg remains a separate call.
    `route` is one of ivr, staff, or unknown, and `answered` is the CDR flag.
    """
    zone = ZoneInfo(tz_name)
    groups = defaultdict(list)
    for row in rows:
        leg = _value(row, "leg_id")
        root = _value(row, "root_id") or leg
        groups[root].append(row)
    counts = dict(incoming=0, staff_answered=0, ivr_exit=0,
                  unattended=0, unknown=0)
    heatmap = [[0 for _ in range(24)] for _ in range(7)]
    for legs in groups.values():
        inbound = [r for r in legs if _value(r, "direction") == "inbound"]
        if not inbound:
            continue
        started = min(_value(r, "started") for r in inbound)
        if not isinstance(started, datetime) or started.tzinfo is None:
            raise ValueError("Call start requires a timezone")
        local = started.astimezone(zone)
        heatmap[local.weekday()][local.hour] += 1
        counts["incoming"] += 1
        staff = [r for r in legs if _value(r, "route") == "staff"]
        ivr = [r for r in legs if _value(r, "route") == "ivr"]
        if any(_value(r, "answered") for r in staff):
            counts["staff_answered"] += 1
        elif staff and all(_value(r, "answered") is False for r in staff):
            counts["unattended"] += 1
        elif any(_value(r, "answered") for r in ivr) and all(_value(r, "route") in ("ivr", "unknown") for r in legs) and all(
                _value(r, "answered") is False for r in legs if _value(r, "route") == "unknown"):
            counts["ivr_exit"] += 1
        else:
            counts["unknown"] += 1
    return {**counts, "timezone": zone.key, "heatmap": heatmap}
