import { useEffect, useRef, useState } from 'react';
import type { createInferenceScene } from './inference-scene';
import './inference-lab.css';

const experiments = {
  Drafting: {
    stages: ['Draft sends three tokens', 'Target rejects “failed”', 'Verified text streams'],
    lanes: ['Draft model', 'Target model', 'Reader'],
    contents: [['The', 'cache', 'failed'], ['The', 'cache', 'warmed'], ['The', 'cache', 'warmed']],
    note: 'The orange token was rejected. Only verified text reaches the reader.',
  },
  Diagnosis: {
    stages: ['Two sources arrive', 'Specialists cite evidence', 'Fleet matches the event window'],
    lanes: ['Request trace', 'Server log', 'Evidence join'],
    contents: [['Trace T1', 'Stream ended'], ['Log L1', 'Engine exited'], ['T1 + L1', 'Same time window']],
    note: 'Aligned timestamps support correlation. Confirm the fault before assigning cause.',
  },
};

export function InferenceLab() {
  const [tab, setTab] = useState<keyof typeof experiments>('Drafting');
  const [step, setStep] = useState(0);
  const [playing, setPlaying] = useState(false);
  const example = experiments[tab];
  const canvas = useRef<HTMLCanvasElement>(null);
  const scene = useRef<ReturnType<typeof createInferenceScene> | null>(null);
  const [ready, setReady] = useState(false);

  useEffect(() => {
    let disposed = false;
    void import('./inference-scene').then(({ createInferenceScene }) => {
      if (!canvas.current || disposed) return;
      scene.current = createInferenceScene(canvas.current);
      setReady(true);
    }).catch(() => { /* The stages remain playable without WebGL. */ });
    return () => { disposed = true; scene.current?.dispose(); scene.current = null; };
  }, []);

  useEffect(() => {
    if (ready) scene.current?.show(tab, step, !matchMedia('(prefers-reduced-motion: reduce)').matches);
  }, [ready, tab, step]);

  useEffect(() => {
    if (!playing) return;
    const timer = window.setTimeout(() => {
      setStep(step + 1);
      if (step === 1) setPlaying(false);
    }, 900);
    return () => window.clearTimeout(timer);
  }, [playing, step]);

  function play() {
    if (playing) {
      setPlaying(false);
    } else if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      setStep(2);
    } else {
      setStep(0);
      setPlaying(true);
    }
  }

  return <section className="inference-lab" id="inference-lab" aria-labelledby="inference-lab-title">
    <h2 id="inference-lab-title">Inside an AI reply</h2>
    <p>Illustrative replay</p>
    <div className="inference-lab-controls">
      {(['Drafting', 'Diagnosis'] as const).map(name => <button key={name} type="button"
        aria-pressed={tab === name} onClick={() => { setTab(name); setStep(0); setPlaying(false); }}>{name}</button>)}
      <button type="button" onClick={play}>{playing ? 'Pause example' : 'Play example'}</button>
    </div>
    <div className="inference-lab-render" data-renderer={ready ? "webgl" : "schematic"}>
      <canvas ref={canvas} aria-hidden="true" hidden={!ready} />
    </div>
    <div className="inference-lab-board" data-step={step} data-experiment={tab}>
      {example.lanes.map((lane, index) => <div className="inference-lab-lane" key={lane} data-visible={
        index <= step || tab === 'Diagnosis' && index < 2}>
        <h3>{lane}</h3>
        <div className="inference-lab-pieces">{example.contents[index].map(piece => <span key={piece}>{piece}</span>)}</div>
      </div>)}
    </div>
    <div className="inference-lab-controls">
      {example.stages.map((stage, index) => <button key={stage} type="button" aria-pressed={step === index}
        onClick={() => { setStep(index); setPlaying(false); }}>{stage}</button>)}
    </div>
    <p>{example.note}</p>
  </section>;
}
