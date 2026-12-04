import { describe, expect, it } from 'vitest';
import { resultCardFileName } from './resultCardImage';

describe('resultCardFileName', () => {
  it('creates a readable quiz file name', () => {
    expect(resultCardFileName({ kind: 'quiz', title: 'Naija Trivia!' })).toBe(
      'naija-trivia-quiz-result.png',
    );
  });

  it('creates a readable Arena file name', () => {
    expect(resultCardFileName({ kind: 'arena', title: 'Friday Night Battle' })).toBe(
      'friday-night-battle-arena-result.png',
    );
  });

  it('falls back for missing titles', () => {
    expect(resultCardFileName({ kind: 'quiz' })).toBe('apex-quiz-quiz-result.png');
  });
});
