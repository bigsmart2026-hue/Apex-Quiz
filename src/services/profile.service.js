import {
  doc, getDoc, runTransaction, setDoc, updateDoc, serverTimestamp, collection,
} from 'firebase/firestore';
import { db } from './firebase.config';
import {
  USERS_COLLECTION,
  PUBLIC_PROFILES_COLLECTION,
  ATTEMPTS_COLLECTION,
  DAILY_ATTEMPTS_COLLECTION,
} from '../utils/constants';
import { toDateKey, isYesterday, getWeekStartKey, weekChanged } from '../utils/dates';
import {
  DEFAULT_PROFILE, computeQuizXp, getLevel, getLevelName, getAccuracy,
  checkLevelUnlock,
} from '../utils/progression';
import { evaluateNewAchievements } from '../utils/achievements';
import { getNaijaNickname } from '../utils/naijaNickname';

// ---- Local-guest persistence (used when Firebase is not configured) ----
const LOCAL_PROFILE_KEY = 'apex-quiz-local-profile';
const LOCAL_ATTEMPTS_KEY = 'apex-quiz-local-attempts';

function readLocalProfile() {
  try {
    const raw = localStorage.getItem(LOCAL_PROFILE_KEY);
    if (raw) return { ...DEFAULT_PROFILE, ...JSON.parse(raw) };
  } catch {
    // corrupted storage — start fresh
  }
  return { ...DEFAULT_PROFILE };
}

function writeLocalProfile(profile) {
  try {
    localStorage.setItem(LOCAL_PROFILE_KEY, JSON.stringify(profile));
  } catch {
    // storage unavailable — keep in-memory only
  }
}

function readLocalAttempts() {
  try {
    return JSON.parse(localStorage.getItem(LOCAL_ATTEMPTS_KEY) || '{}');
  } catch {
    return {};
  }
}

function writeLocalAttempts(attempts) {
  try {
    localStorage.setItem(LOCAL_ATTEMPTS_KEY, JSON.stringify(attempts));
  } catch {
    // ignore
  }
}

/**
 * Public leaderboard data never includes email or private progress fields.
 * XP remains a client-written value today, so the backend subscription tier
 * stays the source of truth for premium access.
 */
const publicProfileFields = (profile) => ({
  displayName: profile.displayName ?? 'User',
  photoURL: profile.photoURL ?? null,
  xp: Number(profile.xp) || 0,
  weeklyXp: Number(profile.weeklyXp) || 0,
  isPremium: profile.isPremium === true,
  lastSeen: serverTimestamp(),
  updatedAt: serverTimestamp(),
});

