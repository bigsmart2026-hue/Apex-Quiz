const CARD_WIDTH = 1080;
const CARD_HEIGHT = 1350;

let logoPromise;

function loadImage(src) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error('Could not load the Apex logo.'));
    image.src = src;
  });
}

function getLogo() {
  if (!logoPromise) {
    logoPromise = loadImage('/logo-emblem-512.png').catch(() => null);
  }
  return logoPromise;
}

function roundRect(ctx, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2);
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + width, y, x + width, y + height, r);
  ctx.arcTo(x + width, y + height, x, y + height, r);
  ctx.arcTo(x, y + height, x, y, r);
  ctx.arcTo(x, y, x + width, y, r);
  ctx.closePath();
}

function fillRoundRect(ctx, x, y, width, height, radius, fillStyle) {
  roundRect(ctx, x, y, width, height, radius);
  ctx.fillStyle = fillStyle;
  ctx.fill();
}

function strokeRoundRect(ctx, x, y, width, height, radius, strokeStyle, lineWidth = 2) {
  roundRect(ctx, x, y, width, height, radius);
  ctx.strokeStyle = strokeStyle;
  ctx.lineWidth = lineWidth;
  ctx.stroke();
}

function wrapText(ctx, text, maxWidth, maxLines) {
  const words = String(text || '').trim().split(/\s+/).filter(Boolean);
  if (!words.length) return [''];

  const lines = [];
  let line = '';
  let index = 0;

  while (index < words.length) {
    const word = words[index];
    const candidate = line ? `${line} ${word}` : word;
    if (ctx.measureText(candidate).width <= maxWidth) {
      line = candidate;
      index += 1;
      continue;
    }
    if (line) {
      lines.push(line);
      line = '';
      if (lines.length === maxLines) break;
      continue;
    }
    line = word;
    index += 1;
  }

  if (line && lines.length < maxLines) lines.push(line);

  if (index < words.length && lines.length === maxLines) {
    let last = lines[maxLines - 1];
    while (last && ctx.measureText(`${last}…`).width > maxWidth) {
      last = last.slice(0, -1);
    }
    lines[maxLines - 1] = `${last.replace(/\s+$/, '')}…`;
  }
  return lines;
}

function drawTextBlock(ctx, text, x, y, options) {
  const {
    font,
    color,
    maxWidth,
    lineHeight,
    maxLines = 1,
    align = 'left',
  } = options;
  ctx.font = font;
  ctx.fillStyle = color;
  ctx.textAlign = align;
  const lines = wrapText(ctx, text, maxWidth, maxLines);
  lines.forEach((line, index) => {
    ctx.fillText(line, x, y + index * lineHeight);
  });
  ctx.textAlign = 'left';
  return y + lines.length * lineHeight;
}

function drawPill(ctx, text, x, y, options = {}) {
  const {
    height = 52,
    font = '700 20px Inter, sans-serif',
    color = '#fde68a',
    background = 'rgba(251, 191, 36, 0.12)',
    border = 'rgba(251, 191, 36, 0.28)',
    padding = 24,
  } = options;
  ctx.font = font;
  const width = ctx.measureText(text).width + padding * 2;
  fillRoundRect(ctx, x, y, width, height, height / 2, background);
  strokeRoundRect(ctx, x, y, width, height, height / 2, border);
  ctx.fillStyle = color;
  ctx.textAlign = 'center';
  ctx.fillText(text, x + width / 2, y + height / 2 + 7);
  ctx.textAlign = 'left';
  return width;
}

function formatTime(ms) {
  const seconds = Math.round(Number(ms || 0) / 1000);
  if (!seconds) return '—';
  const minutes = Math.floor(seconds / 60);
  return minutes > 0 ? `${minutes}m ${seconds % 60}s` : `${seconds}s`;
}

function formatDate(value) {
  if (!value) return '';
  try {
    return new Date(value).toLocaleDateString(undefined, {
      month: 'short',
      day: 'numeric',
      year: 'numeric',
    });
  } catch {
    return '';
  }
}

function drawBackground(ctx) {
  ctx.fillStyle = '#07111f';
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  const amber = ctx.createRadialGradient(40, 40, 0, 40, 40, 760);
  amber.addColorStop(0, 'rgba(251, 191, 36, 0.24)');
  amber.addColorStop(1, 'rgba(251, 191, 36, 0)');
  ctx.fillStyle = amber;
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  const emerald = ctx.createRadialGradient(
    CARD_WIDTH - 20,
    CARD_HEIGHT - 10,
    0,
    CARD_WIDTH - 20,
    CARD_HEIGHT - 10,
    780,
  );
  emerald.addColorStop(0, 'rgba(52, 211, 153, 0.14)');
  emerald.addColorStop(1, 'rgba(52, 211, 153, 0)');
  ctx.fillStyle = emerald;
  ctx.fillRect(0, 0, CARD_WIDTH, CARD_HEIGHT);

  ctx.strokeStyle = 'rgba(255, 255, 255, 0.035)';
  ctx.lineWidth = 1;
  for (let x = 0; x <= CARD_WIDTH; x += 54) {
    ctx.beginPath();
    ctx.moveTo(x, 0);
    ctx.lineTo(x, CARD_HEIGHT);
    ctx.stroke();
  }
  for (let y = 0; y <= CARD_HEIGHT; y += 54) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(CARD_WIDTH, y);
    ctx.stroke();
  }
}

