export const NAIJA_NICKNAME_TIERS = {
  legend: [
    'Agu',
    'African Giant',
    'Obi',
    'Boss',
    'Ego',
    'Onye Nwe',
    'Iroko',
    'Lion of the Pack',
    'Undisputed',
    'Top Star',
    'Head Honcho',
    'Main Character',
    'Big Fish',
    'Legend',
    'Champion',
    'Vanguard',
    'Trailblazer',
    'Onye Ukwu',
    'Maestro',
    'Crown Jewel',
  ],
  sharp: [
    'Sharp Shooter',
    'Sniper',
    'Hit Maker',
    'Finisher',
    'Closer',
    'Goalgetter',
    'Playmaker',
    'Street Legend',
    'Ace',
    'Giant Killer',
    'Quick Silver',
    'Lightning',
    'Speed Demon',
    'Rapid Fire',
    'Hot Streak',
    'Correct Machine',
    'Answer Assassin',
    'Sharp Mind',
    'Brainy',
    'Quiz Naija',
  ],
  areaFather: [
    'Area Champion',
    'Street General',
    'Omo Oloja',
    'Landowner',
    'Agba Nla',
    'Agba Blue',
    'Agba',
    'Property Boss',
    'Territory Boss',
    'Local Champion',
    'Star of the Street',
    'Zonal Champion',
    'Ward Boss',
    'Area Leader',
    'Omo Eko',
    'Naija Legend',
    'Community Champion',
    'Block Leader',
    'Community Pillar',
    'Neighbourhood Star',
  ],
  chopLife: [
    'Chop Life',
    'Enjoyer',
    'Soft Life',
    'Cruise Master',
    'Vibe Machine',
    'Gbedu Master',
    'Party Starter',
    'Groove Rider',
    'Sweet Vibe',
    'Sweet Life',
    'Enjoyment Minister',
    'Palazzo',
    'Owambe Star',
    'Owambe Legend',
    'Jollof General',
    'Suya Master',
    'Jollof VIP',
    'Shayo Master',
    'Flex Master',
    'Weekend General',
  ],
  noWahala: [
    'No Wahala',
    'Cool Temper',
    'Easy Vibe',
    'Calm Down',
    'Gentle Soul',
    'Peace Maker',
    'Chill Master',
    'Lowkey',
    'Softly Softly',
    'Small But Mighty',
    'Try Hard',
    'Try Star',
    'Steady Stepper',
    'Average Star',
    'Average Legend',
    'Hustler',
    'Steady Hand',
    'Street Learner',
    'Rookie',
    'Upcoming',
  ],
  sapaSurvivor: [
    'Sapa Survivor',
    'Struggle Bus',
    'Last Card',
    'God Abeg',
    'E Go Better',
    'Next Time',
    'Better Luck',
    'Try Again',
    'Small Chance',
    'Hope Dealer',
    'Faithful Fan',
    'Comeback Kid',
    'Hustle Mode',
    'No Give Up',
    'Keep Pushing',
    'Underdog',
    'Dark Horse',
    'Late Bloomer',
    'Rising Star',
    "Beginner's Luck",
  ],
};

export const ALL_NAIJA_NICKNAMES = Object.values(NAIJA_NICKNAME_TIERS).flat();

export const NAIJA_NICKNAME_COUNT = ALL_NAIJA_NICKNAMES.length;

function pick(names, accuracy, averageSeconds, rank, playerCount) {
  const seed = Math.abs(
    accuracy * 31
    + Math.floor(averageSeconds * 10) * 17
    + (rank || 0) * 13
    + playerCount * 7,
  );
  return names[seed % names.length];
}

export function getNaijaNickname({
  accuracyPct = 0,
  avgAnswerSec = 0,
  rank = null,
  playerCount = 0,
} = {}) {
  const accuracy = Math.max(0, Math.min(100, Math.round(Number(accuracyPct) || 0)));
  const averageSeconds = Number(avgAnswerSec) || 0;
  const fast = averageSeconds > 0 && averageSeconds <= 8;

  let tier;
  if (rank === 1 && playerCount > 1 && accuracy >= 70) {
    tier = NAIJA_NICKNAME_TIERS.legend;
  } else if (accuracy >= 90) {
    tier = fast ? NAIJA_NICKNAME_TIERS.sharp : NAIJA_NICKNAME_TIERS.legend;
  } else if (accuracy >= 75) {
    tier = fast ? NAIJA_NICKNAME_TIERS.sharp : NAIJA_NICKNAME_TIERS.areaFather;
  } else if (accuracy >= 60) {
    tier = NAIJA_NICKNAME_TIERS.chopLife;
  } else if (accuracy >= 40) {
    tier = NAIJA_NICKNAME_TIERS.noWahala;
  } else {
    tier = NAIJA_NICKNAME_TIERS.sapaSurvivor;
  }

  return pick(tier, accuracy, averageSeconds, rank, playerCount);
}