function applyQuizToProfile(profile, user, category, params) {
  const { score, total, avgAnswerSec, isDaily = false, isChallenge = false, wonChallenge = false } = params;
  const todayKey = toDateKey();

  const streak = profile.lastPlayedDate === todayKey
    ? profile.currentStreak
    : isYesterday(profile.lastPlayedDate)
      ? profile.currentStreak + 1
      : 1;

  const accuracyPct = getAccuracy(score, total);
  const nickname = getNaijaNickname({ accuracyPct, avgAnswerSec });
  const prevUnlockedLevel = profile.unlockedLevel || 1;
  const { canUnlock, nextLevel } = checkLevelUnlock(prevUnlockedLevel, accuracyPct);
  const levelCompleted = canUnlock && nextLevel !== null;
  const newUnlockedLevel = levelCompleted ? nextLevel : prevUnlockedLevel;

  const xpGained = computeQuizXp({ score, total, isDaily, streak, avgAnswerSec, levelCompleted });
  const prevLevel = getLevel(profile.xp);
  const newXp = profile.xp + xpGained;
  const newLevel = getLevel(newXp);

  const weekStart = weekChanged(profile.weekStart) ? getWeekStartKey() : profile.weekStart;
  const weeklyXp = weekStart === profile.weekStart ? profile.weeklyXp + xpGained : xpGained;

  const stat = profile.categoryStats?.[category.id] || { answered: 0, correct: 0, bestPct: 0 };
  const categoryStats = {
    ...(profile.categoryStats || {}),
    [category.id]: {
      answered: stat.answered + total,
      correct: stat.correct + score,
      bestPct: Math.max(stat.bestPct, accuracyPct),
    },
  };

  const questionsAnswered = (profile.questionsAnswered || 0) + total;
  const masteryPct = Math.min(100, Math.round((stat.correct / Math.max(stat.answered, 1)) * 100));

  const newAchievements = evaluateNewAchievements(
    {
      score, total, accuracyPct, avgAnswerSec,
      isDaily, isChallenge, wonChallenge,
      newStreak: streak, totalQuestionsAnswered: questionsAnswered,
      level: newLevel, unlockedLevel: newUnlockedLevel, categoryMasteryPct: masteryPct,
    },
    profile.achievements || {}
  );

  const achievements = { ...(profile.achievements || {}) };
  newAchievements.forEach((id) => {
    achievements[id] = Date.now();
  });

  const updated = {
    ...profile,
    displayName: user.displayName ?? profile.displayName,
    nickname,
    xp: newXp,
    unlockedLevel: newUnlockedLevel,
    currentStreak: streak,
    longestStreak: Math.max(profile.longestStreak || 0, streak),
    lastPlayedDate: todayKey,
    quizzesCompleted: (profile.quizzesCompleted || 0) + 1,
    questionsAnswered,
    correctAnswers: (profile.correctAnswers || 0) + score,
    bestScorePct: Math.max(profile.bestScorePct || 0, accuracyPct),
    weeklyXp,
    weekStart,
    achievements,
    categoryStats,
    lastSeen: Date.now(),
  };

  return {
    updated,
    summary: {
      xpGained,
      level: newLevel,
      levelName: getLevelName(newXp),
      leveledUp: newLevel > prevLevel,
      unlockedLevel: newUnlockedLevel,
      levelCompleted,
      streak,
      newAchievements,
      accuracyPct,
      nickname,
      attemptId: `${user.uid}_${isDaily ? 'daily' : category.id}_${todayKey}`,
    },
  };
}

export const updateLastSeen = (uid) => {
  if (!db) {
    const profile = readLocalProfile();
    writeLocalProfile({ ...profile, lastSeen: Date.now() });
    return Promise.resolve();
  }
  const userRef = doc(db, USERS_COLLECTION, uid);
  const publicRef = doc(db, PUBLIC_PROFILES_COLLECTION, uid);
  return Promise.all([
    setDoc(userRef, { lastSeen: serverTimestamp() }, { merge: true }).catch(() => {}),
    setDoc(publicRef, { lastSeen: serverTimestamp() }, { merge: true }).catch(() => {}),
  ]);
};

/**
 * Mirrors the backend subscription tier onto the public Firestore profile so
 * the leaderboard can show a premium marker. Cosmetic only — backend access
 * checks remain the source of truth.
 */
export const syncPremiumStatus = async (uid, isPremium) => {
  if (!db || !uid) return;
  try {
    await setDoc(
      doc(db, PUBLIC_PROFILES_COLLECTION, uid),
      { isPremium: Boolean(isPremium), updatedAt: serverTimestamp() },
      { merge: true }
    );
  } catch {
    // Public profile may not exist yet; getOrCreateProfile creates it.
  }
};

export const getOrCreateProfile = async (user) => {
  if (!db) {
    const stored = readLocalProfile();
    const merged = {
      ...stored,
      displayName: stored.displayName ?? user.displayName ?? 'Guest',
      photoURL: stored.photoURL ?? user.photoURL ?? null,
      email: stored.email ?? user.email ?? null,
      lastSeen: Date.now(),
    };
    writeLocalProfile(merged);
    return merged;
  }

  const ref = doc(db, USERS_COLLECTION, user.uid);
  const publicRef = doc(db, PUBLIC_PROFILES_COLLECTION, user.uid);
  const snap = await getDoc(ref);

  if (snap.exists()) {
    const data = snap.data();
    const merged = {
      ...DEFAULT_PROFILE,
      ...data,
      displayName: data.displayName ?? user.displayName ?? 'User',
      photoURL: data.photoURL ?? user.photoURL ?? null,
      email: data.email ?? user.email ?? null,
    };

    // Migrate profiles created by the legacy app (missing gamification
    // fields). A no-op normalization write is allowed by the rules.
    const missing = Object.keys(DEFAULT_PROFILE).some((key) => merged[key] === undefined);
    if (missing) {
      const patch = {};
      Object.keys(DEFAULT_PROFILE).forEach((key) => {
        if (merged[key] === undefined) patch[key] = DEFAULT_PROFILE[key];
      });
      await updateDoc(ref, patch);
    }

    await setDoc(publicRef, publicProfileFields(merged), { merge: true });
    updateLastSeen(user.uid);
    return merged;
  }

  const fresh = {
    ...DEFAULT_PROFILE,
    displayName: user.displayName ?? 'User',
    photoURL: user.photoURL ?? null,
    email: user.email ?? null,
    createdAt: serverTimestamp(),
  };
  await setDoc(ref, fresh);
  await setDoc(publicRef, publicProfileFields(fresh), { merge: true });
  updateLastSeen(user.uid);
  return fresh;
};

