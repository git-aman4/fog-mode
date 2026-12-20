import type { CSSProperties } from 'react';
import { useEffect, useRef, useState } from 'react';

/**
 * Headline with snow drifts and icicles on selected letters, in the style of a snow-covered
 * alphabet illustration: a thick drift on each stem or bar top, icicles hanging over the letter
 * face, and small snow patches resting on inner ledges (E arms, A crossbar, ...).
 *
 * The letters stay real text. Each snow piece is a static vector background on a zero-size anchor
 * that sits on the text baseline. It is lifted by the font's measured cap height and placed
 * horizontally from the measured width of the letter, so it follows whichever font is loaded.
 *
 * Letters not listed in the tables below (N, I, H, Y) stay bare. Add an entry to give one snow.
 */

/** A drift with icicles on top of a stem or bar. Positions are fractions of the letter's width. */
type Drift = {
  /** silhouette, one of a..d (different bump and icicle patterns) */
  v: 'a' | 'b' | 'c' | 'd';
  /** centre of the drift, as a fraction of the letter width (0 = left edge, 1 = right edge) */
  cx: number;
  /** drift width, as a fraction of the letter width */
  cw: number;
  /** drift height including icicles, in em */
  h: number;
  /** mirror the drift so repeated shapes do not look identical */
  flip?: boolean;
};

/** A small patch of snow resting on an inner horizontal surface. */
type Ledge = {
  cx: number;
  cw: number;
  /** distance from the cap height down to the surface the patch rests on, in em */
  y: number;
  /** patch height, in em */
  h: number;
};

type Cap = { drift?: Drift; ledge?: Ledge };
type Word = { word: string; caps: Readonly<Record<number, readonly Cap[]>> };
type CapVars = CSSProperties & Record<`--${string}`, string>;

const T_BAR: readonly Cap[] = [{ drift: { v: 'a', cx: 0.5, cw: 1.18, h: 0.5 } }];
const T_BAR_FLIPPED: readonly Cap[] = [{ drift: { v: 'd', cx: 0.5, cw: 1.18, h: 0.5, flip: true } }];

/** Each G: a drift over the top of the letter. */
const G_SNOW: readonly Cap[] = [
  { drift: { v: 'b', cx: 0.5, cw: 0.9, h: 0.44 } },
];
const G_SNOW_FLIPPED: readonly Cap[] = [
  { drift: { v: 'a', cx: 0.5, cw: 0.9, h: 0.44, flip: true } },
];

/** O: a drift over the top and a small patch resting on the inner bottom curve. */
const O_SNOW: readonly Cap[] = [
  { drift: { v: 'b', cx: 0.5, cw: 0.98, h: 0.46 }, ledge: { cx: 0.5, cw: 0.4, y: 0.58, h: 0.2 } },
];

const LINE_1: readonly Word[] = [
  {
    word: 'TWO',
    caps: {
      0: T_BAR,
      // W: both outer stroke tops plus the middle peak
      1: [
        { drift: { v: 'c', cx: 0.12, cw: 0.4, h: 0.34 } },
        { drift: { v: 'c', cx: 0.5, cw: 0.3, h: 0.26 } },
        { drift: { v: 'c', cx: 0.88, cw: 0.4, h: 0.34, flip: true } },
      ],
    },
  },
  {
    word: 'TRAINS.',
    caps: {
      0: T_BAR_FLIPPED,
      1: [
        { drift: { v: 'b', cx: 0.5, cw: 0.98, h: 0.46 }, ledge: { cx: 0.55, cw: 0.42, y: 0.4, h: 0.2 } },
      ],
      2: [
        { drift: { v: 'c', cx: 0.5, cw: 0.5, h: 0.36 }, ledge: { cx: 0.5, cw: 0.36, y: 0.4, h: 0.2 } },
      ],
      5: [{ drift: { v: 'b', cx: 0.5, cw: 0.86, h: 0.42 } }],
    },
  },
];

const LINE_2: readonly Word[] = [
  {
    word: 'ONE',
    caps: {
      0: O_SNOW,
      // E: top arm, plus patches on the middle and bottom arms
      2: [
        { drift: { v: 'a', cx: 0.5, cw: 1.0, h: 0.44 }, ledge: { cx: 0.6, cw: 0.5, y: 0.3, h: 0.2 } },
        { ledge: { cx: 0.6, cw: 0.5, y: 0.56, h: 0.2 } },
      ],
    },
  },
  {
    word: 'FOGGY',
    caps: {
      0: [
        { drift: { v: 'b', cx: 0.5, cw: 1.05, h: 0.46 }, ledge: { cx: 0.6, cw: 0.5, y: 0.3, h: 0.2 } },
      ],
      2: G_SNOW,
      3: G_SNOW_FLIPPED,
    },
  },
  { word: 'NIGHT.', caps: { 2: G_SNOW, 4: T_BAR_FLIPPED } },
];

/** Typical advance widths in em, used until the real font is measured. */
const DEFAULT_WIDTH_EM = 0.72;

