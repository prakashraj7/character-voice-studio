// UI constants. Characters, lines and voices now come from the backend (/api/state).

export const COL = {
  theo: 'var(--theo)',
  mara: 'var(--mara)',
  ben: 'var(--ben)',
  wolf: 'var(--wolf)',
};
const FALLBACK_COLORS = ['var(--mara)', 'var(--theo)', 'var(--ben)', 'var(--ok)', 'var(--wolf)'];
export const colorFor = (id, i = 0) => COL[id] || FALLBACK_COLORS[i % FALLBACK_COLORS.length];

// Voice presets. Each maps to backend/samples/voices/presets/<id>.wav when that file exists;
// without it, Chatterbox's built-in voice is used.
export const PRESETS = [
  { id: 'kid', n: 'Cheeky Kid', t: 'young, quick, bright' },
  { id: 'eld', n: 'Warm Elder', t: 'low, warm, unhurried' },
  { id: 'smi', n: 'Gruff Smith', t: 'deep, gruff' },
  { id: 'nar', n: 'Neutral Narrator', t: 'even, clear' },
];

export const STEP_NAMES = ['Upload', 'Analysis', 'Voices', 'Dialogue'];
