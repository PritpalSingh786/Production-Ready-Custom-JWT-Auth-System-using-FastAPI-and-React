from pathlib import PurePosixPath
import numpy as np
import pandas as pd

SCANNER_VERSION = 1
VENDOR_DIRS = {"node_modules", "vendor", "venv", ".venv", "dist", "build", "third_party"}
LANGUAGES = {".py": "Python", ".ipynb": "Python", ".js": "JavaScript", ".jsx": "JavaScript",
             ".ts": "TypeScript", ".tsx": "TypeScript", ".java": "Java", ".kt": "Kotlin", ".go": "Go",
             ".rs": "Rust", ".rb": "Ruby", ".php": "PHP", ".c": "C/C++", ".h": "C/C++", ".cpp": "C/C++",
             ".cs": "C#", ".swift": "Swift", ".dart": "Dart", ".html": "HTML/CSS", ".css": "HTML/CSS",
             ".sh": "Shell", ".sql": "SQL"}

def extension_stats(files):
    stats = {}
    for path, size in files:
        p = PurePosixPath(path)
        if VENDOR_DIRS & set(p.parts[:-1]):
            continue
        row = stats.setdefault(p.suffix.lower()[:100] or "No Extension", [0, 0])
        row[0] += 1
        row[1] += size
    return stats

def _frame(rows):
    return pd.DataFrame(rows, columns=["login", "extension", "file_count", "size_bytes"])

def _shares(df):
    """login x language matrix, each row = % of code files."""
    df = df.assign(language=df["extension"].map(LANGUAGES)).dropna(subset=["language"])
    table = df.pivot_table(index="login", columns="language", values="file_count", aggfunc="sum", fill_value=0)
    return table.div(table.sum(axis=1), axis=0) * 100

def profile_report(rows):
    df = _frame(rows)
    total_files, total_size = int(df["file_count"].sum()), int(df["size_bytes"].sum())
    ext = df.groupby("extension")[["file_count", "size_bytes"]].sum().sort_values("file_count", ascending=False)
    shares = _shares(df)
    return {
        "total_files": total_files,
        "total_size_bytes": total_size,
        "languages": {} if shares.empty else shares.iloc[0].sort_values(ascending=False).round(2).to_dict(),
        "extensions": [
            {"extension": name, "file_count": int(r.file_count), "size_bytes": int(r.size_bytes),
             "file_percentage": round(r.file_count / total_files * 100, 2),
             "size_percentage": round(r.size_bytes / total_size * 100, 2) if total_size else 0}
            for name, r in ext.head(30).iterrows()],
    }

def global_report(rows):
    df = _frame(rows)
    if df.empty:
        return {"profiles": 0, "median_files": 0, "languages": []}
    shares = _shares(df)
    return {
        "profiles": int(df["login"].nunique()),
        "median_files": float(np.median(df.groupby("login")["file_count"].sum())),
        "languages": [] if shares.empty else [
            {"language": k, "average_share": round(float(v), 2)}
            for k, v in shares.mean().sort_values(ascending=False).items()],
    }

def similar(rows, login):
    shares = _shares(_frame(rows))
    if login not in shares.index:
        return []
    matrix = shares.to_numpy(dtype=float)
    unit = matrix / np.linalg.norm(matrix, axis=1, keepdims=True)
    scores = unit @ unit[shares.index.get_loc(login)]
    ranked = sorted(zip(shares.index, scores), key=lambda t: -t[1])
    return [{"login": n, "similarity": round(float(s) * 100, 1)} for n, s in ranked if n != login][:5]
