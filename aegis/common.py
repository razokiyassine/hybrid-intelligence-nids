from __future__ import annotations

import hashlib
import json
import platform
import csv
import gzip
import io
import zipfile
from contextlib import contextmanager
from pathlib import Path

from .schema import normalize_header, select_features


def write_json(path: Path, obj: dict | list) -> None:
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8")


def new_output(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=False)
    return path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def source_path(input_path: str) -> Path:
    if input_path != "auto":
        path = Path(input_path)
        if not path.is_file():
            raise FileNotFoundError(path)
        return path
    candidates = sorted(p for p in Path("data/raw").iterdir() if p.is_file() and p.name.lower().endswith((".csv", ".csv.gz", ".zip")))
    if len(candidates) != 1:
        raise ValueError(f"Placer exactement un CSV/CSV.GZ/ZIP dans data/raw, ou utiliser --input. Fichiers trouvés : {[p.name for p in candidates]}")
    return candidates[0]


def _header_valid(stream) -> bool:
    try:
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            header = next(csv.reader(text))
            select_features([normalize_header(c) for c in header])
        return True
    except (ValueError, StopIteration, UnicodeError):
        return False


@contextmanager
def open_csv(path: Path):
    """Open the one NF3 data member; official BagIt ZIPs also contain a dictionary CSV."""
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            candidates = [m for m in archive.infolist() if not m.is_dir() and m.filename.lower().endswith(".csv")]
            members = [m for m in candidates if _header_valid(archive.open(m))]
            if len(members) != 1:
                raise ValueError("Le ZIP doit contenir exactement un CSV dont le schéma correspond à NF3.")
            with archive.open(members[0]) as stream:
                yield stream
    else:
        opener = gzip.open if path.name.lower().endswith(".gz") else open
        with opener(path, "rb") as stream:
            yield stream


def versions() -> dict:
    import numpy
    import pandas
    import sklearn
    import pyarrow
    return {"python": platform.python_version(), "numpy": numpy.__version__, "pandas": pandas.__version__,
            "scikit-learn": sklearn.__version__, "pyarrow": pyarrow.__version__}


def load_prepared(path: Path):
    import pandas as pd
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    frames = {s: pd.read_parquet(path / f"{s}.parquet") for s in ("train", "validation", "test")}
    features = manifest["features"]
    if not features or any(not set(features).issubset(df.columns) for df in frames.values()):
        raise ValueError("Contrat de caractéristiques incompatible avec les partitions.")
    for s, df in frames.items():
        if df.empty:
            raise ValueError(f"Partition vide: {s}")
        if (df["split"] != s).any():
            raise ValueError(f"Nom de partition incohérent: {s}")
    groups = {s: set(df.group_id.tolist()) for s, df in frames.items()}
    if any(groups[a] & groups[b] for a, b in [("train", "validation"), ("train", "test"), ("validation", "test")]):
        raise ValueError("Fuite de groupes entre partitions.")
    return manifest, features, frames


def sample_train(df, cap: int, seed: int, label: str = "family"):
    """Reduce only train, preserving at least one row per represented family."""
    import pandas as pd
    if cap < 0:
        raise ValueError("Le plafond doit être positif ou nul.")
    if cap == 0 or len(df) <= cap:
        return df.copy()
    counts = df[label].value_counts()
    if cap < len(counts):
        raise ValueError("Plafond inférieur au nombre de classes.")
    shares = (counts / len(df) * cap).astype(int).clip(lower=1)
    while shares.sum() > cap:
        key = (shares - 1).idxmax()
        shares.loc[key] -= 1
    remainder = cap - shares.sum()
    for key in (counts - shares).sort_values(ascending=False).index:
        add = min(int(counts[key] - shares[key]), int(remainder))
        shares.loc[key] += add
        remainder -= add
        if not remainder:
            break
    return pd.concat([group.sample(n=int(shares[key]), random_state=seed)
                      for key, group in df.groupby(label)], ignore_index=True).sample(frac=1, random_state=seed).reset_index(drop=True)
