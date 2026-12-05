"""Общие части для всех видов хранилищ картинок."""
import csv
import urllib.error
import urllib.request
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..i18n import t

Field = namedtuple("Field", "key kind default")      # kind: text | password | bool
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


class HostingError(Exception):
    pass


class Provider:
    key = ""
    fields = []
    can_upload = True

    def base_url(self, cfg):
        raise NotImplementedError

    def upload(self, cfg, folder, progress=None):
        raise NotImplementedError

    def delete(self, cfg, names):
        raise NotImplementedError

    def test(self, cfg):
        raise NotImplementedError

    def missing(self, cfg, optional=()):
        """Названия обязательных незаполненных полей."""
        return [f.key for f in self.fields
                if f.kind != "bool" and f.key not in optional and not str(cfg.get(f.key, "")).strip()]


def list_images(folder):
    files = sorted(p for p in Path(folder).iterdir() if p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES)
    if not files:
        raise HostingError(t("host.err.no_images"))
    return files


def normalize_url(url):
    url = (url or "").strip()
    return url if not url or url.endswith("/") else url + "/"


def http_request(method, url, headers=None, data=None, timeout=120):
    """Возвращает (код, тело). Сетевые сбои превращаются в HostingError, коды ошибок возвращаются как есть."""
    request = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.status, response.read()
    except urllib.error.HTTPError as exc:
        try:
            body = exc.read()
        except Exception:
            body = b""
        return exc.code, body
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise HostingError(t("host.err.network", error=exc))


def read_csv_urls(batch_dir):
    urls = []
    for csv_path in sorted(Path(batch_dir).glob("pinterest_bulk_*.csv")):
        with csv_path.open(newline="", encoding="utf-8") as stream:
            urls.extend(row["Media URL"] for row in csv.DictReader(stream) if row.get("Media URL"))
    return urls


def _check_one(url):
    for method, headers in (("HEAD", {}), ("GET", {"Range": "bytes=0-0"})):
        try:
            request = urllib.request.Request(
                url, method=method, headers={"User-Agent": "batchmouse", **headers})
            with urllib.request.urlopen(request, timeout=25) as response:
                if response.status in (200, 206):
                    return True
        except urllib.error.HTTPError as exc:
            if exc.code in (405, 501) and method == "HEAD":
                continue
            return False
        except Exception:
            return False
    return False


def check_urls(urls, progress=None):
    """(сколько_открылось, список_неоткрывшихся)."""
    ok, failed = 0, []
    with ThreadPoolExecutor(max_workers=8) as pool:
        for index, (url, good) in enumerate(zip(urls, pool.map(_check_one, urls)), start=1):
            if progress:
                progress(index, len(urls))
            if good:
                ok += 1
            else:
                failed.append(url)
    return ok, failed
