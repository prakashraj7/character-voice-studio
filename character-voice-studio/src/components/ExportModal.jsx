import { useEffect, useState } from 'react';
import { api } from '../api';

export default function ExportModal({ total, toast, onClose }) {
  const [manifest, setManifest] = useState(null);

  useEffect(() => {
    api.manifest().then(setManifest).catch((e) => {
      toast(e.message);
      onClose();
    });
    const onKey = (e) => e.key === 'Escape' && onClose();
    addEventListener('keydown', onKey);
    return () => removeEventListener('keydown', onKey);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const count = manifest?.assets.length ?? 0;
  const preview = manifest && { ...manifest, costs: undefined };

  return (
    <div id="modal" className="show" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="card" role="dialog" aria-modal="true" aria-label="Export for Track 4">
        <h3>Export for Track 4</h3>
        <p className="meta">
          {count} of {total} lines approved. The zip holds the approved MP3s, manifest.json and costs.csv, keyed by
          shot IDs.
        </p>
        <pre>{manifest ? JSON.stringify(preview, null, 1) : 'Loading…'}</pre>
        <div className="row" style={{ justifyContent: 'flex-start' }}>
          <button className="pri" onClick={onClose}>
            Close
          </button>
          {count > 0 ? (
            <a href={api.exportUrl} download>
              <button>Download zip</button>
            </a>
          ) : (
            <button disabled>Download zip</button>
          )}
        </div>
      </div>
    </div>
  );
}
