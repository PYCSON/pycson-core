"""Three independent mixed-wear pools derived from the 3.13 schema."""
SETS = {'violet': {'group': 'Res_ST',
            'inputs': {'StatTrak™ UMP-45 | Scaffold (Battle-Scarred)': ('Spectrum', 0.0, 1.0),
                       'StatTrak™ UMP-45 | Scaffold (Well-Worn)': ('Spectrum', 0.0, 1.0),
                       'StatTrak™ XM1014 | Seasons (Field-Tested)': ('Spectrum', 0.0, 0.5),
                       'StatTrak™ MAG-7 | Praetorian (Field-Tested)': ('Wildfire', 0.0, 0.45),
                       'StatTrak™ Five-SeveN | Triumvirate (Field-Tested)': ('Wildfire', 0.0, 0.61),
                       'StatTrak™ SSG 08 | Parallax (Battle-Scarred)': ('Operation Broken Fang', 0.0, 1.0),
                       'StatTrak™ SSG 08 | Parallax (Well-Worn)': ('Operation Broken Fang', 0.0, 1.0),
                       'StatTrak™ Nova | Clear Polymer (Well-Worn)': ('Operation Broken Fang', 0.0, 1.0)},
            'outputs': {'StatTrak™ Five-SeveN | Fairy Tale (Battle-Scarred)': ('Operation Broken Fang', 0.02, 0.9, 4),
                        'StatTrak™ M4A4 | Cyber Security (Battle-Scarred)': ('Operation Broken Fang', 0.0, 0.98, 4),
                        'StatTrak™ USP-S | Monster Mashup (Field-Tested)': ('Operation Broken Fang', 0.0, 0.7, 2),
                        'StatTrak™ AWP | Fever Dream (Field-Tested)': ('Spectrum', 0.0, 0.55, 2),
                        'StatTrak™ CZ75-Auto | Xiangliu (Field-Tested)': ('Spectrum', 0.0, 0.56, 2),
                        'StatTrak™ M4A1-S | Decimator (Well-Worn)': ('Spectrum', 0.0, 0.85, 3),
                        'StatTrak™ AWP | Elite Build (Battle-Scarred)': ('Wildfire', 0.0, 1.0, 4),
                        'StatTrak™ Desert Eagle | Kumicho Dragon (Field-Tested)': ('Wildfire', 0.0, 0.76, 2),
                        'StatTrak™ Nova | Hyper Beast (Field-Tested)': ('Wildfire', 0.0, 0.6, 2),
                        'StatTrak™ Five-SeveN | Fairy Tale (Well-Worn)': ('Operation Broken Fang', 0.02, 0.9, 3),
                        'StatTrak™ M4A4 | Cyber Security (Well-Worn)': ('Operation Broken Fang', 0.0, 0.98, 3),
                        'StatTrak™ M4A1-S | Decimator (Field-Tested)': ('Spectrum', 0.0, 0.85, 2),
                        'StatTrak™ AWP | Elite Build (Well-Worn)': ('Wildfire', 0.0, 1.0, 3),
                        'StatTrak™ Five-SeveN | Fairy Tale (Field-Tested)': ('Operation Broken Fang', 0.02, 0.9, 2),
                        'StatTrak™ M4A4 | Cyber Security (Field-Tested)': ('Operation Broken Fang', 0.0, 0.98, 2),
                        'StatTrak™ AWP | Elite Build (Field-Tested)': ('Wildfire', 0.0, 1.0, 2)}},
 'pink': {'group': 'Cla_ST',
          'inputs': {'StatTrak™ UMP-45 | Neo-Noir (Battle-Scarred)': ('Gallery', 0.0, 1.0),
                     'StatTrak™ UMP-45 | Neo-Noir (Well-Worn)': ('Gallery', 0.0, 1.0),
                     'StatTrak™ MP5-SD | Phosphor (Battle-Scarred)': ('Danger Zone', 0.0, 0.8),
                     'StatTrak™ MP5-SD | Phosphor (Field-Tested)': ('Danger Zone', 0.0, 0.8),
                     'StatTrak™ Sawed-Off | Kiss♥Love (Battle-Scarred)': ('Recoil', 0.0, 1.0),
                     'StatTrak™ Sawed-Off | Kiss♥Love (Well-Worn)': ('Recoil', 0.0, 1.0),
                     'StatTrak™ Zeus x27 | Olympus (Battle-Scarred)': ('Kilowatt', 0.0, 0.67),
                     'StatTrak™ Zeus x27 | Olympus (Field-Tested)': ('Kilowatt', 0.0, 0.67)},
          'outputs': {'StatTrak™ AK-47 | Asiimov (Well-Worn)': ('Danger Zone', 0.05, 0.7, 3),
                      'StatTrak™ AWP | Neo-Noir (Field-Tested)': ('Danger Zone', 0.0, 0.5, 2),
                      'StatTrak™ Glock-18 | Gold Toof (Well-Worn)': ('Gallery', 0.0, 0.730496, 3),
                      'StatTrak™ M4A1-S | Vaporwave (Field-Tested)': ('Gallery', 0.0, 0.597321, 2),
                      'StatTrak™ AK-47 | Inheritance (Well-Worn)': ('Kilowatt', 0.0, 0.797346, 3),
                      'StatTrak™ AWP | Chrome Cannon (Battle-Scarred)': ('Kilowatt', 0.0, 1.0, 4),
                      'StatTrak™ AWP | Chromatic Aberration (Field-Tested)': ('Recoil', 0.0, 0.7, 2),
                      'StatTrak™ USP-S | Printstream (Battle-Scarred)': ('Recoil', 0.0, 0.85, 4),
                      'StatTrak™ AK-47 | Asiimov (Field-Tested)': ('Danger Zone', 0.05, 0.7, 2),
                      'StatTrak™ Glock-18 | Gold Toof (Field-Tested)': ('Gallery', 0.0, 0.730496, 2),
                      'StatTrak™ AK-47 | Inheritance (Field-Tested)': ('Kilowatt', 0.0, 0.797346, 2),
                      'StatTrak™ USP-S | Printstream (Well-Worn)': ('Recoil', 0.0, 0.85, 3),
                      'StatTrak™ AWP | Chrome Cannon (Field-Tested)': ('Kilowatt', 0.0, 1.0, 2),
                      'StatTrak™ USP-S | Printstream (Field-Tested)': ('Recoil', 0.0, 0.85, 2)}},
 'normal': {'group': 'Cla_Normal',
            'inputs': {'P90 | Deathgaze (Battle-Scarred)': ('Dead Hand', 0.0, 1.0),
                       'P90 | Deathgaze (Field-Tested)': ('Dead Hand', 0.0, 1.0),
                       'Sawed-Off | Kiss♥Love (Battle-Scarred)': ('Recoil', 0.0, 1.0),
                       'Sawed-Off | Kiss♥Love (Field-Tested)': ('Recoil', 0.0, 1.0),
                       'Glock-18 | Mirror Mosaic (Battle-Scarred)': ('Genesis', 0.0, 1.0),
                       'Glock-18 | Mirror Mosaic (Field-Tested)': ('Genesis', 0.0, 1.0),
                       'AWP | Duality (Field-Tested)': ('Revolution', 0.0, 0.8),
                       'UMP-45 | Wild Child (Field-Tested)': ('Revolution', 0.0, 1.0)},
            'outputs': {"AWP | Queen's Gambit (Field-Tested)": ('Dead Hand', 0.0, 1.0, 2),
                        'Glock-18 | Fully Tuned (Field-Tested)': ('Dead Hand', 0.0, 1.0, 2),
                        'AK-47 | The Oligarch (Field-Tested)': ('Genesis', 0.0, 1.0, 2),
                        'M4A4 | Full Throttle (Field-Tested)': ('Genesis', 0.0, 1.0, 2),
                        'AWP | Chromatic Aberration (Field-Tested)': ('Recoil', 0.0, 0.7, 2),
                        'USP-S | Printstream (Field-Tested)': ('Recoil', 0.0, 0.85, 2),
                        'AK-47 | Head Shot (Field-Tested)': ('Revolution', 0.0, 1.0, 2),
                        'M4A4 | Temukau (Field-Tested)': ('Revolution', 0.0, 0.8, 2),
                        "AWP | Queen's Gambit (Well-Worn)": ('Dead Hand', 0.0, 1.0, 3),
                        'Glock-18 | Fully Tuned (Well-Worn)': ('Dead Hand', 0.0, 1.0, 3),
                        'AK-47 | The Oligarch (Well-Worn)': ('Genesis', 0.0, 1.0, 3),
                        'M4A4 | Full Throttle (Well-Worn)': ('Genesis', 0.0, 1.0, 3),
                        'AK-47 | Head Shot (Well-Worn)': ('Revolution', 0.0, 1.0, 3),
                        "AWP | Queen's Gambit (Battle-Scarred)": ('Dead Hand', 0.0, 1.0, 4),
                        'Glock-18 | Fully Tuned (Battle-Scarred)': ('Dead Hand', 0.0, 1.0, 4),
                        'AK-47 | The Oligarch (Battle-Scarred)': ('Genesis', 0.0, 1.0, 4),
                        'M4A4 | Full Throttle (Battle-Scarred)': ('Genesis', 0.0, 1.0, 4),
                        'USP-S | Printstream (Well-Worn)': ('Recoil', 0.0, 0.85, 3),
                        'AK-47 | Head Shot (Battle-Scarred)': ('Revolution', 0.0, 1.0, 4),
                        'M4A4 | Temukau (Well-Worn)': ('Revolution', 0.0, 0.8, 3)}}}


def profile(name):
    """Keep the 3.14.9 controls unchanged. Only two ordinary input slots rotate."""
    if name in ('sw11','outers11','bravo11'):
        import spectrum314
        return spectrum314.profile(name)
    if name!='normal_alt':
        return SETS[name]
    base=SETS['normal']
    inputs=dict(base['inputs'])
    del inputs['AWP | Duality (Field-Tested)']
    del inputs['Sawed-Off | Kiss♥Love (Field-Tested)']
    inputs['P250 | Visions (Field-Tested)']=('Recoil',0.,.7)
    inputs['P2000 | Wicked Sick (Battle-Scarred)']=('Revolution',0.,1.)
    return dict(base,inputs=inputs)
