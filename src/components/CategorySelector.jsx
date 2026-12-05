import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowUpRight, ChevronRight, Crown, FileUp, Flame, Gamepad2, KeyRound, Puzzle,
  Share2, Sparkles, Swords, Trophy, Zap,
} from 'lucide-react';
import useQuizStore from '../store/useQuizStore';
import { useProfileStore } from '../store/useProfileStore';
import Navbar from './Navbar';
import LevelBadge from './LevelBadge';
import DailyChallengeCard from './DailyChallengeCard';
import Badge from './ui/Badge';
import Button from './ui/Button';
import {
  ArenaDashboardActions, ArenaDashboardCard, ArenaStatCard,
} from './arena/ArenaDashboardCard';
import { categories } from '../utils/categories';
import { getCategoryConfig } from '../config/categories';
import { CATEGORY_LEVELS, MAX_CATEGORY_LEVEL } from '../config/levels';
import { hasCompletedDailyChallenge } from '../services/dailyChallenge.service';
import { getCategoryProgress } from '../services/quiz/progressService';
import { getAchievement } from '../utils/achievements';
import { getNaijaNickname } from '../utils/naijaNickname';

const CARD_ACCENTS = [
  { bar: 'bg-amber-400', icon: 'bg-amber-50 text-amber-700 dark:bg-amber-900/30 dark:text-amber-300', progress: 'bg-amber-500' },
  { bar: 'bg-slate-800 dark:bg-slate-300', icon: 'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200', progress: 'bg-slate-800 dark:bg-slate-300' },
  { bar: 'bg-amber-500', icon: 'bg-amber-100 text-amber-800 dark:bg-amber-900/40 dark:text-amber-200', progress: 'bg-amber-600' },
  { bar: 'bg-slate-600 dark:bg-slate-400', icon: 'bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300', progress: 'bg-slate-600 dark:bg-slate-400' },
];

