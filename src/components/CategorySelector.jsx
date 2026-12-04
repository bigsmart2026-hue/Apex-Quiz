import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowUpRight, ChevronRight, Crown, FileUp, Flame, Gamepad2, KeyRound, Puzzle,
  Share2, Sparkles, Swords, Trophy, Zap,
} from 'lucide-react';
import useQuizStore from '../store/useQuizStore';
import { useProfileStore } from '../store/useProfileStore';
import { useSubscriptionStore } from '../store/useSubscriptionStore';
import Navbar from './Navbar';
import LevelBadge from './LevelBadge';
import DailyChallengeCard from './DailyChallengeCard';
import Badge from './ui/Badge';
import Button from './ui/Button';
import StatCard from './ui/StatCard';
import Card from './ui/Card';
import { categories } from '../utils/categories';
import { getCategoryConfig } from '../config/categories';
import { CATEGORY_LEVELS, MAX_CATEGORY_LEVEL } from '../config/levels';
import { hasCompletedDailyChallenge } from '../services/dailyChallenge.service';
import { getCategoryProgress } from '../services/quiz/progressService';
import { getAchievement } from '../utils/achievements';
import { getNaijaNickname } from '../utils/naijaNickname';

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
  const questionLimit = useSubscriptionStore((s) => s.questionLimit);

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
    },
    {
      label: 'Host Arena',
      hint: 'Open a live room',
      icon: Swords,
      onClick: () => navigate('/arena'),
      accent: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-300',
    },
    {
      label: 'Join battle',
      hint: 'Enter a room PIN',
      icon: KeyRound,
      onClick: () => navigate('/arena/join'),
      accent: 'bg-sky-100 text-sky-700 dark:bg-sky-900/40 dark:text-sky-300',
    },
    {
      label: 'AI quiz',
      hint: 'From notes or a PDF',
      icon: FileUp,
      onClick: () => navigate('/create'),
      accent: 'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300',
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
            className="relative overflow-hidden rounded-3xl border border-amber-200/60 bg-gradient-to-br from-amber-50 via-white to-slate-50 p-5 shadow-sm dark:border-amber-500/20 dark:from-slate-900 dark:via-slate-900 dark:to-slate-950 sm:p-8"
          >
            <div className="pointer-events-none absolute -right-12 -top-16 h-52 w-52 rounded-full bg-amber-400/20 blur-3xl" />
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
                  <Badge variant="emerald" icon={<Share2 className="h-3.5 w-3.5" />} className="flex-shrink-0">
                    Share cards
                  </Badge>
                </div>
              </div>
              {profile && (
                <div className="justify-self-start rounded-2xl border border-white/60 bg-white/70 p-4 shadow-sm backdrop-blur dark:border-white/10 dark:bg-slate-900/50 lg:justify-self-end">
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
            {quickActions.map(({ label, hint, icon: Icon, onClick, accent }) => (
              <button
                key={label}
                type="button"
                onClick={onClick}
                className="group flex flex-col items-start gap-3 rounded-2xl border border-slate-200 bg-white p-4 text-left shadow-sm transition-all hover:-translate-y-0.5 hover:border-amber-300 hover:shadow-md dark:border-slate-700 dark:bg-slate-800 dark:hover:border-amber-500/50"
              >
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
            <Card className="relative overflow-hidden p-5">
              <div className="pointer-events-none absolute -right-8 -top-10 h-32 w-32 rounded-full bg-amber-400/15 blur-2xl" />
              <div className="relative">
                <div className="flex items-center gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                    <Sparkles className="h-5 w-5" />
                  </span>
                  <p className="text-caption text-amber-700 dark:text-amber-300">Your Naija identity</p>
                </div>
                <h2 className="mt-3 font-heading text-2xl text-slate-900 dark:text-white">
                  {profile ? nickname : 'Earn your name'}
                </h2>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400">
                  {profile
                    ? `Built from ${accuracy}% accuracy across ${profile.quizzesCompleted} completed quizzes.`
                    : 'Finish your first quiz to unlock a performance-based Naija nickname.'}
                </p>
                <button
                  type="button"
                  onClick={() => navigate('/profile')}
                  className="mt-4 inline-flex items-center gap-1 text-sm font-semibold text-amber-700 hover:text-amber-800 dark:text-amber-300 dark:hover:text-amber-200"
                >
                  View profile <ArrowUpRight className="h-4 w-4" />
                </button>
              </div>
            </Card>

            <div className="relative overflow-hidden rounded-2xl border border-white/10 bg-[#07111f] p-5 text-white shadow-[0_24px_70px_-35px_rgba(2,6,23,0.9)]">
              <div className="pointer-events-none absolute -right-10 -top-12 h-40 w-40 rounded-full bg-amber-400/20 blur-3xl" />
              <div className="pointer-events-none absolute -bottom-16 -left-10 h-40 w-40 rounded-full bg-emerald-400/10 blur-3xl" />
              <div className="relative">
                <div className="flex items-center gap-2">
                  <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-amber-400/15 text-amber-300">
                    <Crown className="h-5 w-5" />
                  </span>
                  <p className="text-xs font-bold uppercase tracking-widest text-amber-300/80">
                    Apex Arena
                  </p>
                </div>
                <h2 className="mt-3 font-heading text-2xl">Ready for a live battle?</h2>
                <p className="mt-1 text-sm text-white/55">
                  Host a room with a six-digit PIN or join friends already in the arena.
                </p>
                <div className="mt-4 flex flex-col gap-2 sm:flex-row">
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
          </motion.section>

          {/* Stats */}
          <motion.div
            initial={{ opacity: 0, y: 16 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.05 }}
            className="grid grid-cols-2 lg:grid-cols-4 gap-3"
          >
            <StatCard
              label="Categories"
              value={categories.length}
              icon={<Puzzle className="w-5 h-5" />}
              sub={`${MAX_CATEGORY_LEVEL} levels each`}
            />
            <StatCard
              label="Current streak"
              value={profile ? `${profile.currentStreak} days` : '—'}
              icon={<Flame className="w-5 h-5" />}
            />
            <StatCard
              label="Quizzes completed"
              value={profile ? profile.quizzesCompleted : '—'}
              icon={<Trophy className="w-5 h-5" />}
            />
            <StatCard
              label="Best score"
              value={profile ? `${profile.bestScorePct}%` : '—'}
              icon={<Zap className="w-5 h-5" />}
            />
          </motion.div>

          {/* Daily challenge */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1 }}>
            <DailyChallengeCard completedToday={dailyDone} streak={profile?.currentStreak || 0} />
          </motion.div>

          {/* AI quiz creation */}
          <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.12 }}>
            <Card className="p-5 flex flex-col sm:flex-row items-center gap-4 bg-gradient-to-br from-amber-50 to-white dark:from-amber-900/20 dark:to-slate-800">
              <div className="w-11 h-11 rounded-xl bg-amber-100 dark:bg-amber-900/40 flex items-center justify-center flex-shrink-0">
                <FileUp className="w-5 h-5 text-amber-600 dark:text-amber-400" />
              </div>
              <div className="flex-1 text-center sm:text-left">
                <p className="font-semibold text-slate-900 dark:text-white">Turn any PDF into a quiz</p>
                <p className="text-sm text-slate-600 dark:text-slate-400">
                  Upload study notes and get AI-generated questions instantly — up to {questionLimit} per quiz on your plan.
                </p>
              </div>
              <button
                onClick={() => navigate('/create')}
                className="w-full rounded-xl bg-amber-500 px-5 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-amber-600 active:bg-amber-700 sm:w-auto sm:flex-shrink-0"
              >
                Create a quiz
              </button>
            </Card>
          </motion.div>

          {/* Achievements preview */}
          {profile && achievementCount > 0 && (
            <motion.div initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}>
              <Card className="p-5">
                <div className="flex items-center justify-between mb-3">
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
              </Card>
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
                    className={`text-left p-4 sm:p-5 bg-white dark:bg-slate-800 rounded-2xl border-2 transition-all duration-200 cursor-pointer group relative ${
                      isHovered
                        ? 'border-amber-400 shadow-lg shadow-amber-500/10 -translate-y-0.5'
                        : 'border-slate-200 dark:border-slate-700 shadow-sm'
                    }`}
                  >
                    <div className="flex items-center gap-3 mb-3">
                      <div
                        className={`w-11 h-11 rounded-xl flex items-center justify-center transition-all duration-200 ${
                          isHovered
                            ? 'bg-amber-100 dark:bg-amber-900/40 scale-105'
                            : 'bg-amber-50 dark:bg-amber-900/20'
                        }`}
                      >
                        <Icon className="w-5 h-5 text-amber-600 dark:text-amber-400" />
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

                    <div className="space-y-2">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-slate-600 dark:text-slate-400 font-medium">Level {currentLevel}/{MAX_CATEGORY_LEVEL}</span>
                        <span className={`font-semibold tabular-nums ${masteryPct >= 80 ? 'text-emerald-600 dark:text-emerald-400' : 'text-slate-600 dark:text-slate-300'}`}>
                          {hasPlayed ? `${masteryPct}%` : 'New'}
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-slate-100 dark:bg-slate-700 overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-500 ${
                            masteryPct >= 80 ? 'bg-emerald-500' : 'bg-amber-500'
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
                              className={`w-1.5 h-1.5 rounded-full ${unlocked ? 'bg-amber-500' : 'bg-slate-300 dark:bg-slate-600'}`}
                              title={unlocked ? `Level ${lvl} unlocked` : `Level ${lvl} locked`}
                            />
                          );
                        })}
                      </div>
                    </div>

                    {isHovered && (
                      <div className="absolute inset-0 rounded-2xl bg-amber-400/5 pointer-events-none" />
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