function drawBrand(ctx, logo, date) {
  if (logo) {
    ctx.save();
    ctx.shadowColor = 'rgba(251, 191, 36, 0.35)';
    ctx.shadowBlur = 28;
    ctx.drawImage(logo, 72, 56, 104, 104);
    ctx.restore();
  }

  const gold = ctx.createLinearGradient(0, 88, 0, 140);
  gold.addColorStop(0, '#fff2b8');
  gold.addColorStop(0.55, '#fbbf24');
  gold.addColorStop(1, '#d97706');
  ctx.font = '600 44px "DM Serif Display", Georgia, serif';
  ctx.fillStyle = gold;
  ctx.fillText('APEX QUIZ', 194, 124);
  ctx.font = '700 15px Inter, sans-serif';
  ctx.fillStyle = 'rgba(255, 255, 255, 0.32)';
  ctx.fillText('PLAY. COMPETE. RISE.', 196, 150);

  const badge = 'SHARED RESULT';
  ctx.font = '700 17px Inter, sans-serif';
  const badgeWidth = ctx.measureText(badge).width + 42;
  const badgeX = CARD_WIDTH - 72 - badgeWidth;
  drawPill(ctx, badge, badgeX, 74, {
    height: 46,
    font: '700 17px Inter, sans-serif',
    color: '#fde68a',
    background: 'rgba(251, 191, 36, 0.1)',
    border: 'rgba(251, 191, 36, 0.25)',
    padding: 21,
  });
  if (date) {
    ctx.font = '600 18px Inter, sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.38)';
    ctx.textAlign = 'right';
    ctx.fillText(date, CARD_WIDTH - 72, 154);
    ctx.textAlign = 'left';
  }
}

function drawAccuracyRing(ctx, accuracy, centerX, centerY, radius) {
  const start = -Math.PI / 2;
  const end = start + (Math.PI * 2 * accuracy) / 100;

  ctx.beginPath();
  ctx.arc(centerX, centerY, radius, 0, Math.PI * 2);
  ctx.strokeStyle = 'rgba(255, 255, 255, 0.08)';
  ctx.lineWidth = 18;
  ctx.stroke();

  if (accuracy > 0) {
    const ring = ctx.createLinearGradient(centerX - radius, centerY - radius, centerX + radius, centerY + radius);
    ring.addColorStop(0, '#fde68a');
    ring.addColorStop(0.55, '#fbbf24');
    ring.addColorStop(1, '#34d399');
    ctx.beginPath();
    ctx.arc(centerX, centerY, radius, start, end);
    ctx.strokeStyle = ring;
    ctx.lineWidth = 18;
    ctx.lineCap = 'round';
    ctx.stroke();
  }

  ctx.textAlign = 'center';
  ctx.font = '600 72px "DM Serif Display", Georgia, serif';
  ctx.fillStyle = accuracy >= 80 ? '#6ee7b7' : accuracy >= 50 ? '#fcd34d' : '#fda4af';
  ctx.fillText(`${accuracy}%`, centerX, centerY + 14);
  ctx.font = '700 15px Inter, sans-serif';
  ctx.fillStyle = 'rgba(255, 255, 255, 0.4)';
  ctx.fillText('ACCURACY', centerX, centerY + 50);
  ctx.textAlign = 'left';
}

function drawStats(ctx, stats) {
  const x = 72;
  const y = 846;
  const gap = 18;
  const width = (CARD_WIDTH - 144 - gap * 3) / 4;
  stats.forEach((stat, index) => {
    const statX = x + index * (width + gap);
    fillRoundRect(ctx, statX, y, width, 126, 22, 'rgba(255, 255, 255, 0.055)');
    strokeRoundRect(ctx, statX, y, width, 126, 22, 'rgba(255, 255, 255, 0.09)');
    ctx.font = '700 14px Inter, sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.4)';
    ctx.fillText(stat.label.toUpperCase(), statX + 22, y + 35);
    drawTextBlock(ctx, stat.value, statX + 22, y + 82, {
      font: '700 31px Inter, sans-serif',
      color: '#ffffff',
      maxWidth: width - 44,
      lineHeight: 34,
    });
  });
}