/**
 * Records a finished quiz in a single transaction:
 *  - writes an immutable attempt doc (deterministic id => no duplicate farming)
 *  - updates the user profile: XP, streak, stats, achievements, weekly XP
 *
 * @param {{ uid: string, displayName: string }} user
 * @param {{ id: string, name: string }} category
 * @param {{ score: number, total: number, timeTakenMs: number, avgAnswerSec: number,
 *           isDaily?: boolean, isChallenge?: boolean, wonChallenge?: boolean }} params
 * @returns {Promise<{ xpGained: number, level: number, levelName: string, leveledUp: boolean,
 *                      streak: number, newAchievements: string[], accuracyPct: number }>}
 */
export async function recordQuizCompletion(user, category, params) {
  if (!db) {
    const { isDaily = false } = params;
    const todayKey = toDateKey();
    const attemptId = `${user.uid}_${isDaily ? 'daily' : category.id}_${todayKey}`;
    const attempts = readLocalAttempts();
    if (attempts[attemptId]) {
      throw new Error('QUIZ_ALREADY_PLAYED');
    }
    const profile = readLocalProfile();
    const { updated, summary } = applyQuizToProfile(profile, user, category, params);
    attempts[attemptId] = {
      createdAt: Date.now(),
      score: params.score,
      total: params.total,
      nickname: summary.nickname,
    };
    writeLocalAttempts(attempts);
    writeLocalProfile(updated);
    return summary;
  }

  const { score, total, timeTakenMs, avgAnswerSec, isDaily = false, isChallenge = false, wonChallenge = false } = params;
  const todayKey = toDateKey();
  const attemptId = `${user.uid}_${isDaily ? 'daily' : category.id}_${todayKey}`;
  const userRef = doc(db, USERS_COLLECTION, user.uid);
  const attemptRef = doc(collection(db, ATTEMPTS_COLLECTION), attemptId);
  const publicRef = doc(db, PUBLIC_PROFILES_COLLECTION, user.uid);
  const dailyRef = isDaily
    ? doc(collection(db, DAILY_ATTEMPTS_COLLECTION), `${user.uid}_${todayKey}`)
    : null;

  return runTransaction(db, async (tx) => {
    const existingAttempt = await tx.get(attemptRef);
    if (existingAttempt.exists()) {
      throw new Error('QUIZ_ALREADY_PLAYED');
    }

    if (dailyRef) {
      const existingDaily = await tx.get(dailyRef);
      if (existingDaily.exists()) {
        throw new Error('QUIZ_ALREADY_PLAYED');
      }
    }

    const userSnap = await tx.get(userRef);
    const publicSnap = await tx.get(publicRef);
    const profile = userSnap.exists()
      ? { ...DEFAULT_PROFILE, ...userSnap.data() }
      : { ...DEFAULT_PROFILE, displayName: user.displayName };
    const publicProfile = publicSnap.exists() ? publicSnap.data() : {};

    console.log('[recordQuizCompletion] profile:', JSON.stringify(profile));

    const streak = profile.lastPlayedDate === todayKey
      ? profile.currentStreak
      : isYesterday(profile.lastPlayedDate)
        ? profile.currentStreak + 1
        : 1;

    const accuracyPct = getAccuracy(score, total);
    const nickname = getNaijaNickname({ accuracyPct, avgAnswerSec });
    const prevUnlockedLevel = profile.unlockedLevel || 1;
    const { canUnlock, nextLevel } = checkLevelUnlock(prevUnlockedLevel, accuracyPct);
    const levelCompleted = canUnlock && nextLevel !== null;
    const newUnlockedLevel = levelCompleted ? nextLevel : prevUnlockedLevel;

    const xpGained = computeQuizXp({ score, total, isDaily, streak, avgAnswerSec, levelCompleted });
    const prevLevel = getLevel(profile.xp);
    const newXp = profile.xp + xpGained;
    const newLevel = getLevel(newXp);

    const weekStart = weekChanged(profile.weekStart) ? getWeekStartKey() : profile.weekStart;
    const weeklyXp = weekStart === profile.weekStart ? profile.weeklyXp + xpGained : xpGained;

    const stat = profile.categoryStats?.[category.id] || { answered: 0, correct: 0, bestPct: 0 };
    const categoryStats = {
      ...(profile.categoryStats || {}),
      [category.id]: {
        answered: stat.answered + total,
        correct: stat.correct + score,
        bestPct: Math.max(stat.bestPct, accuracyPct),
      },
    };

    const questionsAnswered = (profile.questionsAnswered || 0) + total;
    const masteryPct = Math.min(100, Math.round((stat.correct / Math.max(stat.answered, 1)) * 100));

    const newAchievements = evaluateNewAchievements(
      {
        score, total, accuracyPct, avgAnswerSec,
        isDaily, isChallenge, wonChallenge,
        newStreak: streak, totalQuestionsAnswered: questionsAnswered,
        level: newLevel, unlockedLevel: newUnlockedLevel, categoryMasteryPct: masteryPct,
      },
      profile.achievements || {}
    );

    const achievements = { ...(profile.achievements || {}) };
    newAchievements.forEach((id) => {
      achievements[id] = Date.now();
    });

    tx.set(attemptRef, {
      userId: user.uid,
      displayName: user.displayName,
      categoryId: category.id,
      categoryName: category.name,
      score,
      total,
      accuracyPct,
      nickname,
      xpGained,
      isDaily,
      isChallenge,
      timeTakenMs,
      createdAt: serverTimestamp(),
    });

    if (dailyRef) {
      tx.set(dailyRef, {
        userId: user.uid,
        dateKey: todayKey,
        score,
        total,
        accuracyPct,
        nickname,
        createdAt: serverTimestamp(),
      });
    }

    tx.set(userRef, {
      displayName: user.displayName,
      nickname,
      xp: newXp,
      unlockedLevel: newUnlockedLevel,
      currentStreak: streak,
      longestStreak: Math.max(profile.longestStreak || 0, streak),
      lastPlayedDate: todayKey,
      quizzesCompleted: (profile.quizzesCompleted || 0) + 1,
      questionsAnswered,
      correctAnswers: (profile.correctAnswers || 0) + score,
      bestScorePct: Math.max(profile.bestScorePct || 0, accuracyPct),
      weeklyXp,
      weekStart,
      achievements,
      categoryStats,
      updatedAt: serverTimestamp(),
    }, { merge: true });

    tx.set(publicRef, {
      displayName: user.displayName,
      photoURL: profile.photoURL ?? null,
      xp: newXp,
      weeklyXp,
      isPremium: publicProfile.isPremium === true,
      lastSeen: serverTimestamp(),
      updatedAt: serverTimestamp(),
    }, { merge: true });

    return {
      xpGained,
      level: newLevel,
      levelName: getLevelName(newXp),
      leveledUp: newLevel > prevLevel,
      unlockedLevel: newUnlockedLevel,
      levelCompleted,
      streak,
      newAchievements,
      accuracyPct,
      nickname,
      attemptId,
    };
  });
}

export const getProfile = async (uid) => {
  if (!db) {
    const stored = readLocalProfile();
    void uid;
    return stored;
  }
  const snap = await getDoc(doc(db, USERS_COLLECTION, uid));
  return snap.exists() ? { ...DEFAULT_PROFILE, ...snap.data() } : null;
};
