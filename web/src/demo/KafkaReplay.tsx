import { useEffect, useState } from 'react';
import report from './kafka-recovery-report.json';
import './kafka-replay.css';

const { uninterrupted, restarted } = report;
const steps = [
  {
    label: 'Worker stops',
    detail: 'The baseline result is saved in SQLite. The worker stops before telling Kafka it has finished reading that record.',
    worker: 'Offline',
    queue: ['Baseline result awaiting confirmation'],
    stored: 'Baseline saved once',
  },
  {
    label: 'Result waits',
    detail: 'The device sends its candidate result while the worker is down. Kafka keeps both records available.',
    worker: 'Offline',
    queue: ['Baseline result awaiting confirmation', 'Candidate result waiting'],
    stored: 'Baseline saved once',
  },
  {
    label: 'Worker catches up',
    detail: 'Kafka sends the baseline again. Fleet recognizes its event ID and only saves the new candidate result.',
    worker: 'Back online',
    queue: ['Baseline confirmed', 'Candidate confirmed'],
    stored: 'Baseline and candidate each saved once',
  },
  {
    label: 'Rollback verified',
    detail: 'Both runs pause for the same deadline regression. The operator approves a rollback, and Fleet verifies recovery.',
    worker: 'Back online',
    queue: ['Recovery results confirmed'],
    stored: `${restarted.unique_events} unique events`,
  },
];

export function KafkaReplay() {
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const current = steps[step];

  useEffect(() => {
    if (!playing || step === steps.length - 1) return;
    const timer = window.setTimeout(() => {
      setStep(step + 1);
      if (step === steps.length - 2) setPlaying(false);
    }, 2200);
    return () => window.clearTimeout(timer);
  }, [playing, step]);

  function play() {
    if (playing) {
      setPlaying(false);
      return;
    }
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setStep(steps.length - 1);
      return;
    }
    if (step === steps.length - 1) setStep(0);
    setPlaying(true);
  }

  return <section className="project-details kafka-replay" id="kafka-recovery" aria-labelledby="kafka-title">
    <h2 id="kafka-title">What happens if the rollout worker stops?</h2>
    <p>Replay a recorded local Kafka test with simulated devices. Playback timing is illustrative.</p>
    <div className="kafka-controls">
      <button type="button" onClick={play}>{playing ? 'Pause replay' : step === steps.length - 1 ? 'Replay from start' : 'Play recovery'}</button>
      {steps.map(({ label }, index) => <button type="button" key={label} aria-pressed={step === index}
        onClick={() => { setPlaying(false); setStep(index); }}>{label}</button>)}
    </div>
    <div className="kafka-stage" aria-live="polite" aria-atomic="true">
      <p>{current.detail}</p>
      <dl className="kafka-lanes">
        <div><dt>Rollout worker</dt><dd data-offline={current.worker === 'Offline'}>{current.worker}</dd></div>
        <div><dt>Kafka event log</dt><dd><ul>{current.queue.map(event => <li key={event}>{event}</li>)}</ul></dd></div>
        <div><dt>Fleet database</dt><dd>{current.stored}</dd></div>
      </dl>
    </div>
    <div className="table-wrap"><table>
      <caption>Measured outcome</caption>
      <thead><tr><th scope="col">Run</th><th scope="col">Unique events</th><th scope="col">Measurements</th><th scope="col">Result</th></tr></thead>
      <tbody>{([['Uninterrupted', uninterrupted], ['Restarted', restarted]] as const).map(([label, run]) =>
        <tr key={label}><th scope="row">{label}</th><td>{run.unique_events}</td><td>{run.measurements}</td>
          <td>{run.status === 'recovered' ? 'Rollback verified' : run.status}</td></tr>)}</tbody>
    </table></div>
    <p>The restarted worker caught up in {(restarted.catch_up_ms / 1000).toFixed(2)} seconds, including process startup and rejoining Kafka.</p>
    <a download="fleet-kafka-recovery.json" href={`data:application/json,${encodeURIComponent(JSON.stringify(report, null, 2))}`}>Download the recorded report</a>
  </section>;
}
