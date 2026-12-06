/* What a person may accept when they approve a target run, before it runs. No drawing here. */

// The kinds, in the order shown, with the words the result uses for each (journey.ACCEPTABLE).
export const AHEAD_KINDS = [
  ["line_endings", "Its line endings (\\r\\n against \\n)"],
  ["program_suffix", "The .exe on the project's own test programs"],
];
export const AHEAD_HEADING = "If Windows' own way of writing is the only difference";
export const AHEAD_NOTE = "The comparison stays exact. If this run differs from the original only in one of these, accept it without asking me again. The result will say what differed and that you accepted it before the run.";

// The kinds offered for this check: only where one of its two machines is Windows, which is where these
// differences come from, and not in a check shared with a model comparison, where nothing can be accepted.
export function aheadKinds(value, profiles) {
  const systems = [value?.plan?.original, value?.root?.document?.target].map(name => profiles?.[name]?.os);
  if (!systems.includes("windows") || value?.root?.document?.comparison_parent) return [];
  return AHEAD_KINDS;
}

// The options sent with the approval of a target run (undefined when there is nothing to say).
export function targetRunOptions(reviewFailure, accepted) {
  const options = {};
  if (reviewFailure) options.review_failure = true;
  const kinds = AHEAD_KINDS.map(([kind]) => kind).filter(kind => (accepted || []).includes(kind));
  if (kinds.length) options.accept_if_only = kinds;
  return Object.keys(options).length ? options : undefined;
}