function drawStandings(ctx, standings) {
  if (!standings.length) return;
  ctx.font = '600 34px "DM Serif Display", Georgia, serif';
  ctx.fillStyle = '#ffffff';
  ctx.fillText('Final standings', 72, 1038);
  ctx.font = '700 15px Inter, sans-serif';
  ctx.fillStyle = 'rgba(255, 255, 255, 0.34)';
  ctx.textAlign = 'right';
  ctx.fillText(`${standings.length} PLAYERS`, CARD_WIDTH - 72, 1036);
  ctx.textAlign = 'left';

  const top = standings.slice(0, 3);
  top.forEach((item, index) => {
    const rowY = 1062 + index * 66;
    const isWinner = index === 0;
    fillRoundRect(
      ctx,
      72,
      rowY,
      CARD_WIDTH - 144,
      62,
      18,
      isWinner ? 'rgba(251, 191, 36, 0.14)' : 'rgba(255, 255, 255, 0.05)',
    );
    strokeRoundRect(
      ctx,
      72,
      rowY,
      CARD_WIDTH - 144,
      62,
      18,
      isWinner ? 'rgba(251, 191, 36, 0.26)' : 'rgba(255, 255, 255, 0.08)',
    );

    fillRoundRect(ctx, 86, rowY + 10, 42, 42, 12, isWinner ? '#fbbf24' : 'rgba(255, 255, 255, 0.1)');
    ctx.font = '700 19px Inter, sans-serif';
    ctx.fillStyle = isWinner ? '#451a03' : 'rgba(255, 255, 255, 0.62)';
    ctx.textAlign = 'center';
    ctx.fillText(String(item.rank || index + 1), 107, rowY + 38);
    ctx.textAlign = 'left';

    ctx.font = '700 22px Inter, sans-serif';
    ctx.fillStyle = '#ffffff';
    ctx.fillText(String(item.display_name || 'Player').slice(0, 24), 146, rowY + 29);
    if (item.nickname) {
      ctx.font = '600 16px Inter, sans-serif';
      ctx.fillStyle = 'rgba(251, 191, 36, 0.75)';
      ctx.fillText(String(item.nickname).slice(0, 30), 146, rowY + 50);
    }
    ctx.font = '700 22px Inter, sans-serif';
    ctx.fillStyle = '#fde68a';
    ctx.textAlign = 'right';
    ctx.fillText(`${Number(item.score) || 0} pts`, CARD_WIDTH - 94, rowY + 38);
    ctx.textAlign = 'left';
  });
}

function drawFooter(ctx) {
  ctx.fillStyle = 'rgba(255, 255, 255, 0.035)';
  ctx.fillRect(0, CARD_HEIGHT - 76, CARD_WIDTH, 76);
  ctx.font = '700 14px Inter, sans-serif';
  ctx.fillStyle = 'rgba(255, 255, 255, 0.34)';
  ctx.fillText('APEX QUIZ · SHARED RESULT', 72, CARD_HEIGHT - 31);
  ctx.textAlign = 'right';
  ctx.fillStyle = 'rgba(251, 191, 36, 0.65)';
  ctx.fillText('THINK YOU CAN BEAT IT?', CARD_WIDTH - 72, CARD_HEIGHT - 31);
  ctx.textAlign = 'left';
}

export function resultCardFileName(payload) {
  const slug = String(payload?.title || 'apex-quiz')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 44) || 'apex-quiz';
  return `${slug}-${payload?.kind === 'arena' ? 'arena' : 'quiz'}-result.png`;
}

