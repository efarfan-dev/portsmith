/* Sends requests to Portsmith's web API for all app pages. */
let session;
async function read(path, format, signal) {
  try {
    const response = await fetch(path, {cache:"no-store", signal:signal ?? AbortSignal.timeout(120000)});
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new Error(data?.message || (data?.error ? "Portsmith could not load this: " + data.error + "." : "Portsmith could not load this (code " + response.status + "). Refresh to try again."));
    }
    return await response[format]();
  } catch (error) {
    if (signal?.aborted) throw error;
    if (error.name === "TimeoutError") throw new Error("Portsmith took too long to respond. Try refreshing.");
    if (error instanceof TypeError) throw new Error("Cannot reach Portsmith. Check that the local app is running, then try again.");
    if (error instanceof SyntaxError) throw new Error("Portsmith returned an unreadable response. Try refreshing.");
    throw error;
  }
}
export const get = (path, {signal} = {}) => read(path, "json", signal);
// For something the page asks about again and again. The server marks each answer; the page
// sends back the mark of the answer it already has and the server replies "unchanged", with no
// body, when nothing is different. Gives {unchanged:true} or {value, mark}.
export async function getIfChanged(path, mark) {
  try {
    const response = await fetch(path, {cache:"no-store", signal:AbortSignal.timeout(120000),
      headers: mark ? {"If-None-Match": mark} : {}});
    if (response.status === 304) return {unchanged:true, mark};
    if (!response.ok) {
      const data = await response.json().catch(() => null);
      throw new Error(data?.message || (data?.error ? "Portsmith could not load this: " + data.error + "." : "Portsmith could not load this (code " + response.status + "). Refresh to try again."));
    }
    return {value: await response.json(), mark: response.headers.get("ETag")};
  } catch (error) {
    if (error.name === "TimeoutError") throw new Error("Portsmith took too long to respond. Try refreshing.");
    if (error instanceof TypeError) throw new Error("Cannot reach Portsmith. Check that the local app is running, then try again.");
    if (error instanceof SyntaxError) throw new Error("Portsmith returned an unreadable response. Try refreshing.");
    throw error;
  }
}
export const text = path => read(path, "text");
export async function state() {
  const value = await get("/api/state");
  session = value.session_token;
  return value;
}
// An action normally confirms within seconds; long work continues in the background and is
// followed by the page. Without a limit, a server that stops answering would leave the button
// busy for ever. Uploads are exempt: a large project can honestly take longer.
const ACTION_LIMIT = 180000;
async function submit(path, options, renewed = false) {
  if (!session) await state();
  let response, value;
  try {
    response = await fetch(path, {
      ...options,
      headers: { ...options.headers, "X-Mission-Control-Session": session },
      signal: options.signal ?? (options.limit === false ? undefined : AbortSignal.timeout(ACTION_LIMIT)),
    });
    value = await response.json();
  } catch (error) {
    if (error?.name === "TimeoutError")
      throw new Error("Portsmith did not confirm this action in time. It may still have gone through: refresh to check the saved status before trying again.");
    throw new Error(response ? (response.status >= 500
        ? "Portsmith ran into a problem it did not expect, so this action was not confirmed. Refresh to check the saved status before trying again."
        : "Portsmith returned an unreadable confirmation. Refresh to check the saved status.") :
      "Connection lost before Portsmith confirmed the action. Refresh to check its saved status before trying again.");
  }
  // This exact middleware rejection occurs BEFORE the action is dispatched.
  // Network errors and uncertain application mutations are never retried.
  if (
    !renewed &&
    response.status === 403 &&
    value.message ===
      "Refresh the local application before submitting an action."
  ) {
    await state();
    return submit(path, options, true);
  }
  if (!response.ok && response.status === 403 && value?.message === "Refresh the local application before submitting an action.")
    throw new Error("This page is out of date. Refresh it, then try the action again. Nothing was sent.");
  if (!response.ok)
    throw new Error(value?.message || (value?.error ? "Portsmith could not complete that: " + value.error + "." : "Portsmith could not complete that (code " + response.status + "). Refresh and try again."));
  return value;
}
export async function action(operation, args = {}) {
  return submit("/api/actions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ operation, arguments: args }),
  });
}
export async function upload(file, name, draft) {
  const query = new URLSearchParams({ filename: file.name });
  if (draft) {
    query.set("draft", "1");
    for (const key of ["intake", "original", "target"]) if (draft[key]) query.set(key, draft[key]);
  }
  if (name) query.set("name", name);
  return submit("/api/import?" + query, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
    limit: false,
  });
}

export function sourceURL(project, path, revision) {
  return "/api/source?" + new URLSearchParams({ id: project, path, revision });
}
export function evidenceURL(plan, member) {
  return "/api/evidence?" + new URLSearchParams({ plan, member });
}
// A download from the older source screen is always the project in its original language. An
// English copy is offered where a check finishes: "Download ZIP" in the Workbench asks which one.
export function downloadURL(id, kind = "export") {
  return "/api/" + kind + "?" + new URLSearchParams({id});
}

export const scopeURL = (path) => path;

// Scope each call explicitly. Two panes never share a mutable provider variable.
export function forBranch(comparison, branch) {
  if (!comparison || !branch)
    return {
      get,
      state,
      action,
      upload,
      sourceURL,
      evidenceURL,
      downloadURL,
      scopeURL,
    };
  const scopedURL = (path) => {
    const url = new URL(path, location.origin);
    if (url.origin !== location.origin || !url.pathname.startsWith("/api/"))
      return path;
    url.searchParams.set("comparison", comparison);
    url.searchParams.set("branch", branch);
    return url.pathname + url.search;
  };
  return {
    scopeURL: scopedURL,
    get: (path) => get(scopedURL(path)),
    state,
    action: (operation, args = {}) =>
      action(operation, { ...args, comparison, branch }),
    sourceURL: (...args) => scopedURL(sourceURL(...args)),
    evidenceURL: (...args) => scopedURL(evidenceURL(...args)),
    downloadURL: (...args) => scopedURL(downloadURL(...args)),
  };
}
