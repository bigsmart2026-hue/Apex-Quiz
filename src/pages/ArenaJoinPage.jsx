import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import { ArrowLeft, ArrowRight, Eye, KeyRound, Swords, UserRound, Users } from 'lucide-react';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import { toast } from '../store/useToastStore';
import useQuizStore from '../store/useQuizStore';
import { arenaErrorMessage, joinArenaRoom } from '../services/backend/arenaService';
import { getOrCreateGuestId, saveArenaSession } from '../services/arenaSession';

const ROLES = [
  {
    id: 'player',
    label: 'Play',
    description: 'Compete for the top score',
    icon: Users,
  },
  {
    id: 'spectator',
    label: 'Spectate',
    description: 'Watch the room live',
    icon: Eye,
  },
];

export default function ArenaJoinPage() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const user = useQuizStore((s) => s.user);
  const [pin, setPin] = useState(searchParams.get('pin') || '');
  const [inviteCode, setInviteCode] = useState(searchParams.get('code') || '');
  const [displayName, setDisplayName] = useState(
    user?.displayName || user?.email?.split('@')[0] || '',
  );
  const [role, setRole] = useState('player');
  const eventId = searchParams.get('event');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  useEffect(() => {
    const incomingPin = searchParams.get('pin');
    if (incomingPin) setPin(incomingPin);
    const incomingCode = searchParams.get('code');
    if (incomingCode) setInviteCode(incomingCode);
  }, [searchParams]);

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError(null);
    if (pin.replace(/\D/g, '').length < 4) {
      setError('Enter the room PIN from your host.');
      return;
    }
    if (displayName.trim().length < 2) {
      setError('Choose a display name with at least 2 characters.');
      return;
    }

    setLoading(true);
    try {
      const session = await joinArenaRoom({
        pin: pin.trim(),
        display_name: displayName.trim(),
        role,
        guest_id: getOrCreateGuestId(),
        invite_code: inviteCode.trim() || undefined,
      });
      saveArenaSession(session);
      toast.success('You are in', `${session.room.title} · PIN ${session.room.pin}`);
      navigate(`/arena/room/${session.room.id}`);
    } catch (err) {
      setError(arenaErrorMessage(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col">
      <header className="mx-auto flex w-full max-w-5xl items-center justify-between px-4 py-5 sm:px-6">
        <Link
          to="/arena"
          className="inline-flex items-center gap-2 text-sm font-semibold text-slate-600 transition-colors hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300"
        >
          <ArrowLeft className="h-4 w-4" />
          Arena home
        </Link>
        <div className="flex items-center gap-2 text-caption text-amber-700 dark:text-amber-300">
          <Swords className="h-4 w-4" />
          Apex Arena
        </div>
      </header>

      <main className="flex flex-1 items-center justify-center px-4 pb-12">
        <motion.div
          initial={{ opacity: 0, y: 14 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.28 }}
          className="w-full max-w-lg"
        >
          <Card className="overflow-hidden p-0">
            <div className="relative overflow-hidden border-b-2 border-dashed border-amber-400/40 bg-slate-900 p-6 text-white sm:p-8">
              <div className="pointer-events-none absolute -right-10 -top-12 h-36 w-36 rounded-full border-[12px] border-amber-400/25" />
              <div className="pointer-events-none absolute -bottom-8 right-16 h-16 w-16 rotate-12 border-2 border-white/10" />
              <div className="relative">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-amber-400 text-slate-900 shadow-sm">
                  <KeyRound className="h-6 w-6" />
                </div>
                <h1 className="mt-5 text-3xl text-white">
                  Enter the arena
                </h1>
                <p className="mt-2 text-sm text-slate-300">
                  {eventId
                    ? 'You are joining an event. Enter the PIN and invite code from the host.'
                    : 'No account needed. Ask the host for the six-digit PIN.'}
                </p>
              </div>
            </div>

            <form onSubmit={handleSubmit} className="space-y-5 p-6 sm:p-8">
              <div>
                <label htmlFor="arena-pin" className="mb-2 block text-sm font-semibold text-slate-700 dark:text-slate-200">
                  Room PIN
                </label>
                <input
                  id="arena-pin"
                  value={pin}
                  onChange={(event) => setPin(event.target.value.replace(/[^\d]/g, '').slice(0, 12))}
                  inputMode="numeric"
                  autoComplete="one-time-code"
                  placeholder="123456"
                  className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-center text-2xl font-semibold tracking-[0.35em] text-slate-900 outline-none transition focus:border-amber-400 focus:ring-2 focus:ring-amber-500/30 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label htmlFor="arena-invite" className="mb-2 block text-sm font-semibold text-slate-700 dark:text-slate-200">
                  Invite code <span className="font-normal text-slate-400">(private events only)</span>
                </label>
                <input
                  id="arena-invite"
                  value={inviteCode}
                  onChange={(event) => setInviteCode(event.target.value.toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 16))}
                  autoComplete="off"
                  placeholder="Optional"
                  className="w-full rounded-xl border border-slate-200 bg-white px-4 py-3 text-center text-sm font-semibold tracking-[0.2em] text-slate-900 outline-none transition focus:border-amber-400 focus:ring-2 focus:ring-amber-500/30 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                />
              </div>

              <div>
                <label htmlFor="arena-name" className="mb-2 block text-sm font-semibold text-slate-700 dark:text-slate-200">
                  Display name
                </label>
                <div className="relative">
                  <UserRound className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
                  <input
                    id="arena-name"
                    value={displayName}
                    onChange={(event) => setDisplayName(event.target.value.slice(0, 24))}
                    placeholder="Your arena name"
                    className="w-full rounded-xl border border-slate-200 bg-white py-3 pl-10 pr-4 text-sm text-slate-900 outline-none transition focus:border-amber-400 focus:ring-2 focus:ring-amber-500/30 dark:border-slate-600 dark:bg-slate-900 dark:text-white"
                  />
                </div>
              </div>

              <div>
                <p className="mb-2 text-sm font-semibold text-slate-700 dark:text-slate-200">Join as</p>
                <div className="grid grid-cols-2 gap-2">
                  {ROLES.map((item) => {
                    const Icon = item.icon;
                    const selected = role === item.id;
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => setRole(item.id)}
                        className={`rounded-xl border p-3 text-left transition ${
                          selected
                            ? 'border-amber-400 bg-amber-50 text-amber-900 ring-2 ring-amber-500/20 dark:border-amber-500/60 dark:bg-amber-900/20 dark:text-amber-200'
                            : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300'
                        }`}
                      >
                        <Icon className="mb-2 h-4 w-4" />
                        <span className="block text-sm font-semibold">{item.label}</span>
                        <span className="mt-0.5 block text-xs opacity-70">{item.description}</span>
                      </button>
                    );
                  })}
                </div>
              </div>

              {error && (
                <p className="rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700 dark:border-rose-900/50 dark:bg-rose-950/20 dark:text-rose-300">
                  {error}
                </p>
              )}

              <Button
                type="submit"
                size="lg"
                fullWidth
                loading={loading}
                icon={<ArrowRight className="h-4 w-4" />}
              >
                Join room
              </Button>

              <p className="text-center text-xs text-slate-500 dark:text-slate-400">
                Hosting instead?{' '}
                <Link
                  to={user ? '/arena' : '/login'}
                  className="font-semibold text-amber-600 hover:text-amber-700 dark:text-amber-300"
                >
                  {user ? 'Open your arena' : 'Sign in'}
                </Link>
              </p>
            </form>
          </Card>
        </motion.div>
      </main>
    </div>
  );
}
