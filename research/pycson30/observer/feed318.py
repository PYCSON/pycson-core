"""Fixed focus list. Same 20 ask / 37 bid titles as 3.17 by count."""
import feed316
import feed317
import fit317

def profile():
    inputs=dict(feed317.PROFILE['inputs'])
    for title in ('Five-SeveN | Fowl Play (Battle-Scarred)',
                  'Dual Berettas | Melondrama (Battle-Scarred)',
                  'MP7 | Abyssal Apparition (Minimal Wear)',
                  'UMP-45 | Wild Child (Well-Worn)'):
        del inputs['StatTrak™ '+title]
    for title in ('Five-SeveN | Fowl Play (Field-Tested)',
                  'Sawed-Off | Wasteland Princess (Field-Tested)',
                  'P90 | Shallow Grave (Field-Tested)',
                  'FAMAS | Rapid Eye Movement (Minimal Wear)'):
        n='StatTrak™ '+title
        inputs[n]=fit317.ST['inputs'][n]
    return dict(inputs=inputs,outputs=dict(feed317.PROFILE['outputs']))

PROFILE=profile()
INPUTS=tuple(PROFILE['inputs'])
OUTPUTS=tuple(PROFILE['outputs'])


class Feed(feed316.Feed):
    __slots__=()

    def __init__(self,key,stop,notify=lambda message: None):
        super().__init__(key,stop,notify,profile=PROFILE)
