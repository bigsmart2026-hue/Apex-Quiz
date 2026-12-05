import Card from '../ui/Card';

const ACCENTS = {
  amber: 'bg-amber-400',
  emerald: 'bg-emerald-400',
  sky: 'bg-sky-400',
  rose: 'bg-rose-400',
  slate: 'bg-slate-400',
};

function accentClass(accent) {
  return ACCENTS[accent] || ACCENTS.amber;
}

export function ArenaDashboardCard({ accent = 'amber', className = '', children }) {
  return (
    <Card className={`relative flex h-full flex-col overflow-hidden p-0 ${className}`}>
      <div className={`h-1.5 w-full ${accentClass(accent)}`} />
      <div className="flex flex-1 flex-col gap-4 p-4 sm:p-5">{children}</div>
    </Card>
  );
}

export function ArenaDashboardActions({ children }) {
  return (
    <div className="mt-auto border-t border-dashed border-amber-300/70 pt-3 dark:border-amber-400/30">
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

export function ArenaStatCard({ icon: Icon, label, value, accent = 'amber', sub }) {
  return (
    <Card className="relative flex flex-col gap-2 overflow-hidden p-3 pt-4 sm:flex-row sm:items-center sm:gap-3 sm:p-4 sm:pt-5">
      <div className={`absolute inset-x-0 top-0 h-1 ${accentClass(accent)}`} />
      <div className="flex h-9 w-9 items-center justify-center rounded-xl border border-amber-300 bg-white text-slate-700 dark:border-amber-400/40 dark:bg-slate-900 dark:text-slate-200 sm:h-10 sm:w-10">
        <Icon className="h-4 w-4 sm:h-5 sm:w-5" />
      </div>
      <div className="min-w-0">
        <p className="text-xl font-semibold leading-none text-slate-900 dark:text-white sm:text-2xl">{value}</p>
        <p className="mt-1 text-[11px] leading-tight text-slate-500 dark:text-slate-400 sm:text-xs">{label}</p>
        {sub && <p className="mt-0.5 text-[10px] leading-tight text-slate-400 dark:text-slate-500">{sub}</p>}
      </div>
    </Card>
  );
}