function WordLetters({
  word,
  caps,
  widths,
}: Word & { widths: Record<string, number> }) {
  return (
    <span className="snow-word">
      {word.split('').map((ch, i) => {
        const list = caps[i];
        if (!list) return ch;
        const w = widths[ch] ?? DEFAULT_WIDTH_EM;
        return (
          <span key={i} className="snow-letter">
            {list.map((cap, k) => {
              const style: CapVars = {};
              let cls = 'snow-anchor';
              if (cap.drift) {
                const d = cap.drift;
                style['--sx'] = `${(d.cx - d.cw / 2) * w}em`;
                style['--sw'] = `${d.cw * w}em`;
                style['--sh'] = `${d.h}em`;
                style['--sf'] = d.flip ? '-1' : '1';
                cls += ` snow-${d.v}`;
              } else {
                cls += ' no-drift';
              }
              if (cap.ledge) {
                const l = cap.ledge;
                style['--lx'] = `${(l.cx - l.cw / 2) * w}em`;
                style['--lw'] = `${l.cw * w}em`;
                style['--ly'] = `${l.y}em`;
                style['--lh'] = `${l.h}em`;
                cls += ' has-ledge';
              }
              return <span key={k} className={cls} style={style} />;
            })}
            {ch}
          </span>
        );
      })}
    </span>
  );
}

function Line({
  words,
  widths,
  accentWord,
}: {
  words: readonly Word[];
  widths: Record<string, number>;
  accentWord?: string;
}) {
  return (
    <span className="snow-line">
      {words.map((w, i) => (
        <span key={w.word}>
          {i > 0 && ' '}
          <span className={w.word === accentWord ? 'snow-accent' : undefined}>
            <WordLetters word={w.word} caps={w.caps} widths={widths} />
          </span>
        </span>
      ))}
    </span>
  );
}

const SNOWY_LETTERS = Array.from(
  new Set(
    [...LINE_1, ...LINE_2].flatMap((w) =>
      Object.keys(w.caps).map((i) => w.word[Number(i)]),
    ),
  ),
);

type Clump = { x: number; y: number; vx: number; vy: number; r: number; born: number; life: number; sway: number; ph: number };

/** Canvas padding around the headline, in px. The bottom is tall so shed snow can fall well past the text. */
const FALL_PAD = { x: 24, top: 40, bottom: 340 };

/**
 * Timings of one shed cycle, in ms. The fall itself is 950ms (CSS); GONE_MS counts from the moment the snow
 * starts to fall, so it stays gone for roughly GONE_MS - 950, then slowly builds back over REGROW_MS.
 */
const GONE_MS = 3400;
const REGROW_MS = 7000;

