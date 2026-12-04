import { useState } from 'react';
import { Download } from 'lucide-react';
import Button from './ui/Button';
import { toast } from '../store/useToastStore';
import { downloadResultCard } from '../utils/resultCardImage';

export default function DownloadResultCardButton({
  payload,
  label = 'Save card',
  variant = 'secondary',
  size = 'md',
}) {
  const [saving, setSaving] = useState(false);

  const handleDownload = async () => {
    setSaving(true);
    try {
      await downloadResultCard(payload);
      toast.success('Result card saved', 'Share the PNG anywhere.');
    } catch (error) {
      toast.error('Could not save result card', error.message);
    } finally {
      setSaving(false);
    }
  };

  return (
    <Button
      variant={variant}
      size={size}
      icon={<Download className="h-4 w-4" />}
      onClick={handleDownload}
      loading={saving}
    >
      {label}
    </Button>
  );
}
