import { useState } from 'react';
import QRCode from 'react-qr-code';
import { Check, Copy, QrCode } from 'lucide-react';
import Button from '../ui/Button';
import { toast } from '../../store/useToastStore';

export default function JoinQrCard({
  value,
  pin,
  inviteCode,
  title = 'Scan to join',
  description,
  size = 168,
}) {
  const [copied, setCopied] = useState(false);

  if (!value) return null;

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(true);
      toast.success('Join link copied', value);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error('Copy failed', value);
    }
  };

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2 text-sm font-semibold text-slate-900 dark:text-white">
        <QrCode className="h-4 w-4 text-amber-500" />
        {title}
      </div>

      <div className="flex flex-col items-center gap-3 rounded-2xl border border-amber-300 bg-white p-4 dark:border-amber-400/40">
        <div className="rounded-xl bg-white p-2">
          <QRCode value={value} size={size} bgColor="#ffffff" fgColor="#0f172a" />
        </div>

        <p className="break-all text-center text-xs text-slate-500 dark:text-slate-400">
          {value}
        </p>

        {(pin || inviteCode) && (
          <div className="flex flex-wrap items-center justify-center gap-2 text-xs font-semibold">
            {pin && (
              <span className="rounded-lg bg-amber-100 px-2 py-1 text-amber-700 dark:bg-amber-900/40 dark:text-amber-300">
                PIN {pin}
              </span>
            )}
            {inviteCode && (
              <span className="rounded-lg bg-slate-100 px-2 py-1 font-mono tracking-[0.15em] text-slate-700 dark:bg-slate-900 dark:text-slate-300">
                {inviteCode}
              </span>
            )}
          </div>
        )}

        <Button
          size="sm"
          variant="outline"
          icon={copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
          onClick={handleCopy}
          className="w-full"
        >
          {copied ? 'Copied' : 'Copy join link'}
        </Button>
      </div>

      {description && (
        <p className="text-xs text-slate-500 dark:text-slate-400">{description}</p>
      )}
    </div>
  );
}
