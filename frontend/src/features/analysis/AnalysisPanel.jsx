import { useCallback, useEffect, useState } from "react";
import { useDispatch, useSelector } from "react-redux";
import { fetchGlobal, fetchHistory, openAnalysis, progress, removeAnalysis, startAnalysis } from "./analysisSlice";
import { Compare, Connect, Quota, useCountdown } from "./Extras";

function Bars({ items }) {
  return items.map(([name, value]) => (
    <div key={name} className="gh-bar">
      <span>{name}</span>
      <div className="gh-track"><div style={{ width: `${value}%` }} /></div>
      <span>{value}%</span>
    </div>
  ));
}

function Counts({ p }) {
  const values = [["Public repos", p.repo_total], ["Forks (not counted)", p.forks], ["Own repos", p.total],
    ["Scanned", p.done - p.failed], ["Failed", p.failed]];
  return (
    <dl className="gh-counts">
      {values.map(([label, value]) => (<div key={label}><dt>{label}</dt><dd>{value}</dd></div>))}
    </dl>
  );
}

const LOADING_TEXT = {
  queued: "Queued. The scan will start shortly…",
  scanning: "Scanning repositories…",
  waiting_rate_limit: "GitHub rate limit reached. The scan will resume automatically…",
};

function Loader({ p }) {
  const percent = p.total ? Math.round((p.done / p.total) * 100) : 0;
  const resume = useCountdown(p.status === "waiting_rate_limit" ? p.resume_at : null);
  return (
    <div className="gh-loading" role="status">
      <div className="gh-orbit" aria-hidden="true"><i /><i /><i /></div>
      <div className="gh-loading-body">
        <strong>{LOADING_TEXT[p.status]}{resume && ` (in ${resume})`}</strong>
        <div className={`gh-progress${p.total ? "" : " unknown"}`}>
          <div style={p.total ? { width: `${percent}%` } : undefined} />
        </div>
        <small>{p.total ? `${p.done} / ${p.total} repos · ${percent}%` : "Fetching repository list…"}</small>
      </div>
    </div>
  );
}

export default function AnalysisPanel() {
  const dispatch = useDispatch();
  const { items, selected, overall, error } = useSelector((s) => s.analysis);
  const [username, setUsername] = useState("");
  const [quotaKey, setQuotaKey] = useState(0);
  const refreshQuota = useCallback(() => setQuotaKey((k) => k + 1), []);

  useEffect(() => {
    const reload = () => { dispatch(fetchHistory()); dispatch(fetchGlobal()); };
    const onProgress = ({ detail }) => {
      dispatch(progress(detail));
      if (detail.status === "completed") dispatch(fetchGlobal());
    };
    reload();
    window.addEventListener("analysis_progress", onProgress);
    window.addEventListener("socket_connected", reload); // catch missed events
    return () => {
      window.removeEventListener("analysis_progress", onProgress);
      window.removeEventListener("socket_connected", reload);
    };
  }, [dispatch]);

  const current = items.find((i) => i.id === selected?.id);
  useEffect(() => {
    if (current?.status === "completed") dispatch(openAnalysis(current.id));
  }, [current?.status, current?.id, dispatch]);

  const submit = async () => {
    const name = username.trim();
    if (!name) return;
    const result = await dispatch(startAnalysis(name));
    refreshQuota();
    // clear only on success, so a failed request can be retried
    if (startAnalysis.fulfilled.match(result)) setUsername("");
  };

  return (
    <section className="gh">
      <h2>GitHub Analyzer</h2>
      <Connect onChange={refreshQuota} />
      <Quota refreshKey={quotaKey} />
      <div className="gh-search">
        <input onKeyDown={(e) => e.key === "Enter" && submit()} value={username} onChange={(e) => setUsername(e.target.value)} placeholder="GitHub username" />
        <button type="button" disabled={!username.trim()} onClick={submit}>Analyze</button>
      </div>
      {error && <p role="alert" className="error-alert">{error}</p>}

      {items.map((i) => (
        <article key={i.id} className="gh-card">
          <header>
            <button type="button" className="gh-name" onClick={() => dispatch(openAnalysis(i.id))}>{i.login}</button>
            <span className="gh-status">{i.status.replaceAll("_", " ")}</span>
            <button type="button" className="gh-remove" onClick={() => dispatch(removeAnalysis(i.id))}>Remove</button>
          </header>
          {LOADING_TEXT[i.status] && <Loader p={i} />}
          <Counts p={i} />
          {i.error && <small>{i.error}</small>}
        </article>
      ))}

      {selected && (
        <div className="gh-card">
          <h3>{selected.login}</h3>
          <p>{selected.report.total_files} files, {(selected.report.total_size_bytes / 1e6).toFixed(2)} MB</p>
          <Bars items={Object.entries(selected.report.languages)} />
          <div className="gh-scroll">
            <table>
              <thead><tr><th>Extension</th><th>Files</th><th>File %</th><th>Size %</th></tr></thead>
              <tbody>
                {selected.report.extensions.map((e) => (
                  <tr key={e.extension}><td>{e.extension}</td><td>{e.file_count}</td><td>{e.file_percentage}</td><td>{e.size_percentage}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          {selected.similar.length > 0 && <p>Similar in your list: {selected.similar.map((x) => `${x.login} (${x.similarity}%)`).join(", ")}</p>}
        </div>
      )}

      <Compare items={items} />

      {overall && overall.profiles > 0 && (
        <div className="gh-card">
          <h3>Final analysis</h3>
          <p>{overall.profiles} scanned profiles, median {overall.median_files} files</p>
          <Bars items={overall.languages.map((l) => [l.language, l.average_share])} />
        </div>
      )}
    </section>
  );
}
