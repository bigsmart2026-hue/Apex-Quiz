"""Performance-based Naija nickname tests."""
from app.arena.nicknames import (
    ALL_NAIJA_NICKNAMES,
    NAIJA_NICKNAME_TIERS,
    get_naija_nickname,
)


def test_catalogue_has_more_than_one_hundred_unique_names():
    assert len(ALL_NAIJA_NICKNAMES) >= 100
    assert len(ALL_NAIJA_NICKNAMES) == len(set(ALL_NAIJA_NICKNAMES))
    assert all(len(names) >= 20 for names in NAIJA_NICKNAME_TIERS.values())


def test_nicknames_reward_accuracy_speed_and_rank():
    tiers = NAIJA_NICKNAME_TIERS
    assert get_naija_nickname(accuracy_pct=100, avg_answer_sec=12) in tiers["legend"]
    assert get_naija_nickname(accuracy_pct=100, avg_answer_sec=5) in tiers["sharp"]
    assert (
        get_naija_nickname(
            accuracy_pct=70,
            avg_answer_sec=20,
            rank=1,
            player_count=4,
        )
        in tiers["legend"]
    )
    assert (
        get_naija_nickname(accuracy_pct=80, avg_answer_sec=15)
        in tiers["area_father"]
    )
    assert get_naija_nickname(accuracy_pct=80, avg_answer_sec=5) in tiers["sharp"]
    assert get_naija_nickname(accuracy_pct=65) in tiers["chop_life"]
    assert get_naija_nickname(accuracy_pct=45) in tiers["no_wahala"]
    assert get_naija_nickname(accuracy_pct=10) in tiers["sapa_survivor"]
    assert get_naija_nickname(accuracy_pct=0) in tiers["sapa_survivor"]


def test_nickname_assignment_is_deterministic():
    first = get_naija_nickname(accuracy_pct=88, avg_answer_sec=6, rank=2, player_count=5)
    second = get_naija_nickname(accuracy_pct=88, avg_answer_sec=6, rank=2, player_count=5)
    assert first == second
