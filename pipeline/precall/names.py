"""Name each case with a phrase its own owners used, picked by how well it stands for the whole case."""
import re
from collections import Counter

import numpy as np

STOP = set("""a an the and or but if of to in on at by for from with as is was were are be been being it its this that these those i my me we our
you your he she they their his her them there here had has have having do does did will would could should can may might not no so very just also then than
when while after before again once all any some each which who what where why how out up down over under into about because due only own same more most
said says told stated states now still get got went going go came come take took taken made make see seen like one two three car vehicle truck suv van contact
consumer owner dealer dealership mechanic manufacturer ford toyota honda nissan chevrolet chevy gm gmc dodge jeep chrysler ram kia hyundai bmw audi volkswagen vw
subaru mazda lexus mercedes tesla cadillac buick lincoln acura infiniti volvo pontiac saturn mercury problem issue failure incident recall nhtsa campaign number
miles mph year years month months day days time times driving drove drive""".split())
WORD = re.compile(r"[a-z][a-z'-]+|\d+")
EDGE = STOP | set("cause causes caused causing seems appears started starts start began begins suddenly without completely".split())


def phrases(texts, least=3, most=60):
    """Phrases of 2-5 words used by several owners, most common first."""
    seen = Counter()
    for value in texts:
        mine = set()
        for clause in re.split(r"[.,;:!?()\[\]/\n\"]+", value.lower()):
            words = WORD.findall(clause)
            for n in range(2, 6):
                for i in range(len(words) - n + 1):
                    part = words[i:i + n]
                    if part[0] in EDGE or part[-1] in EDGE or part[-1].isdigit() or part[0].isdigit():
                        continue
                    mine.add(" ".join(part))
        seen.update(mine)
    floor = max(least, int(len(texts) * 0.004))
    good = [(p, c) for p, c in seen.items() if c >= floor]
    return sorted(good, key=lambda x: (-x[1] * (1 + .25 * x[0].count(" ")), x[0]))[:most]


def choose(options, vectors, centre, size):
    """Closest to the case's average, with a small push towards phrases many owners used."""
    if not options:
        return None
    share = np.array([c for _, c in options]) / size
    score = vectors @ centre + 0.05 * np.log1p(100 * share)
    return options[int(score.argmax())][0]


def tidy(phrase):
    for short, full in (("abs", "ABS"), ("srs", "SRS"), ("suv", "SUV"), ("awd", "AWD"), ("epb", "EPB"), ("rpm", "RPM"), ("tpms", "TPMS"),
                        ("egr", "EGR"), ("cvt", "CVT"), ("ac", "AC"), ("vin", "VIN"), ("led", "LED"), ("usb", "USB"), ("oem", "OEM")):
        phrase = re.sub(rf"\b{short}\b", full, phrase)
    return phrase[0].upper() + phrase[1:]
