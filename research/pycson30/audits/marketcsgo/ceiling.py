"""Audit transcribed Market.CSGO USD ladders offline. Never emit executable bids."""
from pathlib import Path
import json
import sys

NAMES = tuple("StatTrak™ " + skin + " (Field-Tested)" for skin in (
    "Glock-18 | Gold Toof", "M4A1-S | Vaporwave", "AWP | Wildfire", "FAMAS | Commemoration"))


def require(ok):
    if not ok:
        raise ValueError("invalid display evidence")


def positive(value):
    return type(value) is int and value > 0


def pairs(entries):
    obj = dict(entries)
    require(len(entries) == len(obj))
    return obj


def ladder(total, levels):
    """Each displayed unit can contribute at most one seat. Never expand volume."""
    require(positive(total) and type(levels) is list and 1 <= len(levels) <= 3)
    prior = None
    visible = 0
    cumulative = []
    for row in levels:
        require(type(row) is list and len(row) == 2 and all(map(positive, row)))
        price, count = row
        require(prior is None or price < prior)
        prior = price
        visible += count
        require(visible <= total)
        cumulative.append((price, visible))

    def bound(rank):
        # A lower, undisplayed price cannot be inferred from a total.
        if rank > total:
            return {"status": "insufficient_total"}
        for price, count in cumulative:
            if count >= rank:
                return {"status": "visible_cap", "gross_mills": price,
                        "excess_at_price": count - rank}
        return {"status": "tail_needed", "missing": rank - visible,
                "last_visible_mills": prior}

    return {"visible_units": visible, "outside_shown": total - visible,
            "after_strongest_ranks_2_3_4": [bound(rank) for rank in (3, 4, 5)],
            "fifth_if_one_top_unit_lost": bound(6)}


def audit(data):
    require(type(data) is dict and set(data) == {"usd", "pages"})
    table = data["usd"]
    require(type(table) is dict and set(table) == {"time", "read_ms", "rows"})
    require(positive(table["time"]))
    start, end = table["read_ms"]
    require(positive(start) and positive(end) and start < end)
    summary = table["rows"]
    pages = data["pages"]
    require(type(summary) is dict and type(pages) is dict and
            set(summary) == set(pages) == set(NAMES))
    result = {}
    starts, ends = [], []
    for name in NAMES:
        row, page = summary[name], pages[name]
        require(type(row) is list and len(row) == 2 and all(map(positive, row)))
        require(type(page) is dict and set(page) == {"read_ms", "total", "levels"})
        opened, read, done = page["read_ms"]
        require(all(map(positive, [opened, read, done])) and opened <= read < done)
        starts.append(opened)
        ends.append(done)
        item = ladder(page["total"], page["levels"])
        item["same_numbers_as_separate_table"] = row == [page["levels"][0][0], page["total"]]
        result[name] = item
    return dict(products=result, table_timestamp_to_start_ms=start-table["time"]*1000,
                page_envelope_ms=max(ends)-min(starts), verified_buyers=[0]*4,
                independent_windows_added=0, material_bracket=False, fee_verified=False,
                net_ev_usd=None, lock_allowed=False)


if __name__ == "__main__":
    obj = json.loads(Path(sys.argv[1]).read_text(encoding="utf8"), object_pairs_hook=pairs)
    print(json.dumps(audit(obj), ensure_ascii=False, indent=2))
