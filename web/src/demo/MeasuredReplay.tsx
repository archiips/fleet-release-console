/// <reference types="vite/client" />
import { useState } from 'react';
import immediateCsv from './benchmark/burst-1-immediate.csv?raw';
import batchedCsv from './benchmark/burst-1-batched.csv?raw';
import recoveryCsv from './benchmark/burst-1-recovery.csv?raw';

function capture(csv: string) {
  return csv.trim().split('\n').slice(1).map(line => {
    const [scheduled, deadline, queue, processing, latency] = line.split(',').map(Number);
    return { scheduled, deadline, queue, processing, latency };
  });
}

const runs = [
  { label: 'Old settings', csv: immediateCsv, readings: capture(immediateCsv) },
  { label: 'New settings', csv: batchedCsv, readings: capture(batchedCsv) },
  { label: 'After rollback', csv: recoveryCsv, readings: capture(recoveryCsv) },
];

const burstTimes = [...new Set(runs[0].readings.map(row => Math.floor(row.scheduled / 36000)))];
const ms = (microseconds: number) => (microseconds / 1000).toFixed(2);
const graphWidth = Math.ceil(Math.max(...runs.flatMap(run => run.readings.map(row => row.latency))) / 1000);

export function MeasuredReplay() {
  const [burst, setBurst] = useState(0);
  const [showRecovery, setShowRecovery] = useState(false);
  return <section className="project-details benchmark-replay" id="measured" aria-labelledby="measured-heading">
    <h2 id="measured-heading">What the average missed</h2>
    <p>These timings came from the C++ workload running on a laptop. Both settings received the same 84 scheduled readings. Each reading had 10 ms to finish.</p>
    <div className="benchmark-controls">
      <label htmlFor="benchmark-burst">Burst</label>
      <select id="benchmark-burst" value={burst} onChange={event => setBurst(Number(event.target.value))}>
        {burstTimes.map(index => <option key={index} value={index}>{index + 1} of {burstTimes.length}</option>)}
      </select>
      <button className="secondary" type="button" aria-pressed={showRecovery}
        onClick={() => setShowRecovery(!showRecovery)}>{showRecovery ? 'Hide recovery run' : 'Compare after rollback'}</button>
    </div>
    <p>Each bar starts when a reading is due. The bar shows how long it waited and ran. The dashed line marks the 10 ms deadline.</p>
    <div className="benchmark-runs">
      {runs.slice(0, showRecovery ? 3 : 2).map(run => {
        const misses = run.readings.filter(row => row.latency > row.deadline).length;
        const mean = run.readings.reduce((total, row) => total + row.latency, 0) / run.readings.length;
        const readings = run.readings.filter(row => Math.floor(row.scheduled / 36000) === burst);
        return <article key={run.label}>
          <h3>{run.label}</h3>
          <p><strong>{misses} of {run.readings.length} late</strong> · {ms(mean)} ms average</p>
          <ol key={burst} className="benchmark-bars" aria-label={`Readings in burst ${burst + 1}`}>
            {readings.map(row => <li key={row.scheduled} aria-label={
              `Waited ${ms(row.queue)} ms, processed in ${row.processing} microseconds, ${row.latency > row.deadline ? 'late' : 'on time'}`
            }>
              <span className="benchmark-track" aria-hidden="true" data-late={row.latency > row.deadline}>
                <i className="benchmark-queue" style={{width: `${row.queue / 10 / graphWidth}%`}} />
                <i className="benchmark-processing" style={{width: `${row.processing / 10 / graphWidth}%`}} />
                <i className="benchmark-deadline" style={{left: `${row.deadline / 10 / graphWidth}%`}} />
              </span>
              <span aria-hidden="true">{ms(row.latency)} ms</span>
            </li>)}
          </ol>
          <a download={run.label.toLowerCase().replaceAll(' ', '-') + '.csv'}
            href={`data:text/csv;charset=utf-8,${encodeURIComponent(run.csv)}`}>Download timing trace</a>
        </article>;
      })}
    </div>
  </section>;
}
