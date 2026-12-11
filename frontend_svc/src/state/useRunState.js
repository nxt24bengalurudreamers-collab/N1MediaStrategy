import { useCallback, useEffect, useState } from 'react';
import { api, ApiError } from '../api/client.js';

export const TERMINAL_STATUSES = ['succeeded', 'needs_review', 'failed'];
const POLL_INTERVAL_MS = 1000;

export function isTerminal(status) {
  return TERMINAL_STATUSES.includes(status);
}

// The last run per environment and use case is kept in sessionStorage,
// so a page reload does not lose the run in progress.
const storageKey = (envId, service) => `mse_run:${envId}:${service}`;

// State and actions for one use-case workspace (Strategy or Optimization).
export function useRunState({ service, envId }) {
  const [runId, setRunId] = useState(() => sessionStorage.getItem(storageKey(envId, service)));
  const [run, setRun] = useState(null);
  const [versions, setVersions] = useState([]);
  const [plan, setPlan] = useState(null);
  const [selectedVersion, setSelectedVersion] = useState(null); // null means latest
  const [outputError, setOutputError] = useState(null);
  const [actionError, setActionError] = useState(null);
  const [starting, setStarting] = useState(false);

  // Poll the run every second until it reaches a terminal status.
  useEffect(() => {
    if (!runId) return undefined;
    let cancelled = false;
    let timer = null;

    async function poll() {
      try {
        const next = await api.getRun(service, runId);
        if (cancelled) return;
        setRun(next);
        if (isTerminal(next.status)) return;
      } catch (err) {
        if (cancelled) return;
        if (err.code === 'NOT_FOUND') {
          sessionStorage.removeItem(storageKey(envId, service));
          setRunId(null);
          setRun(null);
        } else {
          setActionError(err);
        }
        return;
      }
      timer = setTimeout(poll, POLL_INTERVAL_MS);
    }

    poll();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [service, envId, runId]);

  // Load the version list and the plan once the run has produced output.
  const status = run?.status ?? null;
  const currentVersion = run?.current_version ?? null;
  const outputReady = Boolean(runId) && isTerminal(status) && status !== 'failed';

  useEffect(() => {
    if (!outputReady) return undefined;
    let cancelled = false;
    Promise.all([api.getVersions(service, runId), api.getPlan(service, runId, selectedVersion)])
      .then(([list, doc]) => {
        if (cancelled) return;
        setVersions(list.items ?? []);
        setPlan(doc);
        setOutputError(null);
      })
      .catch((err) => {
        if (cancelled) return;
        // The run is recorded but its saved plan file is gone (for example the local output folder was cleared):
        // forget the run so the page offers a new one, and say why.
        if (err.code === 'NOT_FOUND') {
          sessionStorage.removeItem(storageKey(envId, service));
          setRunId(null);
          setRun(null);
          setPlan(null);
          setOutputError(null);
          setActionError(
            new ApiError('RUN_FILES_MISSING', 'The saved files of the last run are no longer on the server. Start a new run.')
          );
          return;
        }
        setOutputError(err);
      });
    return () => {
      cancelled = true;
    };
  }, [service, envId, runId, outputReady, currentVersion, selectedVersion]);

  const startRun = useCallback(
    async (useCase, file) => {
      setActionError(null);
      setStarting(true);
      try {
        // Strategy uploads a brief. Optimization selects the campaign folder (its dataset id) instead.
        const upload = file
          ? await api.upload(file, useCase.use_case_id)
          : await api.selectFolder(service, useCase.dataset_id);
        const started = await api.startRun(service, {
          upload_id: upload.upload_id,
          use_case_id: useCase.use_case_id,
        });
        sessionStorage.setItem(storageKey(envId, service), started.run_id);
        setPlan(null);
        setVersions([]);
        setSelectedVersion(null);
        setOutputError(null);
        setRun({
          run_id: started.run_id,
          trace_id: started.trace_id,
          status: started.status ?? 'queued',
          stages: [],
          current_version: null,
          approval_status: null,
        });
        setRunId(started.run_id);
      } catch (err) {
        setActionError(err);
      } finally {
        setStarting(false);
      }
    },
    [service, envId]
  );

  const refreshRun = useCallback(async () => {
    if (!runId) return;
    try {
      setRun(await api.getRun(service, runId));
    } catch (err) {
      setActionError(err);
    }
  }, [service, runId]);

  // A chat reply that regenerated the plan: show the newest version.
  const onPlanChanged = useCallback(() => {
    setSelectedVersion(null);
    refreshRun();
  }, [refreshRun]);

  const markApproved = useCallback(() => {
    setRun((prev) => (prev ? { ...prev, approval_status: 'approved' } : prev));
    refreshRun();
  }, [refreshRun]);

  const active = Boolean(run) && !isTerminal(run.status);
  const approved = run?.approval_status === 'approved';
  const latest = versions.find((v) => v.version === currentVersion);
  const latestValid = latest ? latest.valid !== false : true;
  const canApprove = run?.status === 'succeeded' && !approved && latestValid && Boolean(plan);

  return {
    runId,
    run,
    plan,
    versions,
    selectedVersion,
    setSelectedVersion,
    outputError,
    actionError,
    starting,
    active,
    approved,
    canApprove,
    startRun,
    refreshRun,
    onPlanChanged,
    markApproved,
  };
}
