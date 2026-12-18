"""Download c1d1t1.com from the Wayback Machine as of a given time.
pip install curl_cffi beautifulsoup4
Safe to stop and rerun: files already downloaded are skipped.
Yeah, its horrid to attempt, and even when you do, most of it is borked. look at e-cuerpos lol
"""
import hashlib
import os
import posixpath
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, unquote, urldefrag, urljoin, urlsplit

from bs4 import BeautifulSoup
from curl_cffi import requests

DOMAIN = "c1d1t1.com"
CUTOFF = "20080801204028"
DELAY = 5            # seconds between requests
RAW = Path("raw")    # untouched downloads
SITE = Path("site")  # copy with links fixed for offline viewing

session = requests.Session(impersonate="chrome")


def get(url, **kwargs):
    for attempt in range(1, 6):
        time.sleep(DELAY)
        try:
            r = session.get(url, timeout=120, **kwargs)
        except requests.exceptions.RequestException as e:
            print(f"   connection problem: {e}")
            time.sleep(60 * attempt)
            continue
        if r.status_code == 429 or r.status_code >= 500:
            retry = r.headers.get("Retry-After", "")
            wait = int(retry) if retry.isdigit() else 300 * attempt
            print(f"   HTTP {r.status_code}, waiting {wait}s")
            time.sleep(wait)
            continue
        return r
    sys.exit("Still failing after 5 tries. Run again later; progress is saved.")


def key(url):
    """Treat http/https, www and :80 variants as the same page."""
    p = urlsplit(url.replace("&amp;", "&"))
    host = (p.hostname or "").removeprefix("www.")
    query = f"?{p.query}" if p.query else ""
    return f"{host}{p.path or '/'}{query}"


def local_name(k, mime):
    p = urlsplit("http://" + k)
    path = unquote(p.path).lstrip("/")
    if not path or path.endswith("/"):
        path += "index.html"
    parts = [re.sub(r'[<>:"\\|?*]', "_", x) for x in path.split("/") if x not in ("", ".", "..")]
    stem, ext = os.path.splitext("/".join(parts))
    if p.query:
        stem += "_" + re.sub(r"[^A-Za-z0-9=-]", "_", p.query)[:60]
    if mime == "text/html" and ext.lower() not in (".html", ".htm"):
        stem, ext = stem + ext.replace(".", "_"), ".html"
    host = p.hostname
    prefix = "" if host == DOMAIN else f"_{host}/"
    return prefix + stem + ext


def snapshot_list():
    r = get("https://web.archive.org/cdx/search/cdx"
            f"?url={DOMAIN}&matchType=domain&to={CUTOFF}"
            "&filter=statuscode:200&output=json&fl=timestamp,original,mimetype")
    if r.status_code != 200:
        sys.exit(f"CDX error {r.status_code}\n{r.url}\n{r.text[:1000]}")
    latest = {}
    for ts, original, mime in sorted(r.json()[1:]):
        latest[key(original)] = (ts, original, mime)
    return latest


def main():
    snaps = snapshot_list()
    names, used = {}, set()
    for k, (_, _, mime) in sorted(snaps.items()):
        name = local_name(k, mime)
        if name.lower() in used:  # Windows ignores case
            stem, ext = os.path.splitext(name)
            name = f"{stem}_{hashlib.md5(k.encode()).hexdigest()[:6]}{ext}"
        used.add(name.lower())
        names[k] = name

    print(f"{len(snaps)} files to get")
    for i, (k, (ts, original, _)) in enumerate(sorted(snaps.items()), 1):
        dest = RAW / names[k]
        if dest.exists():
            continue
        print(f"[{i}/{len(snaps)}] {original}")
        # id_ returns the original file, without the Wayback toolbar
        r = get(f"https://web.archive.org/web/{ts}id_/{original.replace('&amp;', '&')}")
        if r.status_code != 200:
            print(f"   skipped, HTTP {r.status_code}")
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(r.content)
        tmp.replace(dest)

    fix_links(snaps, names)
    print(f"Done. Open {SITE / 'index.html'}")


def fix_links(snaps, names):
    for k, (_, original, mime) in snaps.items():
        src, dest = RAW / names[k], SITE / names[k]
        if not src.exists():
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        if mime != "text/html":
            dest.write_bytes(src.read_bytes())
            continue
        soup = BeautifulSoup(src.read_bytes(), "html.parser")
        base = original.replace("&amp;", "&")
        for tag in soup.find_all(True):
            for attr in ("href", "src", "data", "value", "background"):
                value = tag.get(attr)
                if not value or (attr == "value" and not re.search(r"\.(mov|wmv|swf|jpg)$", value, re.I)):
                    continue
                url, frag = urldefrag(urljoin(base, value.strip()))
                target = names.get(key(url)) if url.startswith("http") else None
                if target:
                    rel = posixpath.relpath(target, posixpath.dirname(names[k]) or ".")
                    tag[attr] = quote(rel) + (f"#{frag}" if frag else "")
        dest.write_bytes(soup.encode())


if __name__ == "__main__":
    main()
