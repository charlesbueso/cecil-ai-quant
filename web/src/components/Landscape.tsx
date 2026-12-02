// Hand-built retro print landscape: flat inks, thick line work, halftone + hatching.
// The mountain ridge rises like a stock chart, with a little flag on the high.

import { useId } from "react";

type Variant = "day" | "night";

const PALETTES = {
  day: {
    sky: "#e292b2",
    skyDots: "#d27ea0",
    sun: "#f4cb48",
    sunShade: "#e8642c",
    cloud: "#fbf6e8",
    mountain: "#2c56b2",
    mountainHatch: "#1d3c85",
    hillBack: "#5aa66f",
    hill: "#3f8f5a",
    hillDots: "#2f6b45",
    bush: "#2f6b45",
    bushDots: "#1f4a30",
    tree: "#24583a",
    road: "#f4cb48",
    roadDots: "#e0a92e",
    flowers: ["#d63e2c", "#f4cb48", "#fbf6e8", "#e8642c"],
  },
  night: {
    sky: "#1b2650",
    skyDots: "#243267",
    sun: "#f3ead3",
    sunShade: "#c8bd9f",
    cloud: "#2d3a6a",
    mountain: "#24468f",
    mountainHatch: "#15295c",
    hillBack: "#2f6a4c",
    hill: "#285a40",
    hillDots: "#1b3f2c",
    bush: "#1d4a33",
    bushDots: "#123222",
    tree: "#163d2a",
    road: "#b99a3c",
    roadDots: "#93782a",
    flowers: ["#b84a3c", "#c9a63a", "#c8bd9f", "#b8613a"],
  },
};

const INK = "#1b1714";

