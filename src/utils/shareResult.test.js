import { describe, expect, it } from 'vitest';
import {
  buildShareUrl,
  decodeSharePayload,
  encodeSharePayload,
} from './shareResult';

describe('shareResult', () => {
  it('round-trips unicode result payloads', () => {
    const payload = {
      kind: 'quiz',
      title: 'Naija Trivia 🇳🇬',
      score: 8,
      total: 10,
      accuracy: 80,
      nickname: 'Odogwu',
    };

    const decoded = decodeSharePayload(encodeSharePayload(payload));

    expect(decoded).toMatchObject(payload);
    expect(decoded.v).toBe(1);
  });

  it('round-trips Arena standings', () => {
    const payload = {
      kind: 'arena',
      title: 'Friday Night Battle',
      standings: [
        { display_name: 'Ada', nickname: 'Jagaban', score: 240, rank: 1 },
      ],
    };

    expect(decodeSharePayload(encodeSharePayload(payload))).toMatchObject(payload);
  });

  it('rejects invalid or unsupported payloads', () => {
    expect(decodeSharePayload('not-base64!')).toBeNull();
    expect(decodeSharePayload('')).toBeNull();
    expect(decodeSharePayload(encodeSharePayload({ kind: 'unknown' }))).toBeNull();
  });

  it('builds a public share URL', () => {
    const url = buildShareUrl({ kind: 'quiz', title: 'Test', score: 1, total: 2 });
    expect(url).toContain('/share/');
    expect(url).not.toContain('=');
  });
});
