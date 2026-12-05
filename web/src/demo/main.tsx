import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { IncidentEvidence } from '../IncidentEvidence';
import { commands, events, initialRollout, savedReport } from './trace';
import '../styles.css';
import './showcase.css';

const repo = 'https://github.com/archiips/fleet-release-console';
const chapters = [
  { label: 'Ready for rollout', detail: 'All three virtual devices are on version v1.', action: 'Run simulated rollout' },
  { label: 'Canary updated', detail: 'Only pico-01 received v2. The target and baseline are still on v1.', action: 'Review canary results' },
  { label: 'Rollout paused', detail: 'The candidate exceeded the deadline-miss limit. The remaining target stayed on v1.', action: 'Open saved investigation' },
  { label: 'Incident investigated', detail: 'Open a cited measurement in the timeline to inspect the original values.', action: 'Approve simulated rollback' },
  { label: 'Recovery verified', detail: 'The canary confirmed v1. A fresh comparison recorded zero missed deadlines.', action: 'Replay from start' },
];

function Showcase() {
  const [step, setStep] = useState(0);
  const chapter = chapters[step];
  const rollout = {
    ...initialRollout, reason: step >= 2 ? 'deadline_regression' : null,
    paused_at: step >= 2 ? 2 : undefined,
    recovered_at: step === 4 ? 5 : undefined,
  };
  return <div className="showcase">
    <main>
      <nav className="project-nav" aria-label="Project links">
        <a href="#demo" className="project-name">Fleet Release Console</a>
        <a href={repo}>View source on GitHub</a>
      </nav>
      <header className="project-hero">
        <h1>Catch a bad release before it reaches the fleet.</h1>
        <p>Fleet Release Console updates one device first, compares it with a baseline, and helps the operator investigate and recover when performance drops.</p>
        <a className="demo-link" href="#demo">Try the interactive demo</a>
      </header>
      <section id="demo" className="demo-panel" aria-labelledby="demo-title">
        <div className="demo-header">
          <div>
            <h2 id="demo-title">Try a rollout</h2>
            <p>Simulation replay</p>
          </div>
          {step > 0 && step < 4 && <button type="button" className="secondary" onClick={() => setStep(0)}>Reset demo</button>}
        </div>
        <div className="demo-status">
          <div aria-live="polite"><h3>{chapter.label}</h3><p>{chapter.detail}</p></div>
          <button type="button" onClick={() => setStep(step === 4 ? 0 : step + 1)}>{chapter.action}</button>
        </div>
        {step >= 3 && <aside className="saved-investigation">
          <h3>Saved investigation example</h3>
          <p>{savedReport.explanation}</p>
          <p><strong>Next check</strong> {savedReport.next}</p>
        </aside>}
        {step > 0 && <IncidentEvidence key={step === 4 ? 'recovery' : 'candidate'} rollout={rollout}
          commands={commands.slice(0, step === 4 ? 2 : 1)}
          events={events.slice(0, step === 1 ? 1 : step === 4 ? events.length : 3)}
          citations={step >= 3 ? savedReport.citations : []} />}
        <p className="demo-note">This browser-only replay uses synthetic readings and a saved example report. It needs no hardware or local model.</p>
      </section>
      <section className="project-details" aria-labelledby="how-heading">
        <h2 id="how-heading">How the system works</h2>
        <dl>
          <div><dt>Release control</dt><dd>Python tracks commands and device acknowledgments in SQLite. The backend uses explicit rules to pause or promote the rollout.</dd></div>
          <div><dt>Incident investigation</dt><dd>Ollama runs on the operator’s computer. Its explanation points to stored evidence. The operator controls rollback.</dd></div>
          <div><dt>Device workload</dt><dd>The simulator already runs end to end. The C++ workload and serial adapter have host tests. Physical Pico timing and integration are pending.</dd></div>
        </dl>
      </section>
      <section className="project-details" aria-labelledby="run-heading">
        <h2 id="run-heading">Run the full console</h2>
        <p>Use the local simulator to try other scenarios, inspect the raw records, or bring your own Ollama model.</p>
        <div className="project-links"><a href={repo + '#run-the-simulator'}>Local setup</a>
          <a href={repo + '/blob/main/docs/local-llm.md'}>Local model setup</a>
          <a href={repo + '/blob/main/docs/investigator-evaluation.md'}>Investigator evaluation results</a></div>
      </section>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<Showcase />);
