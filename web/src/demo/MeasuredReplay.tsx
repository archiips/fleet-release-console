/// <reference types="vite/client" />
import { useEffect, useId, useMemo, useRef, useState } from 'react';
import './benchmark-replay.css';
import immediateCsv from './benchmark/burst-1-immediate.csv?raw';
import batchedCsv from './benchmark/burst-1-batched.csv?raw';
import recoveryCsv from './benchmark/burst-1-recovery.csv?raw';

function capture(csv: string) {
  return csv.trim().split('\n').slice(1).map(line => {
    const [scheduled, deadline, queue, processing, latency] = line.split(',');
    return { scheduled: Number(scheduled), deadline: Number(deadline), queue: Number(queue),
      processing: Number(processing), latency: latency === '' ? Infinity : Number(latency) };
  });
}

type Traces = { baseline: string; candidate: string; recovery?: string };

const savedTraces = { baseline: immediateCsv, candidate: batchedCsv, recovery: recoveryCsv };
const ms = (microseconds: number) => (microseconds / 1000).toFixed(2);

function easeTravel(time: number, duration: number) {
  const progress = Math.max(0, Math.min(1, time / duration));
  return progress * progress * (3 - 2 * progress);
}

function readingPosition(age: number, queue: number, latency: number) {
  const waiting = 32 * easeTravel(age, Math.min(2000, queue || 1));
  // Readings that effectively skip the queue take a single continuous path.
  return queue < 1000
    ? 72 * easeTravel(age, 2700)
    : waiting + 40 * easeTravel(age - latency, 2400);
}

