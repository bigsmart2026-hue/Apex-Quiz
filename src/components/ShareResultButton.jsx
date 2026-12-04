import { useState } from 'react';
import { Share2 } from 'lucide-react';
import Button from './ui/Button';
import { toast } from '../store/useToastStore';
import { buildShareUrl, shareOrCopy } from '../utils/shareResult';
import { createResultCardBlob, resultCardFileName } from '../utils/resultCardImage';

function supportsFileShare() {
  return (
    typeof File === 'function'
    && typeof navigator !== 'undefined'
    && typeof navigator.share === 'function'
    && typeof navigator.canShare === 'function'
  );
}

function canShareImage() {
  try {
    const probe = new File([new Blob([])], 'card.png', { type: 'image/png' });
    return navigator.canShare({ files: [probe] });
  } catch {
    return false;
  }
}

export default function ShareResultButton({
  payload,
  text,
  title,
  label = 'Share Result',
  variant = 'outline',
  size = 'md',
}) {
  const [sharing, setSharing] = useState(false);

  const handleShare = async () => {
    setSharing(true);
    try {
      const shareTitle = title || payload?.title || 'My quiz result';

      if (supportsFileShare() && canShareImage()) {
        try {
          const blob = await createResultCardBlob(payload);
          const file = new File([blob], resultCardFileName(payload), {
            type: 'image/png',
          });
          await navigator.share({ files: [file], title: shareTitle, text });
          toast.success('Result card shared');
          return;
        } catch (error) {
          if (error?.name === 'AbortError') return;
        }
      }

      const result = await shareOrCopy({
        title: shareTitle,
        text,
        url: buildShareUrl(payload),
      });
      if (result === 'copied') {
        toast.success('Share link copied', 'Send it to a friend.');
      } else if (result === 'shared') {
        toast.success('Result shared');
      }
    } catch (error) {
      toast.error('Could not share result', error.message);
    } finally {
      setSharing(false);
    }
  };

  return (
    <Button
      variant={variant}
      size={size}
      icon={<Share2 className="h-4 w-4" />}
      onClick={handleShare}
      loading={sharing}
    >
      {label}
    </Button>
  );
}
