import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowLeft, ListChecks, Plus, Rocket, Save, Trash2, TriangleAlert, X,
} from 'lucide-react';
import Navbar from '../components/Navbar';
import Card from '../components/ui/Card';
import Button from '../components/ui/Button';
import Badge from '../components/ui/Badge';
import { toast } from '../store/useToastStore';
import {
  arenaErrorMessage, getArenaDraft, getArenaQuiz, getArenaVersion, publishArenaQuiz, updateArenaQuiz,
} from '../services/backend/arenaService';

const DIFFICULTIES = [
  { id: '', label: 'Not set' },
  { id: 'easy', label: 'Easy' },
  { id: 'medium', label: 'Medium' },
  { id: 'hard', label: 'Hard' },
];

const fieldClass =
  'w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none transition-colors placeholder:text-slate-400 focus:border-amber-400 focus:ring-2 focus:ring-amber-500/20 dark:border-slate-700 dark:bg-slate-900 dark:text-white dark:placeholder:text-slate-500';

const labelClass = 'mb-1 block text-[11px] font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400';

let keyCounter = 0;
const nextKey = () => `arena_q_${Date.now()}_${++keyCounter}`;

function blankQuestion() {
  return {
    key: nextKey(),
    type: 'mcq',
    prompt: '',
    options: [{ id: 'a', text: '' }, { id: 'b', text: '' }],
    correctOptionId: 'a',
    difficulty: 'medium',
    topicTags: '',
    explanation: '',
    sourceReference: '',
  };
}

function toEditable(question) {
  const type = question.type === 'true_false' ? 'true_false' : 'mcq';
  const rawOptions = type === 'true_false'
    ? [{ id: 'true', text: 'True' }, { id: 'false', text: 'False' }]
    : (question.options || []).map((option) => ({ id: option.id, text: option.text }));
  const options = rawOptions.length >= 2 ? rawOptions : [{ id: 'a', text: '' }, { id: 'b', text: '' }];
  return {
    key: question.id || nextKey(),
    type,
    prompt: question.prompt || '',
    options,
    correctOptionId: question.correct_option_id || options[0]?.id || 'a',
    difficulty: question.difficulty || '',
    topicTags: (question.topic_tags || []).join(', '),
    explanation: question.explanation || '',
    sourceReference: question.source_reference || '',
  };
}

function toPayload(question) {
  const type = question.type === 'true_false' ? 'true_false' : 'mcq';
  const options = type === 'true_false'
    ? [{ id: 'true', text: 'True' }, { id: 'false', text: 'False' }]
    : question.options.map((option) => ({ id: option.id, text: option.text.trim() }));
  return {
    type,
    prompt: question.prompt.trim(),
    options,
    correct_option_id: question.correctOptionId,
    difficulty: question.difficulty || null,
    topic_tags: question.topicTags
      .split(',')
      .map((tag) => tag.trim())
      .filter(Boolean)
      .slice(0, 20),
    explanation: question.explanation.trim() || null,
    source_reference: question.sourceReference.trim() || null,
  };
}

function validate(meta, questions, { requireQuestions = false } = {}) {
  if (!meta.title.trim()) return 'Give the quiz a title before saving.';
  if (requireQuestions && !questions.length) return 'Add at least one question before publishing.';

  for (let index = 0; index < questions.length; index += 1) {
    const question = questions[index];
    const label = `Question ${index + 1}`;
    if (!question.prompt.trim()) return `${label} needs a prompt.`;

    if (question.type === 'true_false') {
      if (!['true', 'false'].includes(question.correctOptionId)) {
        return `${label} needs True or False marked as correct.`;
      }
      continue;
    }

    const texts = question.options.map((option) => option.text.trim());
    if (texts.length < 2) return `${label} needs at least two options.`;
    if (texts.length > 4) return `${label} can have at most four options.`;
    if (texts.some((text) => !text)) return `${label} has an empty option.`;
    const normalized = texts.map((text) => text.toLowerCase());
    if (new Set(normalized).size !== normalized.length) return `${label} has duplicate options.`;
    if (!question.options.some((option) => option.id === question.correctOptionId)) {
      return `${label} needs a correct option selected.`;
    }
  }
  return null;
}

function convertType(question, nextType) {
  if (question.type === nextType) return question;
  if (nextType === 'true_false') {
    return {
      ...question,
      type: 'true_false',
      options: [{ id: 'true', text: 'True' }, { id: 'false', text: 'False' }],
      correctOptionId: 'true',
    };
  }
  return {
    ...question,
    type: 'mcq',
    options: [{ id: 'a', text: '' }, { id: 'b', text: '' }],
    correctOptionId: 'a',
  };
}

