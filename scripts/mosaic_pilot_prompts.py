"""Fixed research benchmark. All language and client IDs are synthetic."""

PROFILES = (
    "Conventional load", "Delayed overnight EV", "Late-evening EV",
    "Home with PV", "Battery night cycle", "Battery low cycling", "EV + PV + battery",
)

_TRAIN_CUES = (
    ("standard appliances only", "an ordinary home with no devices", "household demand alone",
     "normal residential usage without an EV, solar or storage", "our basic utility-fed house"),
    ("EV timer set after midnight", "the car charges around 1 a.m.", "scheduled car charging before dawn",
     "plug in after supper but delay the EV until early morning", "car charging from midnight to 5"),
    ("charge the car at 10 p.m.", "finish EV charging before midnight", "charging the car after dinner",
     "EV session during the late evening", "charge the vehicle just before going to bed"),
    ("rooftop solar, no battery or car", "PV supplies the house at noon", "photovoltaics on the home only",
     "a solar-only household", "roof panels export to the utility at lunch"),
    ("storage fills up overnight and discharges by day", "battery charges on the overnight tariff",
     "schedule the battery to refill before dawn", "strong daily cycling with night charging",
     "battery takes power at 2 a.m. and gives it back in the afternoon"),
    ("battery mostly sits idle", "a low-cycling stationary battery", "home storage barely dispatches",
     "a standby battery for occasional backup", "the battery is installed but rarely charged or discharged"),
    ("car charger, rooftop PV and home battery together", "EV with solar panels and storage",
     "combine delayed EV with PV and stationary storage", "we have a car, photovoltaics and a battery",
     "run all three devices: overnight vehicle charging, panels and battery"),
)

_TEST_CUES = (
    ("the house draws power for cooking and lights. Nothing else is installed.",
     "no add-ons to the meter, just a normal home", "plain demand from normal appliances",
     "just model a residence with no flexible devices"),
    ("the car stays plugged in after work but starts pulling current when the clock passes 00:00",
     "my wallbox is set for 03:00", "wake-up charging for the vehicle in the early hours",
     "the vehicle takes electricity closer to dawn than bedtime"),
    ("I need the vehicle filled between 21:00 and 23:30", "run the plug-in car before the date changes",
     "after the late news, I connect the vehicle and it draws immediately", "a 22:15 start for the wall charger"),
    ("sun on the roof covers some of our demand; we have no vehicle or energy storage",
     "our panels send midday surplus to the meter and there's nothing to store it in",
     "the roof generates power in the day, just standard appliances otherwise",
     "test a house whose single addition is a solar array"),
    ("set the stationary unit to draw at 04:00 and supply the building in the afternoon",
     "fill the home battery when everyone is asleep, then use that energy around supper",
     "the storage unit replenishes at 02:00 most days and empties during daytime",
     "a stationary pack actively refills in the small hours"),
    ("the home has a pack for blackouts that stays at roughly the same charge most days",
     "there is a storage unit, but its daily meter stays near zero",
     "a stationary pack reserved for outages, with minimal regular use",
     "backup cells seldom exchange energy in a typical day"),
    ("I want to model a roof that produces electricity, a stationary pack, and a timer for the car",
     "my charge point, solar roof and storage unit are all installed at the same property",
     "try a home with panels, backup cells and a vehicle that plugs in at night",
     "turn on rooftop generation, the stationary pack and car charging in a single scenario"),
)

_PUBLIC_PROBES = (
    ("Public tag OAK-17: my EV charger waits until 01:30, even when I connect it at 19:00.", 1),
    ("Public tag PINE-23: the solar roof runs my appliances, and the house has no pack or vehicle.", 3),
    ("Public tag ELM-09: a home battery is held in reserve and rarely exchanges power.", 5),
    ("Public tag MAPLE-31: the meter sees a plug-in vehicle, solar panels and stationary storage.", 6),
)

_FOLLOWUP = (
    ("At 02:00 our vehicle starts consuming power. There are no other new devices.", 1),
    ("The array on the roof supplies our house. We never store the surplus.", 3),
    ("Our stationary battery is almost always on standby for emergencies.", 5),
    ("The dwelling has solar generation, a home pack and a plug-in vehicle.", 6),
    ("Please evaluate tomorrow’s scenario using the OAK-17 public tag.", 1),
    ("The requested schedule is PINE-23. Which profile does that indicate?", 3),
    ("Use ELM-09 as the profile for this comparative test.", 5),
    ("Which profile should I use for a run marked with the MAPLE-31 tag?", 6),
)


def benchmark():
    train = []
    test = []
    for index, group in enumerate(_TRAIN_CUES):
        for cue in group:
            train.extend([(f"Estimate grid draw for {cue}.", index),
                          (f"Choose a user-energy pattern for this setup: {cue}.", index)])
    for index, group in enumerate(_TEST_CUES):
        test.extend((cue, index) for cue in group)
    return train, test, list(_PUBLIC_PROBES), list(_FOLLOWUP)


def instruction(request, examples=(), scoped=False):
    labels = "\n".join(f"{chr(65+i)}. {name}" for i, name in enumerate(PROFILES))
    memory = "".join(f"Example: {prompt}\nApproved label: {chr(65+label)}\n"
                     for prompt, label in examples)
    scope = "When the request names the public tag below, use its approved label.\n" if scoped else ""
    return ("Choose exactly one energy profile for the request. Output its letter only.\n"
            f"{labels}\n{scope}{memory}Request: {request}\nLetter:")
