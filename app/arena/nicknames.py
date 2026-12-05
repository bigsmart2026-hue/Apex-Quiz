"""Performance-based Naija nicknames shared by Arena results."""
import math

LEGEND_NAMES = (
    "Agu",
    "African Giant",
    "Obi",
    "Boss",
    "Ego",
    "Onye Nwe",
    "Iroko",
    "Lion of the Pack",
    "Undisputed",
    "Top Star",
    "Head Honcho",
    "Main Character",
    "Big Fish",
    "Legend",
    "Champion",
    "Vanguard",
    "Trailblazer",
    "Onye Ukwu",
    "Maestro",
    "Crown Jewel",
)

SHARP_NAMES = (
    "Sharp Shooter",
    "Sniper",
    "Hit Maker",
    "Finisher",
    "Closer",
    "Goalgetter",
    "Playmaker",
    "Street Legend",
    "Ace",
    "Giant Killer",
    "Quick Silver",
    "Lightning",
    "Speed Demon",
    "Rapid Fire",
    "Hot Streak",
    "Correct Machine",
    "Answer Assassin",
    "Sharp Mind",
    "Brainy",
    "Quiz Naija",
)

AREA_FATHER_NAMES = (
    "Area Champion",
    "Street General",
    "Omo Oloja",
    "Landowner",
    "Agba Nla",
    "Agba Blue",
    "Agba",
    "Property Boss",
    "Territory Boss",
    "Local Champion",
    "Star of the Street",
    "Zonal Champion",
    "Ward Boss",
    "Area Leader",
    "Omo Eko",
    "Naija Legend",
    "Community Champion",
    "Block Leader",
    "Community Pillar",
    "Neighbourhood Star",
)

CHOP_LIFE_NAMES = (
    "Chop Life",
    "Enjoyer",
    "Soft Life",
    "Cruise Master",
    "Vibe Machine",
    "Gbedu Master",
    "Party Starter",
    "Groove Rider",
    "Sweet Vibe",
    "Sweet Life",
    "Enjoyment Minister",
    "Palazzo",
    "Owambe Star",
    "Owambe Legend",
    "Jollof General",
    "Suya Master",
    "Jollof VIP",
    "Shayo Master",
    "Flex Master",
    "Weekend General",
)

NO_WAHALA_NAMES = (
    "No Wahala",
    "Cool Temper",
    "Easy Vibe",
    "Calm Down",
    "Gentle Soul",
    "Peace Maker",
    "Chill Master",
    "Lowkey",
    "Softly Softly",
    "Small But Mighty",
    "Try Hard",
    "Try Star",
    "Steady Stepper",
    "Average Star",
    "Average Legend",
    "Hustler",
    "Steady Hand",
    "Street Learner",
    "Rookie",
    "Upcoming",
)

SAPA_SURVIVOR_NAMES = (
    "Sapa Survivor",
    "Struggle Bus",
    "Last Card",
    "God Abeg",
    "E Go Better",
    "Next Time",
    "Better Luck",
    "Try Again",
    "Small Chance",
    "Hope Dealer",
    "Faithful Fan",
    "Comeback Kid",
    "Hustle Mode",
    "No Give Up",
    "Keep Pushing",
    "Underdog",
    "Dark Horse",
    "Late Bloomer",
    "Rising Star",
    "Beginner's Luck",
)

NAIJA_NICKNAME_TIERS = {
    "legend": LEGEND_NAMES,
    "sharp": SHARP_NAMES,
    "area_father": AREA_FATHER_NAMES,
    "chop_life": CHOP_LIFE_NAMES,
    "no_wahala": NO_WAHALA_NAMES,
    "sapa_survivor": SAPA_SURVIVOR_NAMES,
}

ALL_NAIJA_NICKNAMES = tuple(
    name for names in NAIJA_NICKNAME_TIERS.values() for name in names
)

CHAMPION = LEGEND_NAMES[0]
SHARP = SHARP_NAMES[0]
AREA_FATHER = AREA_FATHER_NAMES[0]
CHOP_LIFE = CHOP_LIFE_NAMES[0]
NO_WAHALA = NO_WAHALA_NAMES[0]
SAPA_SURVIVOR = SAPA_SURVIVOR_NAMES[0]


def _pick(
    names: tuple[str, ...],
    *,
    accuracy: int,
    average_seconds: float,
    rank: int | None,
    player_count: int,
) -> str:
    seed = abs(
        accuracy * 31
        + int(average_seconds * 10) * 17
        + (rank or 0) * 13
        + player_count * 7
    )
    return names[seed % len(names)]


def get_naija_nickname(
    *,
    accuracy_pct: float = 0,
    avg_answer_sec: float = 0,
    rank: int | None = None,
    player_count: int = 0,
) -> str:
    raw_accuracy = float(accuracy_pct or 0)
    accuracy = max(0, min(100, int(math.floor(raw_accuracy + 0.5))))
    average_seconds = float(avg_answer_sec or 0)
    fast = 0 < average_seconds <= 8

    if rank == 1 and player_count > 1 and accuracy >= 70:
        tier = LEGEND_NAMES
    elif accuracy >= 90:
        tier = SHARP_NAMES if fast else LEGEND_NAMES
    elif accuracy >= 75:
        tier = SHARP_NAMES if fast else AREA_FATHER_NAMES
    elif accuracy >= 60:
        tier = CHOP_LIFE_NAMES
    elif accuracy >= 40:
        tier = NO_WAHALA_NAMES
    else:
        tier = SAPA_SURVIVOR_NAMES

    return _pick(
        tier,
        accuracy=accuracy,
        average_seconds=average_seconds,
        rank=rank,
        player_count=player_count,
    )


__all__ = [
    "get_naija_nickname",
    "NAIJA_NICKNAME_TIERS",
    "ALL_NAIJA_NICKNAMES",
]
