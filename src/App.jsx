import { Suspense, lazy, useEffect } from 'react';
import { Routes, Route, useLocation, Navigate } from 'react-router-dom';
import { AnimatePresence } from 'framer-motion';
import { StyledEngineProvider, ThemeProvider } from '@mui/material/styles';
import CssBaseline from '@mui/material/CssBaseline';
import { lightTheme, darkTheme } from './theme/muiTheme';
import useQuizStore from './store/useQuizStore';
import { useProfileStore } from './store/useProfileStore';
import { useSubscriptionStore } from './store/useSubscriptionStore';
import { useFirebaseAuth } from './hooks/useFirebaseAuth';
import { updateLastSeen, syncPremiumStatus } from './services/profile.service';
import PageTransition from './components/PageTransition';
import ProtectedRoute from './components/ProtectedRoute';
import { Background } from './components/Background';
import ToastHost from './components/ToastHost';
import UpgradeModal from './components/UpgradeModal';

const LoginPage = lazy(() => import('./pages/LoginPage'));
const RegisterPage = lazy(() => import('./pages/RegisterPage'));
const CategorySelector = lazy(() => import('./components/CategorySelector'));
const QuizPage = lazy(() => import('./pages/QuizPage'));
const ResultsPage = lazy(() => import('./pages/ResultsPage'));
const LeaderboardPage = lazy(() => import('./pages/LeaderboardPage'));
const ProfilePage = lazy(() => import('./pages/ProfilePage'));
const ChallengesPage = lazy(() => import('./pages/ChallengesPage'));
const CreateQuizPage = lazy(() => import('./pages/CreateQuizPage'));
const PaymentCallbackPage = lazy(() => import('./pages/PaymentCallbackPage'));
const SharedResultPage = lazy(() => import('./pages/SharedResultPage'));
const ArenaPage = lazy(() => import('./pages/ArenaPage'));
const ArenaCreatePage = lazy(() => import('./pages/ArenaCreatePage'));
const ArenaEditorPage = lazy(() => import('./pages/ArenaEditorPage'));
const ArenaJoinPage = lazy(() => import('./pages/ArenaJoinPage'));
const ArenaRoomPage = lazy(() => import('./pages/ArenaRoomPage'));
const ArenaResultsPage = lazy(() => import('./pages/ArenaResultsPage'));
const EventArenaPage = lazy(() => import('./pages/EventArenaPage'));
const EventArenaEditorPage = lazy(() => import('./pages/EventArenaEditorPage'));

function PageLoader() {
  return (
    <div className="min-h-screen flex items-center justify-center">
      <div className="w-8 h-8 border-3 border-amber-500 border-t-transparent rounded-full animate-spin" />
    </div>
  );
}

export default function App() {
  const theme = useQuizStore((s) => s.theme);
  const user = useQuizStore((s) => s.user);
  const location = useLocation();
  const muiTheme = theme === 'dark' ? darkTheme : lightTheme;
  const profile = useProfileStore((s) => s.profile);
  const loadProfile = useProfileStore((s) => s.loadProfile);
  const clearProfile = useProfileStore((s) => s.clearProfile);
  const refreshSubscription = useSubscriptionStore((s) => s.refresh);
  const tier = useSubscriptionStore((s) => s.tier);
  const backendAvailable = useSubscriptionStore((s) => s.backendAvailable);
  const { loading: authLoading } = useFirebaseAuth();

  useEffect(() => {
    const root = document.documentElement;
    root.classList.toggle('dark', theme === 'dark');
    root.style.colorScheme = theme;
  }, [theme]);

  // No auto-guest login — real Firebase auth handles it via useFirebaseAuth hook
  useEffect(() => {
    if (!user) return;
    refreshSubscription();
  }, [user, refreshSubscription]);

  useEffect(() => {
    if (user) {
      loadProfile(user);
    } else {
      clearProfile();
    }
  }, [user, loadProfile, clearProfile]);

  useEffect(() => {
    if (!user || !profile || !backendAvailable) return;
    syncPremiumStatus(user.uid, tier === 'premium');
  }, [user, profile, backendAvailable, tier]);

  useEffect(() => {
    if (!user) return;
    updateLastSeen(user.uid);
    const onVisibility = () => {
      if (document.visibilityState === 'visible') updateLastSeen(user.uid);
    };
    const interval = setInterval(() => {
      if (document.visibilityState === 'visible') updateLastSeen(user.uid);
    }, 60_000);
    document.addEventListener('visibilitychange', onVisibility);
    return () => {
      document.removeEventListener('visibilitychange', onVisibility);
      clearInterval(interval);
    };
  }, [user]);

  if (authLoading) return <PageLoader />;

  return (
    <StyledEngineProvider injectFirst>
      <ThemeProvider theme={muiTheme}>
        <CssBaseline />
        <Background />
        <ToastHost />
        <UpgradeModal />
        <Suspense fallback={<PageLoader />}>
          <AnimatePresence mode="wait">
            <Routes location={location} key={location.pathname}>
              {/* Public auth pages */}
              <Route path="/login" element={<LoginPage />} />
              <Route path="/register" element={<RegisterPage />} />
              <Route path="/payment/callback" element={<PaymentCallbackPage />} />
              <Route
                path="/share/:payload"
                element={
                  <PageTransition>
                    <SharedResultPage />
                  </PageTransition>
                }
              />
              <Route
                path="/arena/join"
                element={
                  <PageTransition>
                    <ArenaJoinPage />
                  </PageTransition>
                }
              />
              <Route
                path="/arena/room/:roomId"
                element={
                  <PageTransition>
                    <ArenaRoomPage />
                  </PageTransition>
                }
              />

              {/* Protected app routes */}
              <Route
                path="/"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <CategorySelector />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/quiz"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <QuizPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/results"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ResultsPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/leaderboard"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <LeaderboardPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/profile"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ProfilePage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/challenges"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ChallengesPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/create"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <CreateQuizPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ArenaPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/create"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ArenaCreatePage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/quiz/:quizId"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ArenaEditorPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/results/:roomId"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <ArenaResultsPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/events"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <EventArenaPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/events/new"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <EventArenaEditorPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />
              <Route
                path="/arena/events/:eventId"
                element={
                  <ProtectedRoute>
                    <PageTransition>
                      <EventArenaEditorPage />
                    </PageTransition>
                  </ProtectedRoute>
                }
              />

              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </AnimatePresence>
        </Suspense>
      </ThemeProvider>
    </StyledEngineProvider>
  );
}