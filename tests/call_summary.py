"""Synthetic, identifier-free checks for distinct-call reporting."""
from datetime import datetime, timezone

from app.call_summary import correlate, summarize


def leg(ident, root, hour, direction="inbound", route="unknown", answered=False):
    return dict(leg_id=ident, root_id=root, started=datetime(2026, 12, 7, hour,
                tzinfo=timezone.utc), direction=direction, route=route, answered=answered)


def run():
    rows = [
        leg(1, 1, 15, route="ivr", answered=True),
        leg(2, 1, 15, direction="local", route="staff", answered=True),
        leg(3, 3, 16, route="ivr", answered=True),
        leg(4, 4, 17, route="ivr", answered=True),
        leg(5, 4, 17, direction="local", route="staff"),
        leg(6, 6, 18, answered=True),
        leg(7, 7, 19, direction="outbound", route="staff", answered=True),
    ]
    result = summarize(rows, "America/Toronto")
    assert {k: result[k] for k in ("incoming", "staff_answered", "ivr_exit",
            "unattended", "unknown")} == dict(incoming=4, staff_answered=1,
            ivr_exit=1, unattended=1, unknown=1)
    assert result["heatmap"][0][10:14] == [1, 1, 1, 1]
    assert sum(map(sum, result["heatmap"])) == result["incoming"]
    assert summarize([])["incoming"] == 0
    assert summarize([leg(8, 8, 15, route="ivr")])["unknown"] == 1
    # The same UTC hour can land on a different local weekday.
    shifted = summarize([dict(leg(9, 9, 0), started=datetime(2026, 12, 7, 0,
                         tzinfo=timezone.utc))], "America/Toronto")
    assert shifted["heatmap"][6][19] == 1
    linked = [dict(leg(10, None, 15, route="ivr", answered=True),
                   bridge_uuid=11, originating_leg_uuid=None),
              dict(leg(11, None, 15, direction="local", route="staff", answered=True),
                   bridge_uuid=None, originating_leg_uuid=10),
              dict(leg(12, None, 15, route="unknown"),
                   bridge_uuid=999, originating_leg_uuid=None)]
    correlated = correlate(linked)
    assert correlated[0]["root_id"] == correlated[1]["root_id"]
    assert correlated[2]["root_id"] != correlated[0]["root_id"]
    shared = correlate([dict(leg(13, None, 15),bridge_uuid=None,originating_leg_uuid=999),
                        dict(leg(14, None, 15),bridge_uuid=None,originating_leg_uuid=999)])
    assert shared[0]["root_id"] == shared[1]["root_id"]
    assert summarize(correlated)["incoming"] == 2
    try:
        summarize([dict(rows[0], started=datetime(2026, 12, 7, 15))])
    except ValueError:
        pass
    else:
        raise AssertionError("Naive timestamps must be rejected")
    print("PASS distinct inbound calls, conservative outcomes and local heat map")


if __name__ == "__main__":
    run()
