/**
 * Base glass card. Extend with className for padding/width.
 */
export default function Card({ className = '', children }) {
  return (
    <div
      className={`bg-white dark:bg-slate-800 rounded-2xl border border-amber-300 dark:border-amber-400/40 shadow-sm ${className}`}
    >
      {children}
    </div>
  );
}