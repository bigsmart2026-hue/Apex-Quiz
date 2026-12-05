import { useEffect } from 'react';
import { X } from 'lucide-react';
import JoinQrCard from './JoinQrCard';

export default function JoinQrModal({ open, onClose, title, ...cardProps }) {
  useEffect(() => {
    if (!open) return undefined;
    const onKey = (event) => {
      if (event.key === 'Escape') onClose?.();
    };
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      document.body.style.overflow = previousOverflow;
    };
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      role="presentation"
      onClick={onClose}
      className="fixed inset-0 z-[60] flex items-center justify-center bg-slate-950/60 p-4 backdrop-blur-sm"
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title || 'Join QR code'}
        onClick={(event) => event.stopPropagation()}
        className="relative w-full max-w-sm rounded-2xl border border-amber-300 bg-white p-5 shadow-2xl dark:border-amber-400/40 dark:bg-slate-800"
      >
        <button
          type="button"
          onClick={onClose}
          aria-label="Close QR code"
          className="absolute right-3 top-3 rounded-lg p-1.5 text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-slate-700 dark:hover:text-slate-200"
        >
          <X className="h-4 w-4" />
        </button>
        <JoinQrCard title={title} {...cardProps} />
      </div>
    </div>
  );
}