export async function createResultCardBlob(payload) {
  if (typeof document === 'undefined') {
    throw new Error('Result cards can only be generated in the browser.');
  }
  if (document.fonts?.ready) {
    await document.fonts.ready;
  }

  const canvas = document.createElement('canvas');
  canvas.width = CARD_WIDTH;
  canvas.height = CARD_HEIGHT;
  const ctx = canvas.getContext('2d');
  if (!ctx) throw new Error('Canvas is not supported on this device.');

  const logo = await getLogo();
  const isArena = payload?.kind === 'arena';
  const standings = Array.isArray(payload?.standings) ? payload.standings.slice(0, 8) : [];
  const winner = standings[0];
  const score = Number(payload?.score) || 0;
  const total = Number(payload?.total) || 0;
  const accuracy = Math.max(0, Math.min(100, Number(payload?.accuracy) || 0));
  const nickname = payload?.nickname || winner?.nickname || '';
  const champion = winner?.display_name || nickname || 'No players';
  const date = formatDate(payload?.date);

  drawBackground(ctx);
  drawBrand(ctx, logo, date);

  ctx.font = '700 16px Inter, sans-serif';
  ctx.fillStyle = 'rgba(251, 191, 36, 0.72)';
  ctx.fillText(isArena ? 'ARENA FINALE' : 'QUIZ COMPLETE', 72, 244);

  const titleEnd = drawTextBlock(ctx, payload?.title || (isArena ? 'Arena Battle' : 'Quiz Result'), 72, 310, {
    font: '600 58px "DM Serif Display", Georgia, serif',
    color: '#ffffff',
    maxWidth: 820,
    lineHeight: 66,
    maxLines: 2,
  });

  drawTextBlock(ctx, payload?.subtitle || '', 72, titleEnd + 34, {
    font: '500 23px Inter, sans-serif',
    color: 'rgba(255, 255, 255, 0.44)',
    maxWidth: 780,
    lineHeight: 30,
  });

  if (isArena) {
    ctx.font = '700 15px Inter, sans-serif';
    ctx.fillStyle = 'rgba(251, 191, 36, 0.7)';
    ctx.fillText('CHAMPION', 72, 592);
    drawTextBlock(ctx, champion, 72, 664, {
      font: '600 64px "DM Serif Display", Georgia, serif',
      color: '#fbbf24',
      maxWidth: 680,
      lineHeight: 70,
      maxLines: 2,
    });
    ctx.font = '700 26px Inter, sans-serif';
    ctx.fillStyle = '#fde68a';
    ctx.fillText(`${score} PTS`, 74, 764);
    drawAccuracyRing(ctx, accuracy, 866, 650, 112);
  } else {
    const scoreGradient = ctx.createLinearGradient(0, 540, 0, 730);
    scoreGradient.addColorStop(0, '#fff4c2');
    scoreGradient.addColorStop(0.55, '#fbbf24');
    scoreGradient.addColorStop(1, '#d97706');
    ctx.font = '600 150px "DM Serif Display", Georgia, serif';
    ctx.fillStyle = scoreGradient;
    ctx.fillText(String(score), 72, 704);
    const scoreWidth = ctx.measureText(String(score)).width;
    ctx.font = '600 62px "DM Serif Display", Georgia, serif';
    ctx.fillStyle = 'rgba(253, 230, 138, 0.55)';
    ctx.fillText(` / ${total}`, 72 + scoreWidth, 704);
    ctx.font = '700 16px Inter, sans-serif';
    ctx.fillStyle = 'rgba(255, 255, 255, 0.38)';
    ctx.fillText('CORRECT ANSWERS', 76, 742);
    drawAccuracyRing(ctx, accuracy, 866, 640, 112);
  }

  if (nickname) {
    ctx.font = '700 18px Inter, sans-serif';
    const label = isArena ? 'CHAMPION NAIJA NAME' : 'YOUR NAIJA NAME';
    const labelWidth = ctx.measureText(label).width;
    ctx.font = '700 22px Inter, sans-serif';
    const nicknameWidth = ctx.measureText(nickname).width;
    const pillWidth = labelWidth + nicknameWidth + 78;
    const pillX = 72;
    const pillY = 780;
    fillRoundRect(ctx, pillX, pillY, pillWidth, 58, 29, 'rgba(251, 191, 36, 0.1)');
    strokeRoundRect(ctx, pillX, pillY, pillWidth, 58, 29, 'rgba(251, 191, 36, 0.24)');
    ctx.font = '700 18px Inter, sans-serif';
    ctx.fillStyle = 'rgba(253, 230, 138, 0.62)';
    ctx.fillText(label, pillX + 24, pillY + 36);
    ctx.font = '700 22px Inter, sans-serif';
    ctx.fillStyle = '#fde68a';
    ctx.fillText(nickname, pillX + 24 + labelWidth + 18, pillY + 37);
  }

  const stats = isArena
    ? [
        { label: 'Players', value: String(payload?.playerCount || standings.length) },
        { label: 'Questions', value: String(total) },
        { label: 'Score', value: `${score} pts` },
        { label: 'Accuracy', value: `${accuracy}%` },
      ]
    : [
        { label: 'Points', value: payload?.points != null ? `+${payload.points}` : '—' },
        { label: 'Time', value: formatTime(payload?.timeTakenMs) },
        { label: 'Questions', value: String(total) },
        { label: 'Accuracy', value: `${accuracy}%` },
      ];
  drawStats(ctx, stats);

  if (isArena) {
    drawStandings(ctx, standings);
  }

  drawFooter(ctx);

  return new Promise((resolve, reject) => {
    canvas.toBlob((blob) => {
      if (blob) resolve(blob);
      else reject(new Error('Could not generate the result card.'));
    }, 'image/png');
  });
}

export async function downloadResultCard(payload) {
  const blob = await createResultCardBlob(payload);
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = resultCardFileName(payload);
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
