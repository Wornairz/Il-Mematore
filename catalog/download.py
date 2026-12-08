"""Scarica i template dei meme da tre fonti aperte e li unisce in un catalogo grezzo.

Fonti:
  - memefact-templates (Hugging Face, Apache-2.0): ~658 template con descrizioni.
  - memegen (GitHub, MIT): ~209 template con la posizione di ogni box di testo.
  - Imgflip get_memes (API gratuita): i 100 template più usati del mese.

Uso:
    python -m catalog.download            # scarica tutto in ./data
    python -m catalog.download --only memegen
    python -m catalog.download --data-dir /altro/percorso

Lo script è idempotente: i file già scaricati vengono saltati.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from urllib.parse import urlparse

import requests
import yaml

USER_AGENT = "IlMematore/0.1 (personal meme bot; template catalog builder)"
MEMEFACT_REPO = "sergiogpinto/memefact-templates"
MEMEGEN_TARBALL = "https://codeload.github.com/jacebrowning/memegen/tar.gz/refs/heads/main"
IMGFLIP_API = "https://api.imgflip.com/get_memes"
IMAGE_MATCH = 8  # distanza massima tra hash percettivi per dire "stessa immagine"
IMAGE_CONFIRM = 20  # distanza massima per confermare un abbinamento trovato per nome
IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".gif", ".webp")

session = requests.Session()
session.headers["User-Agent"] = USER_AGENT


def log(msg: str) -> None:
    print(msg, flush=True)


def get(url: str, retries: int = 3, **kwargs) -> requests.Response:
    for attempt in range(1, retries + 1):
        try:
            resp = session.get(url, timeout=60, **kwargs)
            if resp.status_code == 429 or resp.status_code >= 500:
                raise requests.HTTPError(f"HTTP {resp.status_code}", response=resp)
            resp.raise_for_status()
            return resp
        except requests.RequestException:
            if attempt == retries:
                raise
            time.sleep(2**attempt)
    raise AssertionError("unreachable")


def norm(name: str) -> str:
    """Chiave per abbinare lo stesso template tra fonti diverse."""
    return re.sub(r"[^a-z0-9]", "", name.lower())


# --------------------------------------------------------------------------- memefact


def download_memefact(raw_dir: Path) -> list[dict]:
    from huggingface_hub import snapshot_download

    target = raw_dir / "memefact"
    log(f"[memefact] scarico il dataset {MEMEFACT_REPO} ...")
    snapshot_download(repo_id=MEMEFACT_REPO, repo_type="dataset", local_dir=target)

    csvs = sorted(p for p in target.rglob("*.csv"))
    parquets = sorted(p for p in target.rglob("*.parquet"))
    rows: list[dict] = []
    if csvs:
        csv.field_size_limit(sys.maxsize)
        for path in csvs:
            with path.open(newline="", encoding="utf-8") as f:
                rows.extend(csv.DictReader(f))
    elif parquets:
        import pyarrow.parquet as pq  # opzionale: pip install pyarrow

        for path in parquets:
            rows.extend(pq.read_table(path).to_pylist())
    else:
        raise RuntimeError(f"[memefact] nessun CSV o Parquet trovato in {target}")

    log(f"[memefact] {len(rows)} template letti")
    return rows


# --------------------------------------------------------------------------- memegen


def _safe_member(member: tarfile.TarInfo) -> str | None:
    """Restituisce il percorso relativo dentro templates/, o None se da scartare."""
    if not (member.isfile() or member.isdir()):
        return None  # niente link simbolici o file speciali
    parts = Path(member.name).parts
    if len(parts) < 2 or parts[1] != "templates":
        return None
    rel = Path(*parts[2:]) if len(parts) > 2 else Path(".")
    if rel.is_absolute() or ".." in rel.parts:
        return None
    return str(rel)


def download_memegen(raw_dir: Path) -> list[dict]:
    target = raw_dir / "memegen" / "templates"
    if not target.exists():
        log("[memegen] scarico l'archivio da GitHub ...")
        data = get(MEMEGEN_TARBALL).content
        target.mkdir(parents=True, exist_ok=True)
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            for member in tar.getmembers():
                rel = _safe_member(member)
                if rel is None:
                    continue
                dest = target / rel
                if member.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                src = tar.extractfile(member)
                if src is not None:
                    dest.write_bytes(src.read())
    else:
        log("[memegen] già scaricato, salto il download")

    templates = []
    for cfg in sorted(target.glob("*/config.yml")):
        tid = cfg.parent.name
        if tid.startswith("_"):
            continue  # template interni di test/errore
        conf = yaml.safe_load(cfg.read_text(encoding="utf-8")) or {}
        default = next(
            (p for p in sorted(cfg.parent.glob("default.*")) if p.suffix.lower() in IMAGE_EXTS),
            None,
        )
        styles = sorted(
            p.name
            for p in cfg.parent.iterdir()
            if p.suffix.lower() in IMAGE_EXTS and not p.stem.startswith("default")
        )
        templates.append(
            {
                "id": tid,
                "name": conf.get("name") or tid,
                "source": conf.get("source") or None,
                "keywords": [str(k) for k in conf.get("keywords") or []],
                "text": conf.get("text") or [],
                "example": conf.get("example") or [],
                "overlay": conf.get("overlay") or [],
                "image": str(default) if default else None,
                "styles": styles,
            }
        )
    log(f"[memegen] {len(templates)} template letti")
    return templates


# --------------------------------------------------------------------------- imgflip


def download_imgflip(raw_dir: Path) -> list[dict]:
    target = raw_dir / "imgflip"
    target.mkdir(parents=True, exist_ok=True)
    memes: list[dict] = []
    for kind in ("image", "gif"):
        log(f"[imgflip] get_memes type={kind} ...")
        payload = get(IMGFLIP_API, params={"type": kind}).json()
        if not payload.get("success"):
            log(f"[imgflip] risposta non valida per type={kind}: {payload}")
            continue
        (target / f"get_memes_{kind}.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        for m in payload["data"]["memes"]:
            m["type"] = kind
            memes.append(m)
    log(f"[imgflip] {len(memes)} template letti")
    return memes


# --------------------------------------------------------------------------- immagini


def download_images(jobs: dict[str, str], images_dir: Path, workers: int = 4) -> dict[str, str]:
    """jobs: {imgflip_id: url}. Restituisce {imgflip_id: percorso locale}."""
    images_dir.mkdir(parents=True, exist_ok=True)
    done: dict[str, str] = {}
    todo: list[tuple[str, str, Path]] = []
    for tid, url in jobs.items():
        ext = Path(urlparse(url).path).suffix.lower() or ".jpg"
        dest = images_dir / f"{tid}{ext}"
        if dest.exists() and dest.stat().st_size > 0:
            done[tid] = str(dest)
        else:
            todo.append((tid, url, dest))

    log(f"[immagini] {len(done)} già presenti, {len(todo)} da scaricare")

    def fetch(tid: str, url: str, dest: Path) -> tuple[str, str]:
        resp = get(url)
        dest.write_bytes(resp.content)
        time.sleep(0.2)  # gentile con il server
        return tid, str(dest)

    failed = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fetch, *job): job for job in todo}
        for i, fut in enumerate(as_completed(futures), 1):
            tid, url, _ = futures[fut]
            try:
                done[tid] = fut.result()[1]
            except Exception as exc:  # noqa: BLE001
                failed += 1
                log(f"[immagini] errore {tid} {url}: {exc}")
            if i % 50 == 0:
                log(f"[immagini] {i}/{len(todo)}")
    if failed:
        log(f"[immagini] {failed} download falliti (rilancia lo script per riprovare)")
    return done


# --------------------------------------------------------------------------- unione


def merge(memefact: list[dict], memegen: list[dict], imgflip: list[dict], images: dict[str, str]) -> list[dict]:
    """Unisce le fonti in una lista di template, abbinandoli per ID Imgflip e per nome."""
    catalog: dict[str, dict] = {}
    by_name: dict[str, str] = {}

    def entry_for(key: str, name: str) -> dict:
        if key not in catalog:
            catalog[key] = {"key": key, "name": name, "sources": [], "aliases": []}
        e = catalog[key]
        nk = norm(name)
        if nk and nk not in by_name:
            by_name[nk] = key
        return e

    for row in memefact:
        tid = str(row.get("template_id") or "").strip()
        if not tid:
            continue
        e = entry_for(f"imgflip:{tid}", row.get("template_title") or tid)
        e["imgflip_id"] = tid
        e["box_count"] = int(row["box_count"]) if str(row.get("box_count") or "").isdigit() else None
        e["image_url"] = row.get("template_url")
        e["memefact"] = {
            k: row.get(k)
            for k in ("about", "description", "captions", "caption_style_explanation", "total_views", "total_upvotes")
        }
        e["sources"].append("memefact")

    for m in imgflip:
        tid = str(m["id"])
        e = entry_for(f"imgflip:{tid}", m["name"])
        e["imgflip_id"] = tid
        e.setdefault("box_count", m.get("box_count"))
        e.setdefault("image_url", m.get("url"))
        e["imgflip"] = {k: m.get(k) for k in ("width", "height", "box_count", "captions", "type")}
        if "imgflip" not in e["sources"]:
            e["sources"].append("imgflip")

    # Abbinamento memegen -> template Imgflip, dal metodo più sicuro al meno sicuro.
    imgflip_keys = [k for k in catalog if k.startswith("imgflip:")]
    hashes = _image_hashes({k: images[catalog[k]["imgflip_id"]] for k in imgflip_keys if catalog[k]["imgflip_id"] in images})
    taken: set[str] = set()
    matches: list[dict] = []

    def nearest(h) -> tuple[str | None, int | None]:
        if h is None:
            return None, None
        best = min((k for k in hashes if k not in taken), key=lambda k: h - hashes[k], default=None)
        return (best, int(h - hashes[best])) if best else (None, None)

    manual_path = Path(__file__).with_name("manual_matches.yml")
    manual = yaml.safe_load(manual_path.read_text(encoding="utf-8")) if manual_path.exists() else {}
    manual = manual or {}
    # Gli ID fissati a mano non devono finire a un altro template per via automatica.
    reserved = {f"imgflip:{v}" for v in manual.values() if v}
    taken |= reserved

    def find_match(t: dict) -> tuple[str | None, str, int | None]:
        if t["id"] in manual:
            key = f"imgflip:{manual[t['id']]}" if manual[t["id"]] else None
            if key and key not in catalog:
                log(f"[unione] manual_matches: {t['id']} -> {key} non esiste tra i template scaricati")
                key = None
            return key, "a mano", None
        h = _image_hashes({"x": t["image"]}).get("x") if t["image"] and hashes else None
        candidates = [t["name"], t["id"], *t["keywords"]]
        for c in candidates:
            key = by_name.get(norm(c))
            if key and key.startswith("imgflip:") and key not in taken:
                d = int(h - hashes[key]) if h is not None and key in hashes else None
                return key, "nome", d
        best, dist = nearest(h)
        if best is not None and dist <= IMAGE_MATCH:
            return best, "immagine", dist
        # Nome contenuto nell'altro (es. "Hotline Bling" in "Drake Hotline Bling"): accettato solo
        # se anche le immagini si somigliano, perché parole chiave generiche come "Star Wars"
        # o "Family Guy" agganciano template sbagliati.
        for c in candidates:
            nc = norm(c)
            if len(nc) < 8:
                continue
            for k in imgflip_keys:
                if k in taken or nc not in norm(catalog[k]["name"]):
                    continue
                if h is not None and k in hashes and h - hashes[k] <= IMAGE_CONFIRM:
                    return k, f"nome contenuto ({c})", int(h - hashes[k])
        return None, "non abbinato", dist if best else None, best

    for t in memegen:
        key, method, dist, *rest = find_match(t)
        if key:
            taken.add(key)
            e = catalog[key]
            matches.append({"memegen_id": t["id"], "memegen_name": t["name"], "imgflip_key": key,
                            "imgflip_name": e["name"], "method": method, "distance": dist})
        else:
            candidate = rest[0] if rest else None
            matches.append({"memegen_id": t["id"], "memegen_name": t["name"],
                            "imgflip_key": f"(più simile: {candidate})" if candidate else "",
                            "imgflip_name": catalog[candidate]["name"] if candidate else "",
                            "method": method, "distance": dist})
            e = entry_for(f"memegen:{t['id']}", t["name"])
        e["memegen"] = t
        if t["source"] and "knowyourmeme.com" in t["source"]:
            e["kym_url"] = t["source"]
        e["aliases"] = sorted(set(e["aliases"]) | {t["name"], *t["keywords"]} - {e["name"]})
        if e.get("box_count") is None:
            e["box_count"] = len(t["text"])
        e["sources"].append("memegen")

    for e in catalog.values():
        e.setdefault("kym_url", None)
        e.setdefault("imgflip_id", None)
        e.setdefault("box_count", None)

    for e in catalog.values():
        tid = e.get("imgflip_id")
        if tid and tid in images:
            e["image"] = images[tid]
        elif e.get("memegen", {}).get("image"):
            e["image"] = e["memegen"]["image"]
        else:
            e["image"] = None
        e["has_text_boxes"] = bool(e.get("memegen", {}).get("text"))
        e["has_description"] = bool((e.get("memefact") or {}).get("about") or (e.get("memefact") or {}).get("description"))

    n = sum(1 for m in matches if m["imgflip_key"].startswith("imgflip:"))
    log(f"[unione] memegen abbinati a template Imgflip: {n}/{len(memegen)}")
    return sorted(catalog.values(), key=lambda e: e["name"].lower()), matches


def _image_hashes(paths: dict[str, str]) -> dict:
    """Hash percettivo delle immagini, per riconoscere lo stesso template tra fonti diverse."""
    try:
        import imagehash
        from PIL import Image
    except ImportError:
        return {}
    out = {}
    for key, path in paths.items():
        try:
            with Image.open(path) as img:
                out[key] = imagehash.phash(img.convert("RGB"))
        except Exception:  # noqa: BLE001
            continue
    return out


def summary(catalog: list[dict]) -> dict:
    return {
        "templates_total": len(catalog),
        "with_image": sum(1 for e in catalog if e["image"]),
        "with_text_boxes": sum(1 for e in catalog if e["has_text_boxes"]),
        "with_description": sum(1 for e in catalog if e["has_description"]),
        "with_boxes_and_description": sum(1 for e in catalog if e["has_text_boxes"] and e["has_description"]),
        "by_source": {
            s: sum(1 for e in catalog if s in e["sources"]) for s in ("memefact", "memegen", "imgflip")
        },
    }


# --------------------------------------------------------------------------- main


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", default="data", type=Path)
    parser.add_argument("--only", choices=("memefact", "memegen", "imgflip"), action="append")
    parser.add_argument("--no-images", action="store_true", help="non scaricare le immagini di Imgflip")
    args = parser.parse_args()

    raw = args.data_dir / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    wanted = set(args.only or ("memefact", "memegen", "imgflip"))

    memefact, memegen, imgflip = [], [], []
    errors = []
    for name, fn in (("memefact", download_memefact), ("memegen", download_memegen), ("imgflip", download_imgflip)):
        if name not in wanted:
            continue
        try:
            result = fn(raw)
        except Exception as exc:  # noqa: BLE001
            errors.append(name)
            log(f"[{name}] ERRORE: {exc}")
            continue
        if name == "memefact":
            memefact = result
        elif name == "memegen":
            memegen = result
        else:
            imgflip = result

    jobs: dict[str, str] = {}
    for row in memefact:
        if row.get("template_id") and row.get("template_url"):
            jobs[str(row["template_id"]).strip()] = row["template_url"]
    for m in imgflip:
        jobs.setdefault(str(m["id"]), m["url"])
    images = {} if args.no_images else download_images(jobs, args.data_dir / "images" / "imgflip")

    catalog, matches = merge(memefact, memegen, imgflip, images)
    review = args.data_dir / "memegen_matches.csv"
    with review.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["memegen_id", "memegen_name", "imgflip_key", "imgflip_name", "method", "distance"])
        w.writeheader()
        w.writerows(matches)
    stats = summary(catalog)
    out = args.data_dir / "catalog_raw.json"
    out.write_text(json.dumps({"summary": stats, "templates": catalog}, indent=2, ensure_ascii=False), encoding="utf-8")

    log("\n=== Riepilogo ===")
    log(json.dumps(stats, indent=2))
    log(f"Catalogo scritto in {out}")
    log(f"Abbinamenti memegen da controllare in {review}")
    if errors:
        log(f"Fonti con errori: {', '.join(errors)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
