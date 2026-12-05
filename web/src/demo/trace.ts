import type { Dispatch, Evidence } from '../IncidentEvidence';

const rolloutId = 'simulated-regression';
const canary = 'pico-01';
const baseline = 'pico-03';
const candidateOperation = 'candidate-command';
const recoveryOperation = 'restore-command';

export const initialRollout = {
  id: rolloutId, canary, baseline, started_at: 0, reason: null as string | null,
};

export const commands: Dispatch[] = [
  { operation_id: candidateOperation, rollout_id: rolloutId, device_id: canary,
    configuration_version: 'v2', sent_at: 0 },
  { operation_id: recoveryOperation, rollout_id: rolloutId, device_id: canary,
    configuration_version: 'v1', sent_at: 3 },
];

export const events: Evidence[] = [
  { event_id: 'candidate-ack', kind: 'ack', operation_id: candidateOperation,
    device_id: canary, received_at: 1, accepted: true },
  { event_id: 'baseline-reading', kind: 'measurement', operation_id: candidateOperation,
    device_id: baseline, run_id: rolloutId, scheduled: 20, completed: 20, late: 0,
    received_at: 2, accepted: true },
  { event_id: 'candidate-reading', kind: 'measurement', operation_id: candidateOperation,
    device_id: canary, run_id: rolloutId, scheduled: 20, completed: 20, late: 8,
    received_at: 2, accepted: true },
  { event_id: 'restore-ack', kind: 'ack', operation_id: recoveryOperation,
    device_id: canary, received_at: 4, accepted: true },
  { event_id: 'recovery-baseline', kind: 'measurement', operation_id: recoveryOperation,
    device_id: baseline, run_id: recoveryOperation, scheduled: 20, completed: 20, late: 0,
    received_at: 5, accepted: true },
  { event_id: 'recovery-reading', kind: 'measurement', operation_id: recoveryOperation,
    device_id: canary, run_id: recoveryOperation, scheduled: 20, completed: 20, late: 0,
    received_at: 5, accepted: true },
];

export const savedReport = {
  explanation: 'The device with the new settings finished 8 of its 20 readings late. The device with the old settings finished all 20 on time. The difference was large enough to stop the release.',
  next: 'Compare the old and new settings to find where the device started waiting longer.',
  citations: ['baseline-reading', 'candidate-reading'],
};
