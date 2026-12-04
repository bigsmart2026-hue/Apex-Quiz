import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import ShareResultButton from './ShareResultButton';

const mocks = vi.hoisted(() => ({
  createResultCardBlob: vi.fn(),
  resultCardFileName: vi.fn(() => 'naija-trivia-quiz-result.png'),
  buildShareUrl: vi.fn(() => 'https://example.com/share/test'),
  shareOrCopy: vi.fn(),
}));

vi.mock('../utils/resultCardImage', () => ({
  createResultCardBlob: mocks.createResultCardBlob,
  resultCardFileName: mocks.resultCardFileName,
}));

vi.mock('../utils/shareResult', () => ({
  buildShareUrl: mocks.buildShareUrl,
  shareOrCopy: mocks.shareOrCopy,
}));

vi.mock('../store/useToastStore', () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

const payload = { kind: 'quiz', title: 'Naija Trivia', score: 8, total: 10 };

describe('ShareResultButton', () => {
  beforeEach(() => {
    mocks.createResultCardBlob.mockReset();
    mocks.createResultCardBlob.mockResolvedValue(new Blob(['png'], { type: 'image/png' }));
    mocks.shareOrCopy.mockReset();
  });

  afterEach(() => {
    delete navigator.share;
    delete navigator.canShare;
  });

  it('shares a generated PNG when file sharing is supported', async () => {
    const share = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, 'share', { configurable: true, value: share });
    Object.defineProperty(navigator, 'canShare', {
      configurable: true,
      value: () => true,
    });

    render(<ShareResultButton payload={payload} text="I scored 8/10" />);
    await userEvent.click(screen.getByRole('button', { name: /share result/i }));

    await waitFor(() => expect(share).toHaveBeenCalledTimes(1));
    expect(mocks.createResultCardBlob).toHaveBeenCalledWith(payload);
    const sharePayload = share.mock.calls[0][0];
    expect(sharePayload.title).toBe('Naija Trivia');
    expect(sharePayload.files[0].name).toBe('naija-trivia-quiz-result.png');
    expect(sharePayload.files[0].type).toBe('image/png');
    expect(mocks.shareOrCopy).not.toHaveBeenCalled();
  });

  it('falls back to the share link when file sharing is unavailable', async () => {
    mocks.shareOrCopy.mockResolvedValue('copied');

    render(<ShareResultButton payload={payload} text="I scored 8/10" />);
    await userEvent.click(screen.getByRole('button', { name: /share result/i }));

    await waitFor(() => expect(mocks.shareOrCopy).toHaveBeenCalledTimes(1));
    expect(mocks.buildShareUrl).toHaveBeenCalledWith(payload);
    expect(mocks.createResultCardBlob).not.toHaveBeenCalled();
  });
});
