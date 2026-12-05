"""S3-совместимые хранилища (Cloudflare R2, Backblaze B2, Wasabi, AWS S3, MinIO и др.). Без сторонних пакетов."""
import datetime
import hashlib
import hmac
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from .base import Field, HostingError, Provider, http_request, list_images, normalize_url
from ..i18n import t


def _hmac(key, message):
    return hmac.new(key, message.encode("utf-8"), hashlib.sha256).digest()


def signing_key(secret, datestamp, region, service="s3"):
    key = _hmac(("AWS4" + secret).encode("utf-8"), datestamp)
    key = _hmac(key, region)
    key = _hmac(key, service)
    return _hmac(key, "aws4_request")


def authorization(method, canonical_uri, query, headers, payload_hash, access, secret, region, amz_date):
    """Подпись запроса AWS Signature V4. headers — заголовки в нижнем регистре (host, x-amz-date и т.д.)."""
    datestamp = amz_date[:8]
    names = sorted(headers)
    canonical_headers = "".join(f"{name}:{headers[name].strip()}\n" for name in names)
    signed_headers = ";".join(names)
    canonical_request = "\n".join([method, canonical_uri, query, canonical_headers, signed_headers, payload_hash])
    scope = f"{datestamp}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope,
                         hashlib.sha256(canonical_request.encode("utf-8")).hexdigest()])
    signature = hmac.new(signing_key(secret, datestamp, region), to_sign.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"AWS4-HMAC-SHA256 Credential={access}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"


class S3(Provider):
    key = "s3"
    fields = [Field("endpoint", "text", ""), Field("region", "text", "auto"), Field("bucket", "text", ""),
              Field("path", "text", "pins"), Field("access_key", "text", ""),
              Field("secret_key", "password", ""), Field("public_url", "text", "")]

    def _prefix(self, cfg):
        return cfg.get("path", "").strip().strip("/")

    def base_url(self, cfg):
        url = normalize_url(cfg.get("public_url", ""))
        prefix = self._prefix(cfg)
        return url + (prefix + "/" if prefix else "")

    def _check(self, cfg):
        absent = self.missing(cfg, optional=("path",))
        if absent:
            raise HostingError(t("host.err.fill_fields", fields=", ".join(t(f"host.s3.{k}") for k in absent)))
        if not cfg["endpoint"].strip().startswith(("http://", "https://")):
            raise HostingError(t("host.s3.err.endpoint"))

    def _request(self, cfg, method, key, body=b"", content_type=None):
        parts = urllib.parse.urlparse(cfg["endpoint"].strip())
        host = parts.netloc
        path = "/" + cfg["bucket"].strip() + "/" + key
        canonical_uri = urllib.parse.quote(path, safe="/-_.~")
        payload_hash = hashlib.sha256(body).hexdigest()
        amz_date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        signed = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
        auth = authorization(method, canonical_uri, "", signed, payload_hash,
                             cfg["access_key"].strip(), cfg["secret_key"].strip(),
                             cfg.get("region", "").strip() or "auto", amz_date)
        headers = {"x-amz-content-sha256": payload_hash, "x-amz-date": amz_date, "Authorization": auth}
        if content_type:
            headers["Content-Type"] = content_type
        code, text = http_request(method, f"{parts.scheme}://{host}{canonical_uri}", headers, body or None)
        if code >= 300:
            if code in (401, 403):
                raise HostingError(t("host.s3.err.denied", code=code))
            if code == 404:
                raise HostingError(t("host.s3.err.notfound"))
            raise HostingError(t("host.s3.err.other", code=code, message=text[:200].decode("utf-8", "replace")))
        return code

    def test(self, cfg):
        self._check(cfg)
        key = (self._prefix(cfg) + "/" if self._prefix(cfg) else "") + ".pp_test.txt"
        self._request(cfg, "PUT", key, b"ok", "text/plain")
        self._request(cfg, "DELETE", key)

    def upload(self, cfg, folder, progress=None):
        self._check(cfg)
        files = list_images(folder)
        prefix = self._prefix(cfg)
        done = [0]
        lock = threading.Lock()

        def put(path):
            key = (prefix + "/" if prefix else "") + path.name
            content_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
            self._request(cfg, "PUT", key, path.read_bytes(), content_type)
            with lock:
                done[0] += 1
                if progress:
                    progress(done[0], len(files))

        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(put, files))
        return {"count": len(files), "warnings": []}

    def delete(self, cfg, names):
        self._check(cfg)
        prefix = self._prefix(cfg)
        for name in names:
            self._request(cfg, "DELETE", (prefix + "/" if prefix else "") + name)
        return {"deleted": len(names), "missing": 0}