/** Deterministic bumpy blob (bushes, clouds, trees). */
function blob(cx: number, cy: number, rx: number, ry: number, n: number, seed: number, flatBottom = true) {
  let s = seed;
  const rand = () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
  const pts: [number, number][] = [];
  const start = flatBottom ? Math.PI : 0;
  const span = flatBottom ? Math.PI : Math.PI * 2;
  for (let i = 0; i <= n; i++) {
    const a = start + (span * i) / n;
    const k = 0.9 + rand() * 0.18;
    pts.push([cx + Math.cos(a) * rx * k, cy + Math.sin(a) * ry * k]);
  }
  let d = `M${pts[0][0].toFixed(1)} ${pts[0][1].toFixed(1)}`;
  for (let i = 1; i < pts.length; i++) {
    const [x0, y0] = pts[i - 1];
    const [x1, y1] = pts[i];
    // bulge outward between points -> scalloped edge
    const mx = (x0 + x1) / 2;
    const my = (y0 + y1) / 2;
    const ox = mx - cx;
    const oy = my - cy;
    const len = Math.hypot(ox, oy) || 1;
    const bulge = Math.min(rx, ry) * (0.22 + rand() * 0.12);
    d += ` Q${(mx + (ox / len) * bulge).toFixed(1)} ${(my + (oy / len) * bulge).toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  return d + " Z";
}

/** Pointy flame shape with a scalloped edge (cypress trees). */
function flame(cx: number, top: number, bottom: number, rx: number, n: number, seed: number) {
  let s = seed;
  const rand = () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
  const h = bottom - top;
  const side = (dir: 1 | -1) => {
    const pts: [number, number][] = [];
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const w = rx * Math.pow(Math.sin(Math.PI * Math.min(1, t * 1.12) * 0.5 + 0.0001), 0.9) * (t > 0.85 ? 1 - (t - 0.85) * 2.2 : 1);
      pts.push([cx + dir * w * (0.92 + rand() * 0.16), top + t * h]);
    }
    return pts;
  };
  const right = side(1);
  const left = side(-1).reverse();
  const all = [...right, ...left];
  let d = `M${cx} ${top}`;
  for (let i = 1; i < all.length; i++) {
    const [x0, y0] = all[i - 1];
    const [x1, y1] = all[i];
    const mx = (x0 + x1) / 2;
    const my = (y0 + y1) / 2;
    const out = mx >= cx ? 1 : -1;
    const bulge = 7 + rand() * 6;
    d += ` Q${(mx + out * bulge).toFixed(1)} ${my.toFixed(1)} ${x1.toFixed(1)} ${y1.toFixed(1)}`;
  }
  return d + " Z";
}

const RIDGE =
  "M0 640 L55 606 L100 628 L160 566 L205 594 L268 508 L318 545 L392 438 L438 476 L505 386 L550 424 L615 336 L655 366 L716 286 L758 318 L800 268 L800 760 L0 760 Z";

const BUSHES: [number, number, number, number, number, number][] = [
  // cx, cy, rx, ry, bumps, seed
  [60, 1012, 160, 150, 9, 3],
  [250, 1012, 130, 70, 8, 11],
  [700, 1012, 180, 165, 10, 7],
  [540, 1012, 110, 85, 7, 19],
];

const FLOWERS: [number, number, number][] = [
  [40, 840, 0], [86, 818, 1], [120, 850, 2], [160, 828, 0], [200, 905, 1], [232, 930, 3],
  [278, 918, 0], [600, 860, 1], [640, 835, 0], [690, 820, 2], [735, 846, 1], [770, 830, 3],
  [520, 940, 2], [470, 965, 0], [560, 930, 1],
];

export function Landscape({
  variant = "day",
  className,
  showSun = true,
  focusY,
}: {
  variant?: Variant;
  className?: string;
  showSun?: boolean;
  /** Center the crop on this scene height (0-1000) instead of pinning the ground. */
  focusY?: number;
}) {
  const p = PALETTES[variant];
  const night = variant === "night";
  // Unique ids: two copies can be on a page (one hidden), and a pattern defined
  // inside a display:none subtree doesn't paint for the visible copy.
  const uid = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const id = (name: string) => `${uid}-${name}`;
  const url = (name: string) => `url(#${uid}-${name})`;
  return (
    <svg
      viewBox={focusY === undefined ? "0 0 800 1000" : `0 ${focusY - 500} 800 1000`}
      preserveAspectRatio={focusY === undefined ? "xMidYMax slice" : "xMidYMid slice"}
      className={className}
      aria-hidden
    >
      <defs>
        <pattern id={id("sky-dots")} width="12" height="12" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
          <circle cx="3" cy="3" r="1.6" fill={p.skyDots} />
        </pattern>
        <pattern id={id("hatch")} width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(-32)">
          <line x1="0" y1="0" x2="0" y2="9" stroke={p.mountainHatch} strokeWidth="3" />
        </pattern>
        <pattern id={id("hill-dots")} width="10" height="10" patternUnits="userSpaceOnUse" patternTransform="rotate(30)">
          <circle cx="2.5" cy="2.5" r="1.7" fill={p.hillDots} />
        </pattern>
        <pattern id={id("bush-dots")} width="8" height="8" patternUnits="userSpaceOnUse" patternTransform="rotate(15)">
          <circle cx="2" cy="2" r="1.6" fill={p.bushDots} />
        </pattern>
        <pattern id={id("road-dots")} width="9" height="9" patternUnits="userSpaceOnUse">
          <circle cx="2" cy="2" r="1.3" fill={p.roadDots} />
        </pattern>
        <linearGradient id={id("fade")} x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#fff" stopOpacity="0" />
          <stop offset="1" stopColor="#fff" stopOpacity="1" />
        </linearGradient>
        <mask id={id("horizon")}>
          <rect x="0" y="300" width="800" height="360" fill={url("fade")} />
        </mask>
      </defs>

      {/* Sky */}
      <rect width="800" height="1000" fill={p.sky} />
      <rect width="800" height="1000" fill={url("sky-dots")} mask={url("horizon")} />

      {night ? (
        <g fill="#f4cb48" stroke={INK} strokeWidth="2.5" strokeLinejoin="round">
          {[
            [90, 120, 14], [180, 70, 9], [420, 90, 12], [520, 180, 8], [660, 110, 15],
            [740, 210, 9], [330, 200, 7], [600, 40, 8], [60, 300, 8],
          ].map(([x, y, r], i) => (
            <path
              key={i}
              d={`M${x} ${y - r} Q${x + r * 0.18} ${y - r * 0.18} ${x + r} ${y} Q${x + r * 0.18} ${y + r * 0.18} ${x} ${y + r} Q${x - r * 0.18} ${y + r * 0.18} ${x - r} ${y} Q${x - r * 0.18} ${y - r * 0.18} ${x} ${y - r} Z`}
            />
          ))}
        </g>
      ) : (
        <g fill="none" stroke={INK} strokeWidth="3.5" strokeLinecap="round">
          {/* birds */}
          <path d="M420 180 q9 -10 18 0 q9 -10 18 0" />
          <path d="M462 146 q7 -8 14 0 q7 -8 14 0" />
          <path d="M396 222 q6 -7 12 0 q6 -7 12 0" />
        </g>
      )}

      {/* Sun / moon */}
      {showSun ? (
        night ? (
          <path
            d="M602 112 A80 80 0 1 0 602 272 A100 100 0 0 1 602 112 Z"
            fill={p.sun}
            stroke={INK}
            strokeWidth="5"
            strokeLinejoin="round"
          />
        ) : (
          <g>
            <circle cx="590" cy="190" r="80" fill={p.sun} stroke={INK} strokeWidth="5" />
            <path d="M535 248 A80 80 0 0 0 663 225 A92 92 0 0 1 535 248 Z" fill={p.sunShade} opacity="0.9" />
            <circle cx="590" cy="190" r="80" fill="none" stroke={INK} strokeWidth="5" />
          </g>
        )
      ) : null}

      {/* Clouds drifting */}
      <g className="animate-drift" style={{ transformBox: "view-box" }}>
        <path d={blob(140, 420, 78, 40, 6, 5)} fill={p.cloud} stroke={INK} strokeWidth="4" strokeLinejoin="round" />
      </g>
      <path d={blob(505, 335, 58, 30, 5, 13)} fill={p.cloud} stroke={INK} strokeWidth="4" strokeLinejoin="round" />

      {/* Mountains: a ridge that rises like a good long-term chart */}
      <path d={RIDGE} fill={p.mountain} />
      <path d={RIDGE} fill={url("hatch")} opacity="0.55" />
      <path d={RIDGE} fill="none" stroke={INK} strokeWidth="5" strokeLinejoin="round" />
      {/* flag on the all-time high */}
      <g stroke={INK} strokeWidth="4" strokeLinejoin="round">
        <line x1="716" y1="286" x2="716" y2="226" />
        <path d="M716 226 L756 238 L716 252 Z" fill="#d63e2c" />
      </g>

      {/* Back hill */}
      <path
        d="M0 690 C110 650 230 660 330 690 C430 720 540 662 650 652 C720 646 770 656 800 664 L800 1000 L0 1000 Z"
        fill={p.hillBack}
        stroke={INK}
        strokeWidth="5"
      />
      {/* Front hill */}
      <path
        d="M0 770 C120 720 260 735 380 780 C470 812 560 760 680 752 C740 748 780 756 800 762 L800 1000 L0 1000 Z"
        fill={p.hill}
        stroke={INK}
        strokeWidth="5"
      />
      <path
        d="M0 770 C120 720 260 735 380 780 C470 812 560 760 680 752 C740 748 780 756 800 762 L800 1000 L0 1000 Z"
        fill={url("hill-dots")}
        opacity="0.7"
      />

      {/* Winding road to the horizon */}
      <path
        d="M318 1000 C348 910 430 870 392 805 C366 760 410 724 398 694 L408 694 C428 724 392 762 418 805 C470 875 420 935 520 1000 Z"
        fill={p.road}
        stroke={INK}
        strokeWidth="5"
        strokeLinejoin="round"
      />
      <path
        d="M318 1000 C348 910 430 870 392 805 C366 760 410 724 398 694 L408 694 C428 724 392 762 418 805 C470 875 420 935 520 1000 Z"
        fill={url("road-dots")}
      />

      {/* Cypress */}
      {[
        [96, 470, 900, 56, 16, 29],
        [178, 600, 900, 38, 12, 31],
      ].map(([cx, top, bottom, rx, n, seed], i) => (
        <g key={i}>
          <path d={flame(cx, top, bottom, rx, n, seed)} fill={p.tree} stroke={INK} strokeWidth="5" strokeLinejoin="round" />
          <path d={flame(cx, top, bottom, rx, n, seed)} fill={url("bush-dots")} opacity="0.6" />
        </g>
      ))}

      {/* Flowers */}
      <g stroke={INK} strokeWidth="3">
        {FLOWERS.map(([x, y, c], i) => (
          <g key={i}>
            <circle cx={x} cy={y} r="9" fill={p.flowers[c]} />
            <circle cx={x} cy={y} r="2.5" fill={INK} stroke="none" />
          </g>
        ))}
      </g>

      {/* Foreground bushes */}
      {BUSHES.map(([cx, cy, rx, ry, n, seed], i) => (
        <g key={i}>
          <path d={blob(cx, cy, rx, ry, n, seed)} fill={p.bush} stroke={INK} strokeWidth="5" strokeLinejoin="round" />
          <path d={blob(cx, cy, rx, ry, n, seed)} fill={url("bush-dots")} opacity="0.75" />
        </g>
      ))}
    </svg>
  );
}
