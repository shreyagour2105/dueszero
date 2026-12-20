export type ReadinessIssue = "starting" | "database" | "network" | "service";
export class ReadinessError extends Error {
  constructor(public issue: ReadinessIssue) {
    super({ starting: "The secure workspace server is still starting. Please try again.", database: "The database is not ready. Please try again shortly.", network: "Unable to reach the workspace server. Check your connection and try again.", service: "The workspace server is unavailable. Please try again shortly." }[issue]);
  }
}

export async function waitForAuthReady(url: string, signal: AbortSignal, onIssue: (issue: ReadinessIssue) => void, options: { budgetMs?: number; probeMs?: number; delayMs?: number } = {}) {
  const deadline = performance.now() + (options.budgetMs ?? 120_000);
  let delay = options.delayMs ?? 500;
  let issue: ReadinessIssue = "starting";
  while (performance.now() < deadline) {
    signal.throwIfAborted();
    const timeout = AbortSignal.timeout(Math.max(1, Math.ceil(Math.min(options.probeMs ?? 25_000, deadline - performance.now()))));
    const probeSignal = AbortSignal.any([signal, timeout]);
    try {
      const response = await fetch(url, { cache: "no-store", signal: probeSignal });
      if (response.status === 200) {
        const body = await response.json();
        if (body.status === "ready") return;
        issue = "service";
      } else if (response.status === 503) {
        const body = await response.json().catch(() => null);
        issue = body?.detail?.code === "storage_starting" ? "database" : "starting";
      } else if ([502, 504].includes(response.status)) issue = "starting";
      else if (response.status === 429 || response.status >= 500) issue = "service";
      else throw new ReadinessError("service");
    } catch (error) {
      signal.throwIfAborted();
      if (error instanceof ReadinessError) throw error;
      issue = timeout.aborted ? "starting" : "network";
    }
    onIssue(issue);
    const remaining = deadline - performance.now();
    if (remaining <= 0) break;
    await new Promise<void>((resolve, reject) => {
      signal.throwIfAborted();
      const abort = () => { clearTimeout(timer); reject(signal.reason); };
      const timer = setTimeout(() => { signal.removeEventListener("abort", abort); resolve(); }, Math.min(delay, remaining));
      signal.addEventListener("abort", abort, { once: true });
    });
    delay = Math.min(delay * 2, 5000);
  }
  throw new ReadinessError(issue);
}
