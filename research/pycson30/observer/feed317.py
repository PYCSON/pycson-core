"""Read-only 13-collection StatTrak sample, sharing 3.16's transport budget.

The catalogue supplies physical ranges only. Multiple grades of a result are
alternative exits and must never be treated as different possible outcomes.
"""
import json
from pathlib import Path

import feed316

MW, FT, WW, BS = 1, 2, 3, 4

# Keep an inexpensive observed title in every family. Extra slots include
# low-wear complements for Dreams & Nightmares, and alternate Gallery/Danger
# Zone asks. Do not rotate the watch list between the paired observations.
_ASKS = {
    'Five-SeveN | Fowl Play': (BS,),
    'AUG | Death by Puppy': (FT,),
    'FAMAS | Djinn': (BS,),
    'UMP-45 | Momentum': (FT,),
    'MP5-SD | Phosphor': (BS,),
    'Dual Berettas | Melondrama': (MW, FT, BS),
    'MP7 | Abyssal Apparition': (MW,),
    'XM1014 | Entombed': (WW,),
    'UMP-45 | Neo-Noir': (BS, WW),
    'P90 | Shallow Grave': (WW, BS),
    'XM1014 | Incinegator': (BS,),
    'P250 | Visions': (BS,),
    # Keep a low normalized wear path to Minimal Wear Head Shot.
    'UMP-45 | Wild Child': (MW, WW),
    'XM1014 | XOXO': (BS,),
    'CZ75-Auto | Xiangliu': (FT,),
}

# Always include both possible outputs of each family. Explicit order
# keeps Gallery + Danger Zone + CS20 together in the first public batch.
_BIDS = {
    'Glock-18 | Gold Toof': (FT, WW),
    'M4A1-S | Vaporwave': (FT, MW),
    'AK-47 | Asiimov': (FT, WW),
    'AWP | Neo-Noir': (FT,),
    'AWP | Wildfire': (FT, WW),
    'FAMAS | Commemoration': (FT,),
    'M4A4 | Buzz Kill': (FT,),
    'SSG 08 | Dragonfire': (MW, FT),
    'M4A1-S | Cyrex': (MW, FT),
    'P90 | Asiimov': (FT,),
    'AK-47 | Head Shot': (FT, MW),
    'M4A4 | Temukau': (FT, MW),
    'AWP | Chromatic Aberration': (FT, MW),
    'USP-S | Printstream': (FT, MW, WW),
    'M4A1-S | Hyper Beast': (BS,),
    'MAC-10 | Neon Rider': (FT,),
    'AK-47 | Nightwish': (FT,),
    'MP9 | Starlight Protector': (FT,),
    'AK-47 | Legion of Anubis': (FT,),
    'Desert Eagle | Printstream': (WW,),
    'Five-SeveN | Angry Mob': (FT,),
    'M4A4 | The Emperor': (WW,),
    'M4A4 | In Living Color': (FT,),
    'USP-S | The Traitor': (FT,),
    'AK-47 | Bloodsport': (FT,),
    'USP-S | Neo-Noir': (FT,),
}


def _profile():
    catalog = json.loads(Path(__file__).with_name('scope316.json').read_text(encoding='utf8'))
    profile = {}
    for side, selected in (('inputs', _ASKS), ('outputs', _BIDS)):
        ranges = {name: (group, lo/100, hi/100) for group, record in catalog.items()
                  for name, lo, hi in record[side]}
        result = profile[side] = {}
        for name, grades in selected.items():
            group, lo, hi = ranges[name]
            for k in grades:
                a, b = feed316.engine.target.EDGES[k:k+2]
                title = f'StatTrak™ {name} ({feed316.engine.target.GRADES[k]})'
                if title in result or not max(a, lo) < min(b, hi):
                    raise ValueError('invalid 3.17 profile')
                result[title] = (group, lo, hi, k) if side == 'outputs' else (group, lo, hi)
    return profile


PROFILE = _profile()
INPUTS = tuple(PROFILE['inputs'])
OUTPUTS = tuple(PROFILE['outputs'])


class Feed(feed316.Feed):
    __slots__ = ()

    def __init__(self, key, stop, notify=lambda message: None):
        super().__init__(key, stop, notify, profile=PROFILE)
