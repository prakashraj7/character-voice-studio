// Plays one MP3 at a time.
let current = null;

export function playAudio(url, { onStart, onEnd } = {}) {
  if (current) {
    current.pause();
    current.dispatchEvent(new Event('ended'));
  }
  const a = new Audio(url);
  current = a;
  const done = () => {
    if (current === a) current = null;
    onEnd?.();
  };
  a.addEventListener('ended', done, { once: true });
  a.addEventListener('error', done, { once: true });
  onStart?.();
  return a.play().catch(done);
}

export const usd = (n) => (n == null ? '–' : n < 0.01 ? `$${n.toFixed(4)}` : `$${n.toFixed(3)}`);

// Confetti burst from an element.
export function boom(el) {
  const r = el ? el.getBoundingClientRect() : { left: innerWidth / 2, top: innerHeight / 2, width: 0 };
  for (let i = 0; i < 22; i++) {
    const s = document.createElement('span');
    s.className = 'cf';
    s.textContent = ['✨', '🎉', '🎵', '⭐'][i % 4];
    s.style.left = r.left + r.width / 2 + 'px';
    s.style.top = r.top + 'px';
    s.style.setProperty('--x', Math.random() * 240 - 120 + 'px');
    s.style.setProperty('--y', Math.random() * -200 - 30 + 'px');
    document.body.appendChild(s);
    setTimeout(() => s.remove(), 1200);
  }
}