export function SnowHeadline() {
  const ref = useRef<HTMLHeadingElement>(null);
  const fallRef = useRef<HTMLCanvasElement>(null);
  // Cap height as a fraction of the font size. 0.72 is a sensible default until the font is measured.
  const [capEm, setCapEm] = useState(0.72);
  const [widths, setWidths] = useState<Record<string, number>>({});

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    let cancelled = false;

    const measure = () => {
      const ctx = document.createElement('canvas').getContext('2d');
      if (!ctx || cancelled) return;
      const cs = window.getComputedStyle(el);
      const size = parseFloat(cs.fontSize);
      if (!size) return;
      ctx.font = `${cs.fontWeight} ${size}px ${cs.fontFamily}`;
      const ascent = ctx.measureText('H').actualBoundingBoxAscent;
      if (ascent > 0) setCapEm(Math.round((ascent / size) * 1000) / 1000);
      const next: Record<string, number> = {};
      for (const ch of SNOWY_LETTERS) {
        next[ch] = Math.round((ctx.measureText(ch).width / size) * 1000) / 1000;
      }
      setWidths(next);
    };

    measure();
    // Re-measure once the web font has loaded; metrics differ from the fallback font.
    void document.fonts?.ready.then(measure);
    return () => {
      cancelled = true;
    };
  }, []);

  // Shedding: hovering a snowy letter makes the snow on it break off and fall, then grow back.
  useEffect(() => {
    const el = ref.current;
    const canvas = fallRef.current;
    if (!el || !canvas) return;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    let clumps: Clump[] = [];
    let w = 0;
    let h = 0;
    let raf = 0;
    let fs = 60;
    const timers = new Set<number>();

    const resize = () => {
      const r = el.getBoundingClientRect();
      fs = parseFloat(window.getComputedStyle(el).fontSize) || 60;
      w = r.width + FALL_PAD.x * 2;
      h = r.height + FALL_PAD.top + FALL_PAD.bottom;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
      canvas.style.left = `${-FALL_PAD.x}px`;
      canvas.style.top = `${-FALL_PAD.top}px`;
      canvas.style.width = `${w}px`;
      canvas.style.height = `${h}px`;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    };

    const em = (node: HTMLElement, name: string) => parseFloat(node.style.getPropertyValue(name)) || 0;

    const loop = (t: number) => {
      ctx.clearRect(0, 0, w, h);
      ctx.shadowColor = 'rgba(80, 120, 185, 0.45)';
      ctx.shadowBlur = 3;
      const k = fs / 60;
      clumps = clumps.filter((c) => t - c.born < c.life);
      for (const c of clumps) {
        const age = t - c.born;
        if (age < 0) continue; // waiting for its turn to break loose
        const s = age / 1000;
        const x = c.x + c.vx * s + Math.sin(c.ph + s * 5) * c.sway;
        const y = c.y + c.vy * s + 0.5 * 620 * k * s * s;
        const fade = age > c.life * 0.55 ? 1 - (age - c.life * 0.55) / (c.life * 0.45) : 1;
        ctx.fillStyle = `rgba(255, 255, 255, ${Math.max(0, fade)})`;
        ctx.beginPath();
        ctx.arc(x, y, c.r * (0.6 + 0.4 * fade), 0, Math.PI * 2);
        ctx.fill();
      }
      raf = clumps.length ? requestAnimationFrame(loop) : 0;
      if (!raf) ctx.clearRect(0, 0, w, h);
    };

    /** Break lumps off one piece of snow: x0..x1 is its span and y its underside, all in viewport px. */
    const crumble = (x0: number, x1: number, y: number, count: number, delay: number) => {
      const cv = canvas.getBoundingClientRect();
      const now = performance.now();
      for (let i = 0; i < count; i++) {
        const along = Math.random();
        clumps.push({
          x: x0 + (x1 - x0) * along - cv.left,
          y: y - cv.top + (Math.random() - 0.5) * fs * 0.06,
          vx: (along - 0.5) * 36 + (Math.random() - 0.5) * 40,
          vy: -10 + Math.random() * 50,
          r: fs * (0.035 + Math.random() * 0.055),
          born: now + delay + Math.random() * 280,
          life: 1050 + Math.random() * 500,
          sway: 2 + Math.random() * 6,
          ph: Math.random() * Math.PI * 2,
        });
      }
    };

    const shed = (letter: HTMLElement) => {
      letter.dataset.snow = 'shed';
      resize();
      const cap = parseFloat(el.style.getPropertyValue('--cap')) || 0.72;
      letter.querySelectorAll<HTMLElement>('.snow-anchor').forEach((a) => {
        const base = a.getBoundingClientRect();
        if (!a.classList.contains('no-drift')) {
          const sh = em(a, '--sh');
          const bottom = base.top - (cap - 0.04 - sh / 2) * fs;
          const x0 = base.left + em(a, '--sx') * fs;
          crumble(x0, x0 + em(a, '--sw') * fs, bottom - sh * 0.5 * fs, Math.round(14 + em(a, '--sw') * 30), 0);
        }
        if (a.classList.contains('has-ledge')) {
          const lh = em(a, '--lh');
          const bottom = base.top - (cap - em(a, '--ly') - lh * 0.4) * fs;
          const x0 = base.left + em(a, '--lx') * fs;
          crumble(x0, x0 + em(a, '--lw') * fs, bottom - lh * 0.5 * fs, 6, 140);
        }
      });
      if (!raf) raf = requestAnimationFrame(loop);

      const t1 = window.setTimeout(() => {
        timers.delete(t1);
        letter.style.setProperty('--regrow', `${REGROW_MS}ms`);
        letter.dataset.snow = 'regrow';
        const t2 = window.setTimeout(() => {
          timers.delete(t2);
          delete letter.dataset.snow;
          letter.style.removeProperty('--regrow');
        }, REGROW_MS);
        timers.add(t2);
      }, GONE_MS);
      timers.add(t1);
    };

    const onMove = (e: PointerEvent) => {
      const size = parseFloat(window.getComputedStyle(el).fontSize) || 60;
      el.querySelectorAll<HTMLElement>('.snow-letter').forEach((letter) => {
        if (letter.dataset.snow) return;
        const r = letter.getBoundingClientRect();
        // The snow sits above the letter, so the hit area reaches up over it.
        if (e.clientX >= r.left && e.clientX <= r.right && e.clientY >= r.top - size * 0.4 && e.clientY <= r.bottom) {
          shed(letter);
        }
      });
    };

    el.addEventListener('pointermove', onMove);
    return () => {
      el.removeEventListener('pointermove', onMove);
      cancelAnimationFrame(raf);
      timers.forEach((id) => window.clearTimeout(id));
    };
  }, []);

  return (
    <h1
      ref={ref}
      className="poster-title"
      aria-label="Two trains. One foggy night."
      style={{ '--cap': `${capEm}em` } as CapVars}
    >
      <canvas ref={fallRef} className="snow-fall" aria-hidden="true" />
      <span aria-hidden="true">
        <Line words={LINE_1} widths={widths} />
        <Line words={LINE_2} widths={widths} accentWord="FOGGY" />
      </span>
    </h1>
  );
}
