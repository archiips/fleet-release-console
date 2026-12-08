import { useLayoutEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { IncidentEvidence } from '../IncidentEvidence';
import { DeadlinePlot } from './DeadlinePlot';
import { InferenceReview, type InferenceReport } from '../InferenceReview';
import sample from './inference-sample.json';
import measuredInference from './inference-t4.json';
import { InferenceLab } from './InferenceLab';
import { KafkaReplay } from './KafkaReplay';
import { MeasuredReplay } from './MeasuredReplay';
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
  { label: 'All three devices are working', detail: 'Try the new settings on one device first. Keep the other two on the old settings.', action: 'Send the update to one device' },
  { label: 'The first device got the update', detail: 'It confirmed the new settings. Now give it and a device on the old settings the same 20 readings to process.', action: 'Run the same test on both devices' },
  { label: 'The server stopped the update', detail: 'The old settings handled every reading on time. The new settings finished eight readings late, so the third device stayed on the old settings.', action: 'See why it stopped' },
  { label: 'The update made the device slower', detail: 'The server paused the release. The AI summary explains the numbers, and you decide whether to undo the update.', action: 'Restore the old settings' },
  { label: 'The device is working again', detail: 'It confirmed the old settings and handled all 20 readings on time in a new test.', action: 'Start over' },
];
const stages = ['Try the update', 'Test both devices', 'Review the result', 'Undo the update'];

function Showcase() {
  const [step, setStep] = useState(0);
  const active = step > 0;
  const stage = useRef<HTMLElement>(null);
  const previousMode = useRef(active);
  useLayoutEffect(() => {
    if (previousMode.current === active) return;
    previousMode.current = active;
    stage.current?.focus({ preventScroll: true });
    stage.current?.scrollIntoView({ block: 'start', behavior: 'instant' });
  }, [active]);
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
        <div><a href="#measured">Benchmark</a><a href="#inference">GPU replay</a><a href="#inference-lab">AI experiments</a><a href="#system">Architecture</a><a href={repo}>GitHub</a></div>
      </nav>

      <section ref={stage} tabIndex={-1} id="demo" className="project-hero"
        data-mode={active ? 'simulation' : 'intro'} aria-labelledby={active ? 'simulation-title' : 'hero-title'}>
        {active && <div className="sim-header">
          <h1 id="simulation-title">Rollout simulation</h1>
          <p>Step {step} of {stages.length} · {stages[step - 1]}</p>
        </div>}
        <div className="hero-copy">
          {!active && <>
            <h1 id="hero-title">Try an update<br />on one device.</h1>
            <p>See how a fleet can catch a slow update before it reaches every device.</p>
          </>}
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

      {step >= 2 && <div className="readout" data-investigation={step === 3}>
        <DeadlinePlot records={visibleEvents} />
        {step === 3 && <section className="readout-side" aria-labelledby="decision-title">
          <h2 id="decision-title">What the AI saw</h2>
          <p>{savedReport.explanation}</p>
          <p><strong>Suggested next step</strong> {savedReport.next}</p>
          <p>This is a saved example from the simulation.</p>
        </section>}
      </div>}

      {step > 0 && <details className="technical-evidence">
        <summary>View device details and raw records</summary>
        <div className="fleet-detail"><FleetTopology step={step} /></div>
        <div className="public-evidence">
          <IncidentEvidence rollout={rollout} commands={visibleCommands}
            events={visibleEvents} citations={step >= 3 ? savedReport.citations : []} />
        </div>
      </details>}
      <p className="demo-note">The replay uses synthetic readings and a saved report. It runs entirely in your browser.</p>

      <MeasuredReplay />
      <InferenceReview sample={sample as InferenceReport} />
      <details>
        <summary>Replay the measured two-model T4 experiment</summary>
        <InferenceReview sample={measuredInference as InferenceReport} anchor="measured-inference" />
      </details>
      <InferenceLab />
      <KafkaReplay />

      <section className="project-details" id="system" aria-labelledby="how-heading">
        <h2 id="how-heading">How the system works</h2>
        <dl>
          <div><dt>Device layer</dt><dd>In the replay, the glowing paths show messages traveling between the controller and simulated devices. The first physical Pico test will use USB for those messages and run the C++ workload on the boards.</dd></div>
          <div><dt>Release control</dt><dd>Python records commands in SQLite and compares the canary with a baseline. MQTT can carry device events between the simulator and controller.</dd></div>
          <div><dt>Local investigation</dt><dd>Ollama turns incident records into an explanation and cites the evidence. The operator approves rollback.</dd></div>
        </dl>
      </section>
      <footer className="project-details" aria-labelledby="run-heading">
        <h2 id="run-heading">Run the full console</h2>
        <p>Try more scenarios, inspect the raw records, and run a local model.</p>
        <div className="project-links"><a href={repo + '#quickstart'}>Local setup</a>
          <a href={repo + '/blob/main/docs/local-llm.md'}>Local model setup</a>
          <a href={repo + '/blob/main/docs/investigator-evaluation.md'}>Investigator evaluation results</a></div>
      </footer>
    </main>
  </div>;
}

createRoot(document.getElementById('root')!).render(<Showcase />);
