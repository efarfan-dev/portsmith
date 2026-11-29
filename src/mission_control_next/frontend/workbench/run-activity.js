/* Reads the events and timestamps shown in the Workbench activity and terminal views. */
// Only records belonging to this journey and attempt can supply terminal timestamps.
// Lifecycle times are local observations. Step times come from the selected runner.
// Keep the source identity stable for existing journal consumers.
export const LOCAL_SOURCE = "Mission Control";

export function runActivity(value, runId, stage) {
  const records = value.events || [];
  const last = records.findLastIndex(row => row.document.stage === stage &&
    (runId ? String(row.document.run?.id) === String(runId) : !row.document.run));
  if (last < 0) return [];
  let first = last;
  const revision = records[last].document.candidate_revision;
  while (first > 0) {
    const prior = records[first - 1].document;
    if (prior.stage !== stage || prior.candidate_revision !== revision ||
        (prior.run && String(prior.run.id) !== String(runId))) break;
    first--;
  }
  const lines = new Map();
  function add(key, time, source, message, conclusion) {
    if (!time || !Number.isFinite(Date.parse(time)) || !message || lines.has(key)) return;
    lines.set(key, {key, time, source, message, conclusion});
  }
  let status = '';
  for (const entry of records.slice(first, last + 1)) {
    const event = entry.document, run = event.run;
    if (runId && run && String(run.id) !== String(runId)) continue;
    const phase = run?.status || event.message;
    if (phase !== status) {
      const message = run ? ({
        queued: 'Queued on GitHub', in_progress: 'Runner executing approved commands',
        completed: 'Runner finished · collecting execution evidence',
      }[run.status] || event.message) : event.message;
      add(entry.id, entry.created_at_utc, LOCAL_SOURCE, run ? 'Run '+run.id+' · '+message : message, run?.conclusion);
      status = phase;
    }
    for (const step of run?.workflow_steps || []) {
      const key = [run.id, step.job_id, step.number].join('/');
      if (step.conclusion === 'skipped') lines.delete(key + '/start');
      else add(key + '/start', step.started_at, 'GitHub', step.name + ' · started');
      add(key + '/end', step.completed_at, 'GitHub', step.name + ' · ' + (step.conclusion || 'finished'), step.conclusion);
    }
  }
  return [...lines.values()].sort((a,b) => Date.parse(a.time) - Date.parse(b.time));
}
export function activityText(events, localLabel = LOCAL_SOURCE) {
  return events.map(({time, source, message}) =>
    new Date(time).toISOString().slice(11, 19) + ' UTC  ' + (source === LOCAL_SOURCE ? localLabel : source) + '  ' + message).join('\n');
}

export function addedActivity(current, previous) {
  const seen = new Map(previous.map(row => [row.key, row]));
  return current.filter(row => {
    const old = seen.get(row.key);
    return !old || old.time !== row.time || old.message !== row.message || old.conclusion !== row.conclusion;
  });
}
