import { Fragment, useEffect, useState } from 'react';
import { colorFor } from '../data';

function CountUp({ n }) {
  const [c, setC] = useState(0);
  useEffect(() => {
    if (!n) return;
    let v = 0;
    const h = setInterval(() => {
      v += 1;
      setC(v);
      if (v >= n) clearInterval(h);
    }, 90);
    return () => clearInterval(h);
  }, [n]);
  return c;
}

export default function Analysis({ meta, chars, setChars, lines, setLines, onConfirm }) {
  const [sel, setSel] = useState(chars[0]?.id);
  const c = chars.find((x) => x.id === sel) || chars[0];
  const stats = meta.stats || {};
  const scenes = meta.scenes || {};
  const ci = (id) => chars.findIndex((x) => x.id === id);

  const editChar = (field, value) =>
    setChars((cs) => cs.map((x) => (x.id === c.id ? { ...x, [field]: value } : x)));
  const editLine = (id, field, value) => setLines((ls) => ls.map((l) => (l.id === id ? { ...l, [field]: value } : l)));

  return (
    <>
      <div className="stats">
        {[
          [stats.scenes, 'scenes'],
          [stats.shots, 'shots'],
          [lines.length, 'dialogue lines'],
          [chars.length, 'characters'],
          [stats.warnings || 0, 'warnings'],
        ].map(([n, label]) => (
          <div className="card stat" key={label}>
            <b>
              <CountUp n={n || 0} />
            </b>
            <span>{label}</span>
          </div>
        ))}
      </div>

      <div className="grid">
        <div>
          <h3 style={{ marginBottom: 10 }}>Characters</h3>
          {chars.map((x, i) => (
            <button
              key={x.id}
              className={`cc ${x.id === c.id ? 'sel' : ''}`}
              style={{ '--c': colorFor(x.id, i) }}
              onClick={() => setSel(x.id)}
            >
              <span className="av">{x.av}</span>
              <span>
                <b>{x.name}</b>
                <small>{x.role}</small>
              </span>
            </button>
          ))}
        </div>
        <div className="card" style={{ borderTop: `8px solid ${colorFor(c.id, ci(c.id))}` }}>
          <h3>
            {c.av} {c.name}
          </h3>
          <label className="f">Name</label>
          <input type="text" value={c.name} onChange={(e) => editChar('name', e.target.value)} />
          <label className="f">Role</label>
          <input type="text" value={c.role} onChange={(e) => editChar('role', e.target.value)} />
          <label className="f">Look</label>
          <textarea value={c.look} onChange={(e) => editChar('look', e.target.value)} />
          <label className="f">Personality and voice</label>
          <textarea value={c.pers} onChange={(e) => editChar('pers', e.target.value)} />
          <p className="meta">
            Stable ID <b>{c.id}</b> stays the same when you edit the name.
          </p>
        </div>
      </div>

      <h2 style={{ margin: '26px 0 4px' }}>Shots and dialogue</h2>
      <p className="meta">
        Every field is editable. Changing a line’s words or emotion marks its audio stale when you confirm.
      </p>
      {lines.map((l, i) => {
        const scene = l.id.slice(0, 3);
        const newScene = i === 0 || lines[i - 1].id.slice(0, 3) !== scene;
        const ch = chars.find((x) => x.id === l.ch);
        return (
          <Fragment key={l.id}>
            {newScene && (
              <h3 className="sc">
                {scene} · {scenes[scene] || ''}
              </h3>
            )}
            <div className="ln">
              <b>{l.id}</b>
              <span className="tag" style={{ '--c': colorFor(l.ch, ci(l.ch)) }}>
                {ch?.name || l.ch}
              </span>
              <input
                type="text"
                aria-label={`Dialogue ${l.id}`}
                value={l.text}
                onChange={(e) => editLine(l.id, 'text', e.target.value)}
              />
              <input
                type="text"
                aria-label={`Emotion ${l.id}`}
                value={l.emo}
                onChange={(e) => editLine(l.id, 'emo', e.target.value)}
              />
            </div>
          </Fragment>
        );
      })}
      <div className="row" style={{ marginTop: 20 }}>
        <button className="pri" onClick={onConfirm}>
          Confirm analysis
        </button>
      </div>
    </>
  );
}
