import { useCallback, useEffect, useState } from "react";
import api from "../../app/api";

const analyses = { baseURL: "/api/analyses" };
const github = { baseURL: "/api/github" };

export function useCountdown(until) {
  const [now, setNow] = useState(Date.now());
  useEffect(() => {
    if (!until) return undefined;
    setNow(Date.now());
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, [until]);
  if (!until) return "";
  const s = Math.max(0, Math.round((new Date(until).getTime() - now) / 1000));
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return `${h ? `${h}h ` : ""}${m}m ${s % 60}s`;
}

export function Quota({ refreshKey }) {
  const [quota, setQuota] = useState(null);
  const left = useCountdown(quota?.resets_at);
  const load = useCallback(() => {
    api.get("/limits", analyses).then((r) => setQuota(r.data)).catch(() => {});
  }, []);
  useEffect(load, [load, refreshKey]);
  useEffect(() => { if (left === "0m 0s") load(); }, [left, load]);
  if (!quota) return null;
  return (
    <p className={`gh-quota${quota.remaining ? "" : " empty"}`}>
      {quota.remaining
        ? `${quota.remaining} of ${quota.limit} scans left today`
        : `You have used all ${quota.limit} scans for today. You can still view saved reports.`}
      {" · "}Resets in {left}
    </p>
  );
}

export function Connect({ onChange }) {
  const [info, setInfo] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const query = new URLSearchParams(window.location.search);
    const code = query.get("code");
    const state = query.get("state");
    let request;
    if (code && state) {
      window.history.replaceState({}, "", window.location.pathname);
      request = api.post("/complete", { code, state }, github).then((r) => { onChange(); return r; });
    } else {
      request = api.get("", github);
    }
    request.then((r) => setInfo(r.data)).catch((e) => setError(e.response?.data?.detail || "GitHub connect failed"));
  }, [onChange]);

  const connect = () =>
    api.post("/connect", {}, github).then((r) => window.location.assign(r.data.url)).catch(() => setError("GitHub connect failed"));
  const disconnect = () =>
    api.delete("", github).then(() => { setInfo((i) => ({ ...i, login: null })); onChange(); });

  return (
    <div className="gh-connect">
      {info?.login && (<><span>GitHub connected: <strong>{info.login}</strong></span><button type="button" onClick={disconnect}>Disconnect</button></>)}
      {info?.enabled && !info.login && <button type="button" onClick={connect}>Connect GitHub (use your own limit, get more scans)</button>}
      {error && <span role="alert">{error}</span>}
    </div>
  );
}

export function Compare({ items }) {
  const done = items.filter((i) => i.status === "completed");
  const [pick, setPick] = useState({ a: "", b: "" });
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  if (done.length < 2) return null;

  const valid = (id) => done.some((i) => i.id === id);
  const run = () => {
    setError("");
    api.get("/compare", { ...analyses, params: pick })
      .then((r) => { setResult(r.data); setPick({ a: "", b: "" }); })
      .catch(() => setError("Compare failed"));
  };
  const languages = result ? [...new Set(result.flatMap((p) => Object.keys(p.languages)))] : [];

  return (
    <div className="gh-card">
      <h3>Compare two profiles</h3>
      <div className="gh-compare">
        {["a", "b"].map((key) => (
          <select key={key} aria-label={`Profile ${key}`} value={pick[key]} onChange={(e) => setPick({ ...pick, [key]: e.target.value })}>
            <option value="">Select a profile</option>
            {done.map((i) => <option key={i.id} value={i.id}>{i.login}</option>)}
          </select>
        ))}
        <button type="button" disabled={!valid(pick.a) || !valid(pick.b) || pick.a === pick.b} onClick={run}>Compare</button>
      </div>
      {error && <p role="alert">{error}</p>}
      {result && (
        <div className="gh-scroll">
          <table>
            <thead><tr><th>Metric</th>{result.map((p) => <th key={p.login}>{p.login}</th>)}</tr></thead>
            <tbody>
              <tr><td>Own repos</td>{result.map((p) => <td key={p.login}>{p.own_repos}</td>)}</tr>
              <tr><td>Files</td>{result.map((p) => <td key={p.login}>{p.total_files}</td>)}</tr>
              <tr><td>Size (MB)</td>{result.map((p) => <td key={p.login}>{(p.total_size_bytes / 1e6).toFixed(2)}</td>)}</tr>
              {languages.map((l) => (
                <tr key={l}><td>{l}</td>{result.map((p) => <td key={p.login}>{p.languages[l] ?? 0}%</td>)}</tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
