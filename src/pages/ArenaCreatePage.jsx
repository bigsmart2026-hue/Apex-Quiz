import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowLeft, CheckCircle2, FileText, FileUp, Sparkles, TriangleAlert, UploadCloud,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import { useSubscriptionStore } from '../store/useSubscriptionStore';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage, generateArenaFromPdf, generateArenaFromTopic, waitForArenaJob,
} from '../services/backend/arenaService';
import { PDF_MAX_MB } from '../utils/constants';

const SOURCES = [
  { id: 'topic', label: 'From a topic', icon: Sparkles },
  { id: 'pdf', label: 'From a PDF', icon: FileUp },
];

const DIFFICULTIES = [
  { id: 'easy', label: 'Easy' },
  { id: 'medium', label: 'Medium' },
  { id: 'hard', label: 'Hard' },
];

const MAX_FILE_BYTES = PDF_MAX_MB * 1024 * 1024;

const fieldClass =
  'w-full rounded-xl border border-slate-200 bg-white px-3 py-2.5 text-sm text-slate-900 outline-none transition-colors placeholder:text-slate-400 focus:border-amber-400 focus:ring-2 focus:ring-amber-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-500';

const labelClass = 'mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400';

export default function ArenaCreatePage() {
  const navigate = useNavigate();
  const tier = useSubscriptionStore((s) => s.tier);
  const questionLimit = useSubscriptionStore((s) => s.questionLimit);
  const questionMin = useSubscriptionStore((s) => s.questionMin);
  const openUpgrade = useSubscriptionStore((s) => s.openUpgrade);
  const refreshSubscription = useSubscriptionStore((s) => s.refresh);
  const isPremium = tier === 'premium';

  const [source, setSource] = useState('topic');
  const [title, setTitle] = useState('');
  const [subject, setSubject] = useState('');
  const [topic, setTopic] = useState('');
  const [file, setFile] = useState(null);
  const [count, setCount] = useState(10);
  const [difficulty, setDifficulty] = useState('medium');
  const [wantMcq, setWantMcq] = useState(true);
  const [wantTf, setWantTf] = useState(false);
  const [autoPublish, setAutoPublish] = useState(false);

  const [submitting, setSubmitting] = useState(false);
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);
  const abortRef = useRef(null);

  useEffect(() => {
    refreshSubscription();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const max = Math.max(1, questionLimit || 10);
    const min = Math.max(1, questionMin || 1);
    setCount((current) => Math.min(Math.max(current, min), max));
  }, [questionLimit, questionMin]);

  useEffect(() => () => abortRef.current?.abort(), []);

  const questionTypes = useMemo(
    () => [...(wantMcq ? ['mcq'] : []), ...(wantTf ? ['true_false'] : [])],
    [wantMcq, wantTf],
  );

  const pickSource = (next) => {
    if (next === 'pdf' && !isPremium) {
      openUpgrade('PDF upload is a Premium feature. Upgrade to turn documents into Arena quizzes.');
      return;
    }
    setSource(next);
    setError(null);
  };

  const pickFile = (candidate) => {
    setError(null);
    if (!candidate) return;
    if (!/\.pdf$/i.test(candidate.name)) {
      setError('Only PDF files are supported.');
      return;
    }
    if (candidate.size > MAX_FILE_BYTES) {
      setError(`PDF is too large. Maximum is ${PDF_MAX_MB} MB.`);
      return;
    }
    setFile(candidate);
  };

  const handleSubmit = async (event) => {
    event.preventDefault();
    setError(null);

    if (!questionTypes.length) {
      setError('Choose at least one question type.');
      return;
    }
    if (source === 'topic' && topic.trim().length < 2) {
      setError('Add a topic with at least two characters.');
      return;
    }
    if (source === 'pdf' && !file) {
      setError('Choose a PDF to upload.');
      return;
    }
    if (source === 'pdf' && !isPremium) {
      openUpgrade('PDF upload is a Premium feature.');
      return;
    }

    setSubmitting(true);
    setJob({ status: 'queued', progress: 0 });
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const options = {
        title: title.trim() || undefined,
        subject: subject.trim() || undefined,
        questionCount: count,
        difficulty,
        questionTypes,
        autoPublish,
      };
      const created = source === 'pdf'
        ? await generateArenaFromPdf(file, { ...options, topic: topic.trim() || undefined })
        : await generateArenaFromTopic({ ...options, topic: topic.trim() });

      setJob({ id: created.job_id, status: created.status, progress: 0 });
      const finished = await waitForArenaJob(created.job_id, {
        signal: controller.signal,
        onProgress: (progressJob) => setJob(progressJob),
      });

      toast.success('Arena quiz generated', autoPublish ? 'Your quiz is published and ready.' : 'Review the draft before publishing.');
      navigate(`/arena/quiz/${finished.result_quiz_id}`);
    } catch (err) {
      if (err?.name === 'AbortError') return;
      setError(arenaErrorMessage(err));
      setJob(null);
    } finally {
      setSubmitting(false);
      abortRef.current = null;
    }
  };

  const progress = Math.min(100, Math.max(0, Number(job?.progress) || 0));
  const queuedHint = job && ['queued', 'running'].includes(job.status);

  return (
    <div className="min-h-screen">
      <Navbar />
      <main className="mx-auto max-w-5xl px-3 py-6 sm:px-6 sm:py-10">
        <button
          type="button"
          onClick={() => navigate('/arena')}
          className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300 cursor-pointer"
        >
          <ArrowLeft className="w-4 h-4" />
          Back to Arena
        </button>

        <motion.div initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} className="grid gap-4 lg:grid-cols-[1.1fr_0.9fr]">
          <Card className="p-5 sm:p-6">
            <div className="mb-5">
              <div className="text-caption text-amber-700 dark:text-amber-300">New Arena quiz</div>
              <h1 className="mt-1 text-2xl sm:text-3xl text-slate-900 dark:text-white">Generate a battle set</h1>
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                AI prepares a draft. You stay in control of every question and answer.
              </p>
            </div>

            <form onSubmit={handleSubmit} className="space-y-5">
              <div className="grid grid-cols-2 gap-2 rounded-2xl bg-slate-100 p-1 dark:bg-slate-800">
                {SOURCES.map(({ id, label, icon: Icon }) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => pickSource(id)}
                    className={`flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-semibold transition-colors cursor-pointer ${
                      source === id
                        ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-700 dark:text-white'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-300 dark:hover:text-white'
                    }`}
                  >
                    <Icon className="w-4 h-4" />
                    {label}
                    {id === 'pdf' && !isPremium && <Badge variant="amber">Premium</Badge>}
                  </button>
                ))}
              </div>

              {source === 'topic' ? (
                <div>
                  <label htmlFor="arena-topic" className={labelClass}>Topic</label>
                  <textarea
                    id="arena-topic"
                    value={topic}
                    onChange={(event) => setTopic(event.target.value)}
                    rows={3}
                    maxLength={120}
                    placeholder="e.g. The periodic table, the causes of World War I, or quadratic equations"
                    className={fieldClass}
                  />
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Keep it specific for sharper questions.</p>
                </div>
              ) : (
                <div>
                  <span className={labelClass}>PDF document</span>
                  <label
                    htmlFor="arena-pdf"
                    className="flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed border-slate-300 bg-slate-50 px-4 py-8 text-center transition-colors hover:border-amber-400 hover:bg-amber-50/50 dark:border-slate-700 dark:bg-slate-900/40 dark:hover:border-amber-500/60 dark:hover:bg-amber-950/10"
                  >
                    <UploadCloud className="w-8 h-8 text-amber-500" />
                    <span className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                      {file ? file.name : 'Choose a PDF to upload'}
                    </span>
                    <span className="text-xs text-slate-500 dark:text-slate-400">
                      {file ? `${(file.size / (1024 * 1024)).toFixed(1)} MB selected` : `Up to ${PDF_MAX_MB} MB`}
                    </span>
                  </label>
                  <input
                    id="arena-pdf"
                    type="file"
                    accept="application/pdf,.pdf"
                    className="sr-only"
                    onChange={(event) => pickFile(event.target.files?.[0])}
                  />
                </div>
              )}

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="arena-title" className={labelClass}>Title <span className="normal-case font-normal">(optional)</span></label>
                  <input
                    id="arena-title"
                    value={title}
                    onChange={(event) => setTitle(event.target.value)}
                    maxLength={120}
                    placeholder="Friday night showdown"
                    className={fieldClass}
                  />
                </div>
                <div>
                  <label htmlFor="arena-subject" className={labelClass}>Subject <span className="normal-case font-normal">(optional)</span></label>
                  <input
                    id="arena-subject"
                    value={subject}
                    onChange={(event) => setSubject(event.target.value)}
                    maxLength={120}
                    placeholder="Biology"
                    className={fieldClass}
                  />
                </div>
              </div>

              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label htmlFor="arena-count" className={labelClass}>Questions</label>
                  <input
                    id="arena-count"
                    type="number"
                    min={1}
                    max={questionLimit || 50}
                    value={count}
                    onChange={(event) => setCount(Number(event.target.value))}
                    className={fieldClass}
                  />
                  <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">Plan limit: {questionLimit} questions.</p>
                </div>
                <div>
                  <label htmlFor="arena-difficulty" className={labelClass}>Difficulty</label>
                  <select
                    id="arena-difficulty"
                    value={difficulty}
                    onChange={(event) => setDifficulty(event.target.value)}
                    className={fieldClass}
                  >
                    {DIFFICULTIES.map((item) => (
                      <option key={item.id} value={item.id}>{item.label}</option>
                    ))}
                  </select>
                </div>
              </div>

              <fieldset>
                <legend className={labelClass}>Question types</legend>
                <div className="flex flex-wrap gap-3">
                  {[
                    { id: 'mcq', label: 'Multiple choice', checked: wantMcq, set: setWantMcq },
                    { id: 'tf', label: 'True / false', checked: wantTf, set: setWantTf },
                  ].map((item) => (
                    <label key={item.id} className="inline-flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200">
                      <input
                        type="checkbox"
                        checked={item.checked}
                        onChange={(event) => item.set(event.target.checked)}
                        className="h-4 w-4 accent-amber-500"
                      />
                      {item.label}
                    </label>
                  ))}
                </div>
              </fieldset>

              <label className="flex items-start gap-2 text-sm text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  checked={autoPublish}
                  onChange={(event) => setAutoPublish(event.target.checked)}
                  className="mt-0.5 h-4 w-4 accent-amber-500"
                />
                Publish automatically when generation finishes
              </label>

              {error && (
                <div className="flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-300">
                  <TriangleAlert className="mt-0.5 w-4 h-4 flex-shrink-0" />
                  {error}
                </div>
              )}

              {job && (
                <div className="rounded-2xl border border-amber-200 bg-amber-50/70 p-4 dark:border-amber-500/30 dark:bg-amber-950/20">
                  <div className="mb-2 flex items-center justify-between text-sm">
                    <span className="font-semibold text-amber-800 dark:text-amber-200">
                      {job.status === 'succeeded' ? 'Draft ready' : job.status === 'failed' ? 'Generation failed' : 'Generating your quiz…'}
                    </span>
                    <span className="text-xs text-amber-700 dark:text-amber-300">{progress}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-amber-100 dark:bg-amber-900/50">
                    <div className="h-full rounded-full bg-amber-500 transition-all duration-500" style={{ width: `${progress}%` }} />
                  </div>
                  {queuedHint && (
                    <p className="mt-2 text-xs text-amber-700/90 dark:text-amber-300/80">
                      The Arena worker processes queued jobs. If this stalls, make sure the worker process is running.
                    </p>
                  )}
                </div>
              )}

              <Button type="submit" size="lg" fullWidth loading={submitting} icon={<Sparkles className="w-4 h-4" />}>
                {submitting ? 'Generating…' : 'Generate Arena quiz'}
              </Button>
            </form>
          </Card>

          <div className="space-y-4">
            <Card className="p-5">
              <h2 className="text-lg text-slate-900 dark:text-white">What happens next</h2>
              <ol className="mt-3 space-y-3 text-sm text-slate-600 dark:text-slate-300">
                {[
                  'We queue a durable generation job.',
                  'The Arena worker drafts questions with answer keys.',
                  'You review, edit, and publish the version you want to host.',
                ].map((step, index) => (
                  <li key={step} className="flex gap-2.5">
                    <span className="flex h-6 w-6 flex-shrink-0 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                      {index + 1}
                    </span>
                    {step}
                  </li>
                ))}
              </ol>
            </Card>
            <Card className="p-5">
              <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
                <FileText className="w-4 h-4 text-amber-500" />
                Draft control
              </div>
              <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                Generating never publishes automatically unless you ask it to. Nothing reaches players until you publish.
              </p>
              <div className="mt-3 flex items-center gap-2 text-xs text-emerald-700 dark:text-emerald-300">
                <CheckCircle2 className="w-4 h-4" />
                Answer keys stay on the host side.
              </div>
            </Card>
          </div>
        </motion.div>
      </main>
    </div>
  );
}