function QuestionCard({ index, question, onChange, onRemove }) {
  const update = (patch) => onChange(index, { ...question, ...patch });
  const setOptionText = (optionIndex, text) => {
    const options = question.options.map((option, position) => (
      position === optionIndex ? { ...option, text } : option
    ));
    update({ options });
  };
  const addOption = () => {
    if (question.options.length >= 4) return;
    const id = `opt_${Date.now()}_${question.options.length}`;
    update({ options: [...question.options, { id, text: '' }] });
  };
  const removeOption = (optionIndex) => {
    if (question.options.length <= 2) return;
    const removed = question.options[optionIndex];
    const options = question.options.filter((_, position) => position !== optionIndex);
    update({
      options,
      correctOptionId: removed.id === question.correctOptionId ? options[0].id : question.correctOptionId,
    });
  };

  return (
    <Card className="p-4 sm:p-5">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-full bg-amber-100 text-xs font-bold text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
            {index + 1}
          </span>
          <select
            value={question.type}
            onChange={(event) => onChange(index, convertType(question, event.target.value))}
            className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-xs font-semibold text-slate-700 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
            aria-label={`Question ${index + 1} type`}
          >
            <option value="mcq">Multiple choice</option>
            <option value="true_false">True / false</option>
          </select>
        </div>
        <button
          type="button"
          onClick={() => onRemove(index)}
          className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-rose-600 hover:bg-rose-50 dark:text-rose-300 dark:hover:bg-rose-950/30 cursor-pointer"
        >
          <Trash2 className="w-3.5 h-3.5" />
          Remove
        </button>
      </div>

      <div className="space-y-3">
        <div>
          <label htmlFor={`prompt-${question.key}`} className={labelClass}>Prompt</label>
          <textarea
            id={`prompt-${question.key}`}
            value={question.prompt}
            onChange={(event) => update({ prompt: event.target.value })}
            rows={2}
            maxLength={5000}
            placeholder="Type the question exactly as players will see it"
            className={fieldClass}
          />
        </div>

        <div>
          <span className={labelClass}>Options · select the correct answer</span>
          <div className="space-y-2">
            {question.options.map((option, optionIndex) => (
              <div key={option.id} className="flex items-center gap-2">
                <input
                  type="radio"
                  name={`correct-${question.key}`}
                  checked={question.correctOptionId === option.id}
                  onChange={() => update({ correctOptionId: option.id })}
                  className="h-4 w-4 flex-shrink-0 accent-amber-500"
                  aria-label={`Mark option ${optionIndex + 1} correct`}
                />
                <input
                  value={option.text}
                  onChange={(event) => setOptionText(optionIndex, event.target.value)}
                  disabled={question.type === 'true_false'}
                  maxLength={500}
                  placeholder={`Option ${optionIndex + 1}`}
                  className={`${fieldClass} disabled:bg-slate-100 disabled:text-slate-500 dark:disabled:bg-slate-800 dark:disabled:text-slate-400`}
                />
                {question.type === 'mcq' && question.options.length > 2 && (
                  <button
                    type="button"
                    onClick={() => removeOption(optionIndex)}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-500 dark:hover:bg-rose-950/30 cursor-pointer"
                    aria-label={`Remove option ${optionIndex + 1}`}
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>
            ))}
          </div>
          {question.type === 'mcq' && question.options.length < 4 && (
            <button
              type="button"
              onClick={addOption}
              className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-amber-700 hover:text-amber-800 dark:text-amber-300 dark:hover:text-amber-200 cursor-pointer"
            >
              <Plus className="w-3.5 h-3.5" />
              Add option
            </button>
          )}
        </div>

        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor={`difficulty-${question.key}`} className={labelClass}>Difficulty</label>
            <select
              id={`difficulty-${question.key}`}
              value={question.difficulty}
              onChange={(event) => update({ difficulty: event.target.value })}
              className={fieldClass}
            >
              {DIFFICULTIES.map((item) => (
                <option key={item.id || 'unset'} value={item.id}>{item.label}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor={`tags-${question.key}`} className={labelClass}>Topic tags</label>
            <input
              id={`tags-${question.key}`}
              value={question.topicTags}
              onChange={(event) => update({ topicTags: event.target.value })}
              placeholder="cells, energy, exam"
              maxLength={300}
              className={fieldClass}
            />
          </div>
        </div>

        <div>
          <label htmlFor={`explanation-${question.key}`} className={labelClass}>Explanation <span className="normal-case font-normal">(optional)</span></label>
          <textarea
            id={`explanation-${question.key}`}
            value={question.explanation}
            onChange={(event) => update({ explanation: event.target.value })}
            rows={2}
            maxLength={3000}
            placeholder="Shown after the reveal to explain the answer"
            className={fieldClass}
          />
        </div>
      </div>
    </Card>
  );
}

export default function ArenaEditorPage() {
  const { quizId } = useParams();
  const navigate = useNavigate();

  const [quiz, setQuiz] = useState(null);
  const [meta, setMeta] = useState({ title: '', subject: '', topic: '', difficulty: '' });
  const [questions, setQuestions] = useState([]);
  const [isDraft, setIsDraft] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [publishing, setPublishing] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const detail = await getArenaQuiz(quizId);
      setQuiz(detail);
      setMeta({
        title: detail.title || '',
        subject: detail.subject || '',
        topic: detail.topic || '',
        difficulty: detail.difficulty || '',
      });

      let version = null;
      if (detail.draft_version_id) {
        version = await getArenaDraft(quizId);
        setIsDraft(true);
      } else if (detail.current_version_id) {
        version = await getArenaVersion(quizId, detail.current_version_id);
        setIsDraft(false);
      }
      setQuestions((version?.questions || []).map(toEditable));
    } catch (err) {
      setError(arenaErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [quizId]);

  useEffect(() => {
    load();
  }, [load]);

  const updateQuestion = (index, nextQuestion) => {
    setQuestions((current) => current.map((question, position) => (
      position === index ? nextQuestion : question
    )));
  };

  const removeQuestion = (index) => {
    setQuestions((current) => current.filter((_, position) => position !== index));
  };

  const addQuestion = () => {
    setQuestions((current) => [...current, blankQuestion()]);
  };

  const persist = useCallback(async ({ silent = false } = {}) => {
    const validation = validate(meta, questions);
    if (validation) {
      setError(validation);
      if (!silent) toast.error('Check the quiz', validation);
      return null;
    }

    setSaving(true);
    setError(null);
    try {
      const updated = await updateArenaQuiz(quizId, {
        title: meta.title.trim(),
        subject: meta.subject.trim() || null,
        topic: meta.topic.trim() || null,
        difficulty: meta.difficulty || null,
        questions: questions.map(toPayload),
      });
      setQuiz(updated);
      setIsDraft(true);
      if (!silent) toast.success('Draft saved', 'Your latest edits are stored.');
      return updated;
    } catch (err) {
      const message = arenaErrorMessage(err);
      setError(message);
      if (!silent) toast.error('Could not save draft', message);
      return null;
    } finally {
      setSaving(false);
    }
  }, [meta, questions, quizId]);

  const handlePublish = async () => {
    const validation = validate(meta, questions, { requireQuestions: true });
    if (validation) {
      setError(validation);
      toast.error('Not ready to publish', validation);
      return;
    }
    setPublishing(true);
    try {
      const saved = await persist({ silent: true });
      if (!saved) return;
      await publishArenaQuiz(quizId);
      toast.success('Arena quiz published', 'Players can now receive the published version.');
      await load();
    } catch (err) {
      const message = arenaErrorMessage(err);
      setError(message);
      toast.error('Publish failed', message);
    } finally {
      setPublishing(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen">
        <Navbar />
        <main className="mx-auto max-w-5xl px-3 py-10 sm:px-6">
          <div className="h-10 w-48 animate-pulse rounded-xl bg-slate-200 dark:bg-slate-800" />
          <div className="mt-6 grid gap-4 lg:grid-cols-[0.9fr_1.1fr]">
            <div className="h-64 animate-pulse rounded-2xl bg-slate-200 dark:bg-slate-800" />
            <div className="space-y-4">
              <div className="h-40 animate-pulse rounded-2xl bg-slate-200 dark:bg-slate-800" />
              <div className="h-40 animate-pulse rounded-2xl bg-slate-200 dark:bg-slate-800" />
            </div>
          </div>
        </main>
      </div>
    );
  }

  if (!quiz) {
    return (
      <div className="min-h-screen">
        <Navbar />
        <main className="mx-auto max-w-3xl px-3 py-10 sm:px-6">
          <button
            type="button"
            onClick={() => navigate('/arena')}
            className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-600 hover:text-amber-600 dark:text-slate-300 dark:hover:text-amber-300 cursor-pointer"
          >
            <ArrowLeft className="w-4 h-4" />
            Back to Arena
          </button>
          <Card className="p-6 text-center">
            <TriangleAlert className="mx-auto w-8 h-8 text-rose-500" />
            <h1 className="mt-3 text-xl text-slate-900 dark:text-white">Quiz unavailable</h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{error}</p>
            <div className="mt-4 flex justify-center gap-2">
              <Button variant="outline" onClick={load}>Try again</Button>
              <Button onClick={() => navigate('/arena')}>Back to Arena</Button>
            </div>
          </Card>
        </main>
      </div>
    );
  }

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

        <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={quiz.status === 'published' ? 'emerald' : 'amber'}>
                {quiz.status}
              </Badge>
              <span className="text-xs text-slate-500 dark:text-slate-400">
                {isDraft ? 'Editing draft' : 'Viewing published version'}
                {quiz.current_version_number ? ` · v${quiz.current_version_number} live` : ''}
              </span>
            </div>
            <h1 className="mt-2 text-2xl sm:text-3xl text-slate-900 dark:text-white">{meta.title || quiz.title}</h1>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
              {questions.length} question{questions.length === 1 ? '' : 's'} in this version
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <Button
              variant="outline"
              icon={<Save className="w-4 h-4" />}
              onClick={() => persist()}
              loading={saving}
              disabled={publishing}
            >
              Save draft
            </Button>
            <Button
              icon={<Rocket className="w-4 h-4" />}
              onClick={handlePublish}
              loading={publishing}
              disabled={saving}
            >
              Publish
            </Button>
          </div>
        </motion.div>

        {!isDraft && (
          <div className="mb-4 rounded-2xl border border-amber-200 bg-amber-50/80 px-4 py-3 text-sm text-amber-800 dark:border-amber-500/30 dark:bg-amber-950/20 dark:text-amber-200">
            You are viewing a published version. Saving or publishing edits creates a new draft, and players keep the current version until you publish again.
          </div>
        )}

        {error && (
          <div className="mb-4 flex items-start gap-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2.5 text-sm text-rose-700 dark:border-rose-900/60 dark:bg-rose-950/30 dark:text-rose-300">
            <TriangleAlert className="mt-0.5 w-4 h-4 flex-shrink-0" />
            {error}
          </div>
        )}

        <div className="grid gap-4 lg:grid-cols-[0.85fr_1.15fr]">
          <div className="space-y-4">
            <Card className="p-4 sm:p-5">
              <div className="mb-3 flex items-center gap-2">
                <ListChecks className="w-4 h-4 text-amber-500" />
                <h2 className="text-lg text-slate-900 dark:text-white">Quiz details</h2>
              </div>
              <div className="space-y-3">
                <div>
                  <label htmlFor="arena-title" className={labelClass}>Title</label>
                  <input
                    id="arena-title"
                    value={meta.title}
                    onChange={(event) => setMeta((current) => ({ ...current, title: event.target.value }))}
                    maxLength={120}
                    className={fieldClass}
                  />
                </div>
                <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-1">
                  <div>
                    <label htmlFor="arena-subject" className={labelClass}>Subject</label>
                    <input
                      id="arena-subject"
                      value={meta.subject}
                      onChange={(event) => setMeta((current) => ({ ...current, subject: event.target.value }))}
                      maxLength={120}
                      className={fieldClass}
                    />
                  </div>
                  <div>
                    <label htmlFor="arena-topic" className={labelClass}>Topic</label>
                    <input
                      id="arena-topic"
                      value={meta.topic}
                      onChange={(event) => setMeta((current) => ({ ...current, topic: event.target.value }))}
                      maxLength={120}
                      className={fieldClass}
                    />
                  </div>
                </div>
                <div>
                  <label htmlFor="arena-difficulty" className={labelClass}>Difficulty</label>
                  <select
                    id="arena-difficulty"
                    value={meta.difficulty}
                    onChange={(event) => setMeta((current) => ({ ...current, difficulty: event.target.value }))}
                    className={fieldClass}
                  >
                    {DIFFICULTIES.map((item) => (
                      <option key={item.id || 'unset'} value={item.id}>{item.label}</option>
                    ))}
                  </select>
                </div>
              </div>
            </Card>

            <Card className="p-4 text-sm text-slate-600 dark:text-slate-300">
              <p className="font-semibold text-slate-900 dark:text-white">Publishing checklist</p>
              <ul className="mt-2 space-y-1.5">
                <li>• Every question has a prompt and a marked answer.</li>
                <li>• Multiple-choice questions have 2–4 unique options.</li>
                <li>• Saving never publishes; players stay on the live version.</li>
              </ul>
            </Card>
          </div>

          <div className="space-y-3">
            {questions.map((question, index) => (
              <QuestionCard
                key={question.key}
                index={index}
                question={question}
                onChange={updateQuestion}
                onRemove={removeQuestion}
              />
            ))}

            <Button
              variant="outline"
              fullWidth
              icon={<Plus className="w-4 h-4" />}
              onClick={addQuestion}
            >
              Add question
            </Button>
          </div>
        </div>
      </main>
    </div>
  );
}
