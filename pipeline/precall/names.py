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
miles mph year years month months day days time times driving drove drive attached document online internet google forum reddit facebook website others similar known widespread new brand summary listed above informed owners owner happening confirms confirm confirmed department smd filed notified stated advised""".split())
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


WRONG = re.compile(r"\b(leak\w*|fail\w*|stall\w*|shut\w*|stuck|stick\w*|sticky|crack\w*|broke\w*|break\w*|loss|lost|los(?:es|ing)|loose\w*|noise\w*|nois\w+|grind\w*|squeal\w*|squeak\w*|"
                   r"clunk\w*|vibrat\w*|shak\w*|shudder\w*|jerk\w*|hesitat\w*|surg\w*|explod\w*|shatter\w*|peel\w*|rust\w*|corro\w*|warp\w*|bubbl\w*|delaminat\w*|melt\w*|burn\w*|fire|smoke|smok\w*|"
                   r"smell\w*|odor|fumes|overheat\w*|dead|dies|died|drain\w*|freez\w*|froze\w*|black|blank|flicker\w*|deploy\w*|not|won't|wont|doesn't|didn't|cannot|can't|unable|never|without|inoperable|inoperative|"
                   r"malfunction\w*|misfir\w*|consum\w*|consumption|intrusion|contaminat\w*|dilut\w*|slip\w*|lurch\w*|roll\w*|jump\w*|lock(?:s|ed|ing)? up|stiff\w*|pull\w*|drift\w*|wander\w*|worn|wear|separat\w*|"
                   r"detach\w*|fell|falling|fall|unexpected\w*|random\w*|phantom|false|itself|unintended|sudden\w*|unavailable|defective|faulty|bad|hard|rough|slow\w*|low|high|swollen|swell\w*|blown|blew|burst|"
                   r"wobbl\w*|bounc\w*|sag\w*|sink\w*|spong\w*|soft|open\w*|unlatch\w*|unlock\w*|illuminat\w*|came on|comes on|stay\w* on|flash\w*|fault)\b")


PARTS = re.compile(r"\b(parts?|repair|remedy)\b.*\b(un)?available|recall (?:notice|notification|letter|repair)|parts distribution")
WAITING = "Waiting for recall parts"


def choose(options, vectors, centre, size, skip=(), used=()):
    """Closest to the case's average, leaning towards phrases many owners used and phrases that say what went wrong.
    skip: words of the car's own name, which say nothing about the fault. used: names its larger cases already have."""
    skip = set(skip)
    good = [i for i, (p, _) in enumerate(options) if not skip & set(p.split())]
    if not good:
        return None
    share = np.array([c for _, c in options]) / size
    wrong = np.array([bool(WRONG.search(p)) for p, _ in options])
    score = vectors @ centre + 0.05 * np.log1p(100 * share) + 0.14 * wrong
    ranked = [options[i][0] for i in sorted(good, key=lambda i: -score[i])]
    if PARTS.search(ranked[0]):
        return WAITING.lower()
    return next((p for p in ranked[:12] if p not in used and not PARTS.search(p)), ranked[0])


def tidy(phrase):
    for short, full in (("abs", "ABS"), ("srs", "SRS"), ("suv", "SUV"), ("awd", "AWD"), ("epb", "EPB"), ("rpm", "RPM"), ("tpms", "TPMS"),
                        ("egr", "EGR"), ("cvt", "CVT"), ("ac", "AC"), ("vin", "VIN"), ("led", "LED"), ("usb", "USB"), ("oem", "OEM")):
        phrase = re.sub(rf"\b{short}\b", full, phrase)
    return phrase[0].upper() + phrase[1:]
