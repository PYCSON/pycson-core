"""Skin catalog built from the ByMykel/CSGO-API skins.json (MIT). Weapon skins only (knives/gloves excluded)."""
from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

RARITY_MAP = {  # ByMykel rarity id -> engine tier code
    "rarity_common_weapon": "Con",
    "rarity_uncommon_weapon": "Ind",
    "rarity_rare_weapon": "Mil",
    "rarity_mythical_weapon": "Res",
    "rarity_legendary_weapon": "Cla",
    "rarity_ancient_weapon": "Cov",
}
TIERS = ("Con", "Ind", "Mil", "Res", "Cla", "Cov")
WEAR_NAMES = {"FN": "Factory New", "MW": "Minimal Wear", "FT": "Field-Tested", "WW": "Well-Worn", "BS": "Battle-Scarred"}
WEAR_BANDS = (("FN", 0.0, 0.07), ("MW", 0.07, 0.15), ("FT", 0.15, 0.38), ("WW", 0.38, 0.45), ("BS", 0.45, 1.0))


@dataclass(frozen=True)
class CatSkin:
    name: str            # market base name, e.g. "AK-47 | Redline"
    tier: str            # engine tier code
    collection: str
    min_float: float
    max_float: float
    stattrak: bool       # StatTrak version exists
    souvenir: bool       # Souvenir version exists

    def wears(self) -> list[str]:
        """Wears reachable inside this skin's float range."""
        out = []
        for code, lo, hi in WEAR_BANDS:
            if self.min_float < hi and self.max_float >= lo and not (code != "BS" and self.max_float == lo):
                out.append(code)
        return out

    def market_hash_name(self, wear: str, stattrak: bool = False, souvenir: bool = False) -> str:
        if stattrak and souvenir:
            raise ValueError("an item cannot be both StatTrak and Souvenir")
        prefix = "StatTrak™ " if stattrak else ("Souvenir " if souvenir else "")
        return prefix + f"{self.name} ({WEAR_NAMES[wear]})"


@dataclass
class Catalog:
    skins: list[CatSkin]
    source_sha256: str
    skipped: dict
    phased: frozenset = frozenset()   # names whose items come in Doppler-style phases (priced per phase)

    def by_collection_tier(self) -> dict[tuple[str, str], list[CatSkin]]:
        idx: dict[tuple[str, str], list[CatSkin]] = defaultdict(list)
        for s in self.skins:
            idx[(s.collection, s.tier)].append(s)
        return idx


# Not a real collection: a catch-all for Armory "Limited Edition" items. First real snapshot (2026-11-26) priced
# Desert Eagle | Heat Treated (Classified) FT at 5.5 while its only "Covert" peer AK-47 | Aphrodite FT is 78: a
# 10 x 5.5 -> 78 sure profit that the market would not leave open, so these items are treated as NOT usable in
# trade-ups (inferred from prices; user to confirm in game).
EXCLUDED_COLLECTIONS = frozenset({"Limited Edition Item"})


def load_catalog(path: str | Path) -> Catalog:
    raw = Path(path).read_bytes()
    data = json.loads(raw)
    skins, skipped = [], defaultdict(int)
    seen, phased = set(), set()
    for x in data:
        name = x.get("name", "")
        rid = (x.get("rarity") or {}).get("id")
        cols = x.get("collections") or []
        if name.startswith("★"):
            skipped["special_item"] += 1; continue
        if rid not in RARITY_MAP:
            skipped[f"rarity:{rid}"] += 1; continue
        if len(cols) != 1:
            skipped[f"collections:{len(cols)}"] += 1; continue
        if cols[0]["name"] in EXCLUDED_COLLECTIONS:
            skipped[f"excluded_collection:{cols[0]['name']}"] += 1; continue
        if x.get("min_float") is None or x.get("max_float") is None:
            skipped["missing_float"] += 1; continue
        if x.get("phase"):
            phased.add(name)
        if name in seen:
            skipped["duplicate_name"] += 1; continue
        seen.add(name)
        skins.append(CatSkin(name, RARITY_MAP[rid], cols[0]["name"], float(x["min_float"]), float(x["max_float"]),
                             bool(x.get("stattrak")), bool(x.get("souvenir"))))
    return Catalog(skins, hashlib.sha256(raw).hexdigest(), dict(skipped), frozenset(phased))