export default function CategorySelector() {
  const navigate = useNavigate();
  const user = useQuizStore((s) => s.user);
  const setCategory = useQuizStore((s) => s.setCategory);
  const fetchQuestions = useQuizStore((s) => s.fetchQuestions);
  const [hoveredId, setHoveredId] = useState(null);
  const [dailyDone, setDailyDone] = useState(false);
  const [categoryProgressMap, setCategoryProgressMap] = useState({});

  const profile = useProfileStore((s) => s.profile);
  const levelInfo = useProfileStore((s) => s.levelInfo);

  useEffect(() => {
    if (user) hasCompletedDailyChallenge(user.uid).then(setDailyDone).catch(() => {});
  }, [user]);

  useEffect(() => {
    if (!user?.uid) return;
    let cancelled = false;
    const load = async () => {
      const map = {};
      for (const cat of categories) {
        try {
          const p = await getCategoryProgress(user.uid, cat.id);
          map[cat.id] = p;
        } catch {
          map[cat.id] = null;
        }
      }
      if (!cancelled) setCategoryProgressMap(map);
    };
    load();
    return () => { cancelled = true; };
  }, [user]);

  const handleSelect = (category) => {
    setCategory(category);
    fetchQuestions(category.id, category.name);
    navigate('/quiz');
  };

  const achievementCount = profile?.achievements ? Object.keys(profile.achievements).length : 0;
  const recentAchievements = profile?.achievements
    ? Object.entries(profile.achievements)
        .sort((a, b) => b[1] - a[1])
        .slice(0, 3)
    : [];
  const accuracy = profile?.questionsAnswered
    ? Math.round((profile.correctAnswers / profile.questionsAnswered) * 100)
    : 0;
  const nickname = profile?.nickname || getNaijaNickname({ accuracyPct: accuracy });
  const firstName = (user?.displayName || 'Champion').trim().split(/\s+/)[0];
  const scrollToCategories = () => {
    document.getElementById('categories')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  const quickActions = [
    {
      label: 'Solo quiz',
      hint: 'Pick a category',
      icon: Gamepad2,
      onClick: scrollToCategories,
      accent: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
      bar: 'bg-amber-400',
    },
    {
      label: 'Host Arena',
      hint: 'Open a live room',
      icon: Swords,
      onClick: () => navigate('/arena'),
      accent: 'bg-slate-900 text-amber-300 dark:bg-slate-700 dark:text-amber-300',
      bar: 'bg-slate-900 dark:bg-slate-300',
    },
    {
      label: 'Join battle',
      hint: 'Enter a room PIN',
      icon: KeyRound,
      onClick: () => navigate('/arena/join'),
      accent: 'bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300',
      bar: 'bg-amber-400',
    },
    {
      label: 'AI quiz',
      hint: 'From notes or a PDF',
      icon: FileUp,
      onClick: () => navigate('/create'),
      accent: 'bg-slate-100 text-slate-700 dark:bg-slate-700 dark:text-slate-200',
      bar: 'bg-slate-700 dark:bg-slate-300',
    },
  ];

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar />

      <main className="flex-1 flex flex-col items-center p-4 sm:p-6">
        <div className="w-full max-w-4xl py-6 sm:py-8 space-y-6">
          {/* Hero */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            className="relative overflow-hidden rounded-3xl border-2 border-amber-300 bg-white p-5 shadow-[8px_8px_0_0_#fbbf24] dark:border-amber-400/40 dark:bg-slate-900 dark:shadow-[8px_8px_0_0_rgba(245,158,11,0.35)] sm:p-8"
          >
            <div className="pointer-events-none absolute inset-y-0 left-0 w-1.5 bg-amber-400" />
            <div className="pointer-events-none absolute -right-10 -top-12 h-40 w-40 rounded-full border-[14px] border-amber-400/30" />
            <div className="pointer-events-none absolute -bottom-8 right-24 h-20 w-20 rotate-12 border-2 border-amber-400/30 dark:border-white/10" />
            <div className="relative grid items-center gap-6 lg:grid-cols-[minmax(0,1fr)_auto]">
              <div className="min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <p className="text-xs font-bold uppercase tracking-widest text-amber-600 dark:text-amber-400">
                    Apex Quiz
                  </p>
                  {profile && (
                    <Badge variant="amber" icon={<Sparkles className="h-3.5 w-3.5" />}>
                      {nickname}
                    </Badge>
                  )}
                </div>
                <h1 className="mt-2 text-3xl font-heading text-slate-900 dark:text-white sm:text-4xl">
                  Welcome back, {firstName}
                </h1>
                <p className="mt-2 max-w-xl text-sm text-slate-600 dark:text-slate-300 sm:text-base">
                  Pick a category, protect your streak, or take the challenge live in Arena.
                </p>
                <div className="mt-5 flex flex-col gap-2 sm:flex-row">
                  <Button
                    icon={<Gamepad2 className="h-4 w-4" />}
                    onClick={scrollToCategories}
                    className="w-full sm:w-auto"
                  >
                    Play solo
                  </Button>
                  <Button
                    variant="outline"
                    icon={<Swords className="h-4 w-4" />}
                    onClick={() => navigate('/arena')}
                    className="w-full sm:w-auto"
                  >
                    Enter Arena
                  </Button>
                </div>
                <div className="mt-4 flex gap-2 overflow-x-auto pb-1 sm:flex-wrap sm:overflow-visible">
                  <Badge variant="slate" icon={<Swords className="h-3.5 w-3.5" />} className="flex-shrink-0">
                    Live Arena
                  </Badge>
                  <Badge variant="amber" icon={<Sparkles className="h-3.5 w-3.5" />} className="flex-shrink-0">
                    120 Naija names
                  </Badge>
                  <Badge variant="slate" icon={<Share2 className="h-3.5 w-3.5" />} className="flex-shrink-0">
                    Share cards
                  </Badge>
                </div>
              </div>
              {profile && (
                <div className="justify-self-start rounded-2xl border-2 border-amber-300 bg-amber-50 p-4 shadow-[4px_4px_0_0_rgba(15,23,42,0.15)] dark:border-amber-400/40 dark:bg-slate-800 dark:shadow-[4px_4px_0_0_rgba(0,0,0,0.3)] lg:justify-self-end">
                  <LevelBadge
                    level={levelInfo.level}
                    name={levelInfo.name}
                    description={levelInfo.description}
                    minScorePct={levelInfo.minScorePct}
                    xp={levelInfo.xp}
                  />
                </div>
              )}
            </div>
          </motion.section>

          {/* Quick actions */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.03 }}
            className="grid grid-cols-2 gap-3 lg:grid-cols-4"
          >
            {quickActions.map(({ label, hint, icon: Icon, onClick, accent, bar }) => (
              <button
                key={label}
                type="button"
                onClick={onClick}
                className="group relative flex flex-col items-start gap-3 overflow-hidden rounded-2xl border border-amber-300 bg-white p-4 pt-5 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:border-amber-400 hover:shadow-md dark:border-amber-400/40 dark:bg-slate-800 dark:hover:border-amber-400/60"
              >
                <span className={`absolute inset-x-0 top-0 h-1 ${bar}`} />
                <span className={`flex h-10 w-10 items-center justify-center rounded-xl ${accent}`}>
                  <Icon className="h-5 w-5" />
                </span>
                <span className="min-w-0">
                  <span className="block text-sm font-semibold text-slate-900 dark:text-white">
                    {label}
                  </span>
                  <span className="mt-0.5 block text-xs text-slate-500 dark:text-slate-400">
                    {hint}
                  </span>
                </span>
              </button>
            ))}
          </motion.section>

          {/* New feature spotlights */}
          <motion.section
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.04 }}
            className="grid gap-3 sm:grid-cols-2"
          >
            <ArenaDashboardCard accent="amber">
              <div className="flex items-center gap-2">
                <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                  <Sparkles className="h-5 w-5" />
                </span>
                <p className="text-caption text-amber-700 dark:text-amber-300">Your Naija identity</p>
              </div>
              <h2 className="font-heading text-2xl text-slate-900 dark:text-white">
                {profile ? nickname : 'Earn your name'}
              </h2>
              <p className="text-sm text-slate-600 dark:text-slate-400">
                {profile
                  ? `Built from ${accuracy}% accuracy across ${profile.quizzesCompleted} completed quizzes.`
                  : 'Finish your first quiz to unlock a performance-based Naija nickname.'}
              </p>
              <ArenaDashboardActions>
                <button
                  type="button"
                  onClick={() => navigate('/profile')}
                  className="inline-flex items-center gap-1 text-sm font-semibold text-amber-700 hover:text-amber-800 dark:text-amber-300 dark:hover:text-amber-200"
                >
                  View profile <ArrowUpRight className="h-4 w-4" />
                </button>
              </ArenaDashboardActions>
            </ArenaDashboardCard>

            <div className="relative flex h-full flex-col overflow-hidden rounded-2xl border-2 border-amber-400/50 bg-[#07111f] text-white shadow-[8px_8px_0_0_rgba(245,158,11,0.35)]">
              <div className="h-1.5 w-full bg-amber-400" />
              <div className="flex flex-1 flex-col gap-4 p-5">
                <div className="flex items-center gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl border border-amber-400/30 bg-amber-400/15 text-amber-300">
                    <Crown className="h-5 w-5" />
                  </span>
                  <p className="text-xs font-bold uppercase tracking-widest text-amber-300/80">
                    Apex Arena
                  </p>
                </div>
                <h2 className="font-heading text-2xl">Ready for a live battle?</h2>
                <p className="text-sm text-white/55">
                  Host a room with a six-digit PIN or join friends already in the arena.
                </p>
                <div className="mt-auto border-t border-dashed border-white/15 pt-3">
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <button
                      type="button"
                      onClick={() => navigate('/arena')}
                      className="rounded-xl bg-amber-500 px-4 py-2 text-sm font-semibold text-slate-950 transition-colors hover:bg-amber-400"
                    >
                      Host a room
                    </button>
                    <button
                      type="button"
                      onClick={() => navigate('/arena/join')}
                      className="rounded-xl border border-white/20 bg-white/5 px-4 py-2 text-sm font-semibold text-white transition-colors hover:bg-white/10"
                    >
                      Join with PIN
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </motion.section>

          {/* Stats */}
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 }}
            className="grid grid-cols-2 lg:grid-cols-4 gap-3"
          >
            <ArenaStatCard
              label="Categories"
              value={categories.length}
              icon={Puzzle}
              sub={`${MAX_CATEGORY_LEVEL} levels each`}
              accent="amber"
            />
            <ArenaStatCard
              label="Current streak"
              value={profile ? `${profile.currentStreak} days` : '—'}
              icon={Flame}
              accent="slate"
            />
            <ArenaStatCard
              label="Quizzes completed"
              value={profile ? profile.quizzesCompleted : '—'}
              icon={Trophy}
              accent="amber"
            />
            <ArenaStatCard
              label="Best score"
              value={profile ? `${profile.bestScorePct}%` : '—'}
              icon={Zap}
              accent="slate"
            />
          </motion.div>

          {/* Daily challenge */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
            <DailyChallengeCard completedToday={dailyDone} streak={profile?.currentStreak || 0} />
          </motion.div>

          {/* Achievements preview */}
          {profile && achievementCount > 0 && (
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}>
              <ArenaDashboardCard accent="amber">
                <div className="flex items-center justify-between">
                  <h2 className="font-heading text-slate-900 dark:text-white">Achievements</h2>
                  <button
                    onClick={() => navigate('/profile')}
                    className="text-xs font-semibold text-amber-600 dark:text-amber-400 hover:text-amber-700 dark:hover:text-amber-300 flex items-center gap-0.5 cursor-pointer"
                  >
                    View all <ChevronRight className="w-3.5 h-3.5" />
                  </button>
                </div>
                <div className="flex flex-wrap gap-2">
                  {recentAchievements.map(([id]) => {
                    const def = getAchievement(id);
                    if (!def) return null;
                    return (
                      <span
                        key={id}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-amber-50 dark:bg-amber-900/30 text-amber-700 dark:text-amber-300 text-xs font-semibold"
                        title={def.description}
                      >
                        <span aria-hidden="true">{def.icon}</span>
                        {def.title}
                      </span>
                    );
                  })}
                </div>
              </ArenaDashboardCard>
            </motion.div>
          )}

          {/* Category grid */}
          <motion.section
            id="categories"
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.2 }}
            className="scroll-mt-24"
          >
            <div className="mb-4 flex items-end justify-between gap-3 px-1">
              <div>
                <h2 className="text-xl font-heading text-slate-900 dark:text-white">
                  Categories
                </h2>
                <p className="mt-0.5 text-sm text-slate-500 dark:text-slate-400">
                  {categories.length} topics, each with {MAX_CATEGORY_LEVEL} mastery levels.
                </p>
              </div>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 sm:gap-4">
              {categories.map((category, index) => {
                const Icon = category.icon;
                const isHovered = hoveredId === category.id;
                const catProgress = categoryProgressMap[category.id];
                const masteryPct = catProgress?.masteryPercentage || 0;
                const currentLevel = catProgress?.currentLevel || 1;
                const config = getCategoryConfig(category.id);
                const levelName = CATEGORY_LEVELS[currentLevel]?.name || 'Beginner';
                const hasPlayed = catProgress && catProgress.totalQuestions > 0;
                const accent = CARD_ACCENTS[index % CARD_ACCENTS.length];

                return (
                  <motion.button
                    key={category.id}
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.05 + index * 0.03, duration: 0.3 }}
                    whileTap={{ scale: 0.97 }}
                    onMouseEnter={() => setHoveredId(category.id)}
                    onMouseLeave={() => setHoveredId(null)}
                    onClick={() => handleSelect(category)}
                    className={`group relative cursor-pointer overflow-hidden rounded-2xl border-2 bg-white p-4 pt-5 text-left transition-all duration-200 dark:bg-slate-800 sm:p-5 sm:pt-6 ${
                      isHovered
                        ? '-translate-y-0.5 border-amber-400 shadow-lg shadow-amber-500/10'
                        : 'border-amber-300 shadow-sm dark:border-amber-400/40'
                    }`}
                  >
                    <span className={`absolute inset-x-0 top-0 h-1.5 ${accent.bar}`} />
                    <div className="flex items-center gap-3">
                      <div
                        className={`flex h-11 w-11 items-center justify-center rounded-xl transition-transform duration-200 ${accent.icon} ${
                          isHovered ? 'scale-105' : ''
                        }`}
                      >
                        <Icon className="h-5 w-5" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="font-semibold text-slate-900 dark:text-white leading-tight truncate">
                          {category.name}
                        </p>
                        <p className="text-xs text-slate-600 dark:text-slate-400">
                          {levelName} · {config?.providers?.length > 1 ? 'Multi-source' : config?.providers?.[0] === 'triviaapi' ? 'Trivia API' : config?.providers?.[0] === 'quizapi' ? 'QuizAPI' : config?.providers?.[0] === 'opentdb' ? 'Open Trivia' : 'Apex Bank'}
                        </p>
                      </div>
                    </div>

                    <div className="mt-3 space-y-2 border-t border-dashed border-amber-300/70 pt-3 dark:border-amber-400/30">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-slate-600 dark:text-slate-400 font-medium">Level {currentLevel}/{MAX_CATEGORY_LEVEL}</span>
                        <span className={`font-semibold tabular-nums ${masteryPct >= 80 ? 'text-amber-600 dark:text-amber-400' : 'text-slate-600 dark:text-slate-300'}`}>
                          {hasPlayed ? `${masteryPct}%` : 'New'}
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-slate-100 dark:bg-slate-700 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${
                            masteryPct >= 80 ? 'bg-amber-500' : accent.progress
                          }`}
                          style={{ width: `${masteryPct}%` }}
                        />
                      </div>
                      <div className="flex gap-1 mt-1">
                        {Array.from({ length: MAX_CATEGORY_LEVEL }, (_, i) => {
                          const lvl = i + 1;
                          const unlocked = catProgress?.levelsUnlocked?.[lvl] || lvl === 1;
                          return (
                            <div
                              key={lvl}
                              className={`w-1.5 h-1.5 rounded-full ${unlocked ? accent.progress : 'bg-slate-300 dark:bg-slate-600'}`}
                              title={unlocked ? `Level ${lvl} unlocked` : `Level ${lvl} locked`}
                            />
                          );
                        })}
                      </div>
                    </div>

                    {isHovered && (
                      <div className="pointer-events-none absolute inset-0 rounded-2xl bg-slate-900/[0.03] dark:bg-white/[0.03]" />
                    )}
                  </motion.button>
                );
              })}
            </div>
          </motion.section>
        </div>
      </main>
    </div>
  );
}
