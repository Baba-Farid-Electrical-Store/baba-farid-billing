// Tokens match the web app (sepia logo + deep brown primary, 7.9:1 on white). Touch targets are >= 48dp.
export const c = {
  bg: "#FAF7F2", surface: "#FFFFFF", muted: "#F0EBE3", border: "#DCD3C6",
  ink: "#231F1A", ink2: "#5C5348", primary: "#7A4515", primaryPressed: "#603410", onPrimary: "#FFFFFF", primarySoft: "#F3E8DA",
  danger: "#B42318", dangerSoft: "#FDECEB", ok: "#1D6B3A", okSoft: "#E6F4EA", warn: "#8A5300", warnSoft: "#FFF3D6",
  scrim: "rgba(35,31,26,0.5)",
};
export const s = { 1: 4, 2: 8, 3: 12, 4: 16, 5: 24, 6: 32 } as const;
export const r = { sm: 10, md: 12, lg: 14, sheet: 20, pill: 99 } as const;
export const MIN_TOUCH = 48;
export const font = { h1: 24, h2: 17, body: 16, sub: 15, small: 13 } as const;
