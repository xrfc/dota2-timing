"""Project authenticated in-memory carry_case_links.local_review edges for one UI action.

No joins between casebooks occur here. The caller verifies all receipts and the
complete #103 audit before making ANY edges available. Never serve the full list.
"""


def links_for(edges, layer, case, *, revealed=False, access=False, second=None, target=None):
    """One revealed source at a time. Access context needs an explicit retrospective action.

    These flags describe the UI lifecycle. They are not authentication credentials
    and must never be used as a claim that a bookmark proves a prior reveal.
    """
    if layer not in ("wave", "knife", "window", "arrival"):
        raise ValueError("Unknown opening layer")
    if revealed is not True:
        return []
    rows = []
    for knife, parent, anchor, t, uid, stages in edges:
        if (layer == "wave" and case == parent) or (layer == "knife" and case == knife):
            same = "wave_anchor_target" in stages
            if not same and (
                "access_actor" not in stages or layer == "knife" and access is not True
            ):
                continue
            row = {
                "case": knife if layer == "wave" else parent,
                "second": t if layer == "wave" else anchor,
                "relation": "same_anchor" if same else "in_access_window",
            }
            # Only a revealed parent or an explicit post-hoc request from the
            # decision can open a window. It still has a separate reveal.
            if "window_target" in stages and (layer == "wave" or access is True):
                row["window_target"] = uid
                if layer == "knife":
                    row["window_second"] = t
            rows.append(row)
        elif (
            layer in ("window", "arrival")
            and parent == case
            and type(second) is int
            and second == t
            and target == uid
            and "window_target" in stages
        ):
            tick = "arrival_tick" in stages
            if layer == "window" or tick:
                rows.append(dict(case=knife, second=t, relation="same_target", tick_verified=tick))
    return sorted(rows, key=lambda r: (r["second"], r["case"]))


def example(cases, links, lookup):
    """First verified round trip in the original catalog order. Never rank by outcomes."""
    for source, entry in cases["single"].items():
        for row in lookup("single", source, access=True):
            if row["relation"] != "in_access_window" or "window_target" not in row:
                continue
            parent, second, target = row["case"], row["window_second"], row["window_target"]
            if (
                parent not in cases["wave"]
                or parent not in cases["window"]
                or second != entry["t"]
                or parent not in links
            ):
                raise ValueError("Unknown window for example")
            if [second, target] not in links[parent]["targets"]:
                continue

            expected = dict(case=source, second=second, relation="same_target", tick_verified=True)
            if parent in cases["arrival"] and all(
                expected in lookup(layer, parent, second=second, target=target)
                for layer in ("window", "arrival")
            ):
                return source
    raise ValueError("No verified eight-second opening example")