export function MeasuredReplay({ traces }: { traces?: Traces }) {
  const id = useId();
  const source = traces ?? savedTraces;
  const runs = useMemo(() => [
    { label: 'Old settings', csv: source.baseline, readings: capture(source.baseline) },
    { label: 'New settings', csv: source.candidate, readings: capture(source.candidate) },
    ...(source.recovery ? [{ label: 'After rollback', csv: source.recovery, readings: capture(source.recovery) }] : []),
  ], [source]);
  const burstTimes = [...new Set(runs[0].readings.map(row => Math.floor(row.scheduled / 36000)))];
  const graphWidth = Math.ceil(Math.max(...runs.flatMap(run => run.readings.map(
    row => Number.isFinite(row.latency) ? row.latency : row.deadline,
  ))) / 1000);
  const [burst, setBurst] = useState(0);
  const [showRecovery, setShowRecovery] = useState(false);
  const [elapsed, setElapsed] = useState(0);
  const [playing, setPlaying] = useState(false);
  const resumeFrom = useRef(0);
  const start = burst * 36000;

  const compared = runs.slice(0, showRecovery ? 3 : 2).map(run => ({
    ...run, readingsInGroup: run.readings.filter(row => Math.floor(row.scheduled / 36000) === burst),
  }));
  const duration = Math.max(27000, ...compared.flatMap(run => run.readingsInGroup.map(
    row => row.scheduled - start + (Number.isFinite(row.latency) ? row.latency : row.deadline) + 2400,
  )));
  const candidate = compared[1].readingsInGroup;
  const waiting = candidate.filter(row => {
    const age = elapsed - (row.scheduled - start);
    return age >= 0 && age < row.queue;
  }).length;
  const overdue = candidate.filter(row => {
    const age = elapsed - (row.scheduled - start);
    return age > row.deadline && age < row.latency;
  }).length;
  const late = candidate.filter(row => row.latency > row.deadline &&
    elapsed >= row.scheduled - start + row.latency).length;

  useEffect(() => {
    if (!playing) return;
    const origin = performance.now();
    let frame: number;
    const animate = (now: number) => {
      const time = Math.min(duration, resumeFrom.current + Math.floor((now - origin) * duration / 5400));
      setElapsed(time);
      if (time < duration) frame = requestAnimationFrame(animate);
      else setPlaying(false);
    };
    frame = requestAnimationFrame(animate);
    return () => cancelAnimationFrame(frame);
  }, [playing, duration]);

  function play() {
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setElapsed(duration);
      return;
    }
    resumeFrom.current = elapsed < duration ? elapsed : 0;
    setElapsed(resumeFrom.current);
    setPlaying(true);
  }

  return <section className="project-details benchmark-replay" id={traces ? undefined : "measured"} aria-labelledby={id}>
    <h2 id={id}>{traces ? "Replay this laptop run" : "What the average missed"}</h2>
    {traces ? <p>Watch the readings from this rollout use the same input under both settings. Each reading has 10 ms to finish.</p> : <p>Seven sensor readings arrive almost together. The old settings handle each one as it arrives. The new settings wait for groups of four, so the last three get stuck waiting for a fourth.</p>}
    <div className="benchmark-controls">
      <button className="benchmark-send" type="button" onClick={playing ? () => setPlaying(false) : play}>
        {playing ? 'Pause replay' : elapsed === 0 ? 'Send 7 readings' : elapsed < duration ? 'Resume replay' : 'Replay the 7 readings'}
      </button>
      {source.recovery && <button className="secondary" type="button" aria-pressed={showRecovery}
        onClick={() => setShowRecovery(!showRecovery)}>{showRecovery ? 'Hide restored settings' : 'Show restored settings'}</button>}
    </div>
    <p className="benchmark-story">{overdue
      ? `${overdue} readings passed their 10 ms deadline while waiting.`
      : late ? `${late} readings finished late on the new settings.`
      : waiting ? 'The new settings are holding readings in the queue.'
      : elapsed ? 'Both settings are processing the same incoming readings.'
      : 'Follow the numbered readings from arrival to the waiting area and out to the results.'}</p>
    <div className="benchmark-runs">
      {compared.map(run => {
        const misses = run.readings.filter(row => row.latency > row.deadline).length;
        const finished = run.readings.filter(row => Number.isFinite(row.latency));
        const unfinished = run.readings.length - finished.length;
        const mean = finished.reduce((total, row) => total + row.latency, 0) / finished.length;
        return <article key={run.label}>
          <h3>{run.label}</h3>
          <p><strong>{misses} of {run.readings.length} {unfinished ? 'missed' : 'late'}</strong>
            {unfinished > 0 && ` · ${unfinished} unfinished`}
            {finished.length > 0 && ` · ${ms(mean)} ms average for completed readings`}</p>
          <div className="benchmark-zones" aria-hidden="true"><span>Incoming</span><span>Waiting to run</span><span>Finished</span></div>
          <ul className="benchmark-conveyor" aria-label={`${run.label} reading states`}>
            <li className="benchmark-chip" aria-hidden="true"><span /></li>
            {run.readingsInGroup.map((row, index) => {
              const age = elapsed - (row.scheduled - start);
              const complete = age >= row.latency;
              const missed = row.latency > row.deadline;
              const state = !Number.isFinite(row.latency) && elapsed >= duration ? 'Unfinished' : age < 0 ? 'Upcoming' : complete ? (missed ? 'Finished late' : 'On time')
                : age > row.deadline ? 'Overdue' : 'Waiting';
              const offset = Number.isFinite(row.latency) ? readingPosition(age, row.queue, row.latency) : 32 * easeTravel(age, 2000);
              return <li key={row.scheduled} className="benchmark-token" data-state={state}
                aria-label={`Reading ${index + 1}: ${state}`}
                style={{left: `${2 + (index % 4) * 5.8}%`, top: index < 4 ? '25%' : '61%', translate: `${offset / .053}%`}}>{index + 1}</li>;
            })}
          </ul>
        </article>;
      })}
    </div>
    <p className="benchmark-caption">Slow-motion replay of real laptop timings. Blue finished on time. Orange missed the deadline.</p>
    <details className="technical-evidence benchmark-details">
      <summary>Explore timing details and download CSVs</summary>
      <div className="benchmark-player">
        <label htmlFor={`${id}-group`}>Reading group</label>
        <select id={`${id}-group`} value={burst} onChange={event => {
          setPlaying(false);
          setElapsed(0);
          setBurst(Number(event.target.value));
        }}>
          {burstTimes.map(index => <option key={index} value={index}>{index + 1} of {burstTimes.length}</option>)}
        </select>
        <label htmlFor={`${id}-time`}>Time in group</label>
        <input id={`${id}-time`} type="range" min={0} max={duration} step={1} value={elapsed}
          aria-valuetext={`${ms(elapsed)} milliseconds`}
          onChange={event => {
            setPlaying(false);
            setElapsed(Number(event.target.value));
          }} />
        <output htmlFor={`${id}-time`}>{ms(elapsed)} ms</output>
      </div>
      <p>The dashed line marks each reading’s 10 ms deadline. The bars show how long each reading waited and ran.</p>
      <div className="benchmark-runs">
      {compared.map(run => <article key={run.label}>
          <h3>{run.label}</h3>
          <ol key={burst} className="benchmark-bars" aria-label={`Readings in group ${burst + 1}`}>
            {run.readingsInGroup.map(row => <li key={row.scheduled} aria-label={
              Number.isFinite(row.latency) ? `Waited ${ms(row.queue)} ms, processed in ${row.processing} microseconds, ${row.latency > row.deadline ? 'late' : 'on time'}` : 'Unfinished reading'
            }>
              <span className="benchmark-track" aria-hidden="true" data-late={row.latency > row.deadline}>
                <i className="benchmark-queue" style={{width: `${row.queue / 10 / graphWidth}%`}} />
                <i className="benchmark-processing" style={{width: `${row.processing / 10 / graphWidth}%`}} />
                <i className="benchmark-deadline" style={{left: `${row.deadline / 10 / graphWidth}%`}} />
              </span>
              <span aria-hidden="true">{Number.isFinite(row.latency) ? `${ms(row.latency)} ms` : 'Unfinished'}</span>
            </li>)}
          </ol>
          <a download={run.label.toLowerCase().replaceAll(' ', '-') + '.csv'}
            href={`data:text/csv;charset=utf-8,${encodeURIComponent(run.csv)}`}>Download timing trace</a>
        </article>)}
      </div>
    </details>
  </section>;
}
