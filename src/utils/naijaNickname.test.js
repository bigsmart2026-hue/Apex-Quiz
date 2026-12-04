import { describe, it, expect } from 'vitest';
import {
  ALL_NAIJA_NICKNAMES,
  NAIJA_NICKNAME_TIERS,
  getNaijaNickname,
} from './naijaNickname';

describe('getNaijaNickname', () => {
  it('has more than one hundred unique Naija nicknames', () => {
    expect(ALL_NAIJA_NICKNAMES.length).toBeGreaterThanOrEqual(100);
    expect(new Set(ALL_NAIJA_NICKNAMES).size).toBe(ALL_NAIJA_NICKNAMES.length);
    Object.values(NAIJA_NICKNAME_TIERS).forEach((names) => {
      expect(names.length).toBeGreaterThanOrEqual(20);
    });
  });

  it('rewards accuracy, speed, and first place', () => {
    const tiers = NAIJA_NICKNAME_TIERS;
    expect(tiers.legend).toContain(
      getNaijaNickname({ accuracyPct: 100, avgAnswerSec: 12 }),
    );
    expect(tiers.sharp).toContain(
      getNaijaNickname({ accuracyPct: 100, avgAnswerSec: 5 }),
    );
    expect(tiers.legend).toContain(getNaijaNickname({
      accuracyPct: 70,
      avgAnswerSec: 20,
      rank: 1,
      playerCount: 4,
    }));
    expect(tiers.areaFather).toContain(
      getNaijaNickname({ accuracyPct: 80, avgAnswerSec: 15 }),
    );
    expect(tiers.sharp).toContain(
      getNaijaNickname({ accuracyPct: 80, avgAnswerSec: 5 }),
    );
    expect(tiers.chopLife).toContain(getNaijaNickname({ accuracyPct: 65 }));
    expect(tiers.noWahala).toContain(getNaijaNickname({ accuracyPct: 45 }));
    expect(tiers.sapaSurvivor).toContain(getNaijaNickname({ accuracyPct: 10 }));
  });

  it('handles missing and out-of-range inputs', () => {
    expect(NAIJA_NICKNAME_TIERS.sapaSurvivor).toContain(getNaijaNickname());
    expect(NAIJA_NICKNAME_TIERS.legend).toContain(
      getNaijaNickname({ accuracyPct: 140 }),
    );
    expect(NAIJA_NICKNAME_TIERS.sapaSurvivor).toContain(
      getNaijaNickname({ accuracyPct: -20 }),
    );
  });

  it('assigns the same nickname for identical performance', () => {
    const stats = { accuracyPct: 88, avgAnswerSec: 6, rank: 2, playerCount: 5 };
    expect(getNaijaNickname(stats)).toBe(getNaijaNickname(stats));
  });
});
