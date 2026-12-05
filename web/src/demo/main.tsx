import { useState } from 'react';
import { createRoot } from 'react-dom/client';
import { IncidentEvidence } from '../IncidentEvidence';
import { DeadlinePlot } from './DeadlinePlot';
import { FleetScene } from './FleetScene';
import { FleetTopology } from './FleetTopology';
import { ShimmerButton } from './magic-ui/shimmer-button';
import { commands, events, initialRollout, savedReport } from './trace';
import '@fontsource-variable/inter';
import '@fontsource-variable/space-grotesk';
import '../styles.css';
import './showcase.css';

const repo = 'https://github.com/archiips/fleet-release-console';
const chapters = [
  { label: 'Ready for rollout', detail: 'All three virtual devices are on v1.', action: 'Run simulated rollout' },
  { label: 'Canary updated', detail: 'Only the canary received v2. The other devices are still on v1.', action: 'Review canary results' },
  { label: 'Rollout paused', detail: 'Eight misses out of 20. The update stopped at the canary.', action: 'Open saved investigation' },
  { label: 'Incident investigated', detail: 'Open a cited measurement in the timeline to inspect the original values.', action: 'Approve simulated rollback' },
  { label: 'Recovery verified', detail: 'The canary confirmed v1 and a fresh window recorded zero misses.', action: 'Replay from start' },
];
const stages = ['Deploy', 'Compare', 'Investigate', 'Recover'];

function Showcase() {
  const [step, setStep] = useState(0);
  const chapter = chapters[step];
  const rollout = {
    ...initialRollout, reason: step >= 2 ? 'deadline_regression' : null,
    paused_at: step >= 2 ? 2 : undefined, recovered_at: step === 4 ? 5 : undefined,
  };
  const visibleEvents = events.slice(0, step === 0 ? 0 : step === 1 ? 1 : step === 4 ? events.length : 3);
  const visibleCommands = commands.slice(0, step === 4 ? 2 : step === 0 ? 0 : 1);

  return <div className="showcase">
    <a className="skip-link" href="#demo">Skip to simulation</a>
    <main>
      <nav className="project-nav" aria-label="Project links">
        <a href="#demo" className="project-name">
          <span className="project-mark" aria-hidden="true"><i /><i /><i /></span>
          Fleet Release Console
        </a>
        <div><a href="#system">Architecture</a><a href={repo}>GitHub</a></div>
      </nav>

      <section id="demo" className="project-hero" aria-labelledby="hero-title">
        <div className="hero-copy">
          <h1 id="hero-title">A release<br />in motion.</h1>
          <p>Ship a configuration to one device. If it misses deadlines, stop the release, inspect the evidence, and roll it back.</p>
          <div className="simulation-control">
            <div className="simulation-status" aria-live="polite">
              <h2>{chapter.label}</h2><p>{chapter.detail}</p>
            </div>
            <div className="play-actions">
              <ShimmerButton type="button" shimmerColor="#dec6ff" background="#49356e"
                shimmerDuration="2.2s" onClick={() => setStep(step === 4 ? 0 : step + 1)}>{chapter.action}</ShimmerButton>
              {step > 0 && step < 4 && <button type="button" className="secondary"
                onClick={() => setStep(0)}>Reset</button>}
            </div>
          </div>
        </div>
        <FleetScene step={step} />
      </section>

      <ol className="replay-progress" aria-label="Replay stages">
        {stages.map((stage, index) => <li key={stage}
          aria-current={step === index + 1 ? 'step' : undefined}
          data-complete={index + 1 <= step}><span>{index + 1}</span>{stage}</li>)}
      </ol>

      <div className="fleet-detail"><FleetTopology step={step} /></div>

      <div className="readout">
        <DeadlinePlot records={visibleEvents} />
        <section className="readout-side" aria-labelledby="decision-title">
          <h2 id="decision-title">Release decision</h2>
          {step < 2 && <><strong>Awaiting comparison</strong><p>Once the canary and baseline report their measurements, the rollout service checks the change against its deadline-miss limit.</p></>}
          {(step === 2 || step === 3) && <><strong>Promotion blocked</strong><p>The canary missed 40% of its deadlines. That is 40 percentage points above the baseline and exceeds the 10-point limit.</p></>}
          {step === 4 && <><strong>Rollback confirmed</strong><p>A new measurement window verified recovery on v1. The rest of the fleet never received the candidate.</p></>}
          {step >= 3 && <aside className="saved-investigation">
            <h3>Saved investigation example</h3><p>{savedReport.explanation}</p>
            <p><strong>Next check</strong> {savedReport.next}</p>
          </aside>}
        </section>
      </div>

      {step > 0 && <div className="public-evidence">
        <IncidentEvidence rollout={rollout} commands={visibleCommands}
          events={visibleEvents} citations={step >= 3 ? savedReport.citations : []} />
      </div>}
      <p className="demo-note">The replay uses synthetic readings and a saved report. It runs entirely in your browser.</p>

      <section className="project-details" id="system" aria-labelledby="how-heading">
        <h2 id="how-heading">How the system works</h2>
        <dl>
          <div><dt>Device layer</dt><dd>Virtual devices send acknowledgments and measurements. The portable C++ workload and USB bridge are host-tested for the planned Pico build.</dd></div>
          <div><dt>Release control</dt><dd>Python records commands in SQLite and compares the canary with a baseline. MQTT can carry device events between the simulator and controller.</dd></div>
          <div><dt>Local investigation</dt><dd>Ollama turns incident records into an explanation and cites the evidence. The operator approves rollback.</dd></div>
        </dl>
      </section>
      <footer className="project-details" aria-labelledby="run-heading">
        <h2 id="run-heading">Run the full console</h2>
        <p>Try more scenarios, inspect the raw records, and run a local model.</p>
        <div className="project-links"><a href={repo + '#run-the-simulator'}>Local setup</a>
          <a href={repo + '/blob/main/docs/local-llm.md'}>Local model setup</a>
          <a href={repo + '/blob/main/docs/investigator-evaluation.md'}>Investigator evaluation results</a></div>
      </footer>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<Showcase />);
