import { useEffect, useState } from 'react';
import { MeasuredReplay } from './demo/MeasuredReplay';

type Capture = { baseline: string; candidate: string; recovery?: string };

export function LiveBenchmarkReplay({ rolloutId, baseline, candidate, recovery }: Capture & { rolloutId: string }) {
  const [opened, setOpened] = useState(false);
  const [traces, setTraces] = useState<Capture>();
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!opened) return;
    const request = new AbortController();
    async function fetchTrace(id: string) {
      const response = await fetch(`/api/benchmark/traces/${encodeURIComponent(id)}`, { signal: request.signal });
      if (!response.ok) throw new Error('Timing trace unavailable');
      return response.text();
    }
    void Promise.all([fetchTrace(baseline), fetchTrace(candidate), recovery ? fetchTrace(recovery) : undefined])
      .then(([oldSettings, newSettings, restored]) => {
        if (!request.signal.aborted) {
          setTraces({ baseline: oldSettings, candidate: newSettings, recovery: restored });
          setError(false);
        }
      })
      .catch(() => { if (!request.signal.aborted) setError(true); });
    return () => request.abort();
  }, [opened, baseline, candidate, recovery]);

  return <div className="panel">
    <div className="controls"><button type="button" aria-expanded={opened} onClick={() => { setError(false); setOpened(!opened); }}>
      {opened ? 'Hide run replay' : 'Replay this run'}
    </button>
    <a href={`/api/rollouts/${encodeURIComponent(rolloutId)}/benchmark-report`}>Download run report</a>
    </div>
    {opened && (error ? <p role="alert">Couldn’t load the captured timings. Close the replay and try again.</p>
      : traces ? <div className="live-benchmark-replay"><MeasuredReplay traces={traces} /></div>
      : <p role="status">Loading timing traces…</p>)}
  </div>;
}
