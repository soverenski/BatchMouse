"""WebDAV (Nextcloud, ownCloud, Яндекс Диск по WebDAV, свой сервер): загрузка PUT-запросами."""
import base64
import urllib.parse

from .base import Field, HostingError, Provider, http_request, list_images, normalize_url
from ..i18n import t


class WebDAV(Provider):
    key = "webdav"
    fields = [Field("url", "text", ""), Field("username", "text", ""),
              Field("password", "password", ""), Field("public_url", "text", "")]

    def base_url(self, cfg):
        return normalize_url(cfg.get("public_url", ""))

    def _headers(self, cfg):
        raw = f"{cfg.get('username', '')}:{cfg.get('password', '')}".encode("utf-8")
        return {"Authorization": "Basic " + base64.b64encode(raw).decode("ascii")}

    def _target(self, cfg, name=""):
        return normalize_url(cfg["url"]) + urllib.parse.quote(name)

    def _check(self, cfg):
        absent = self.missing(cfg)
        if absent:
            raise HostingError(t("host.err.fill_fields", fields=", ".join(t(f"host.webdav.{k}") for k in absent)))

    def _raise(self, code):
        if code in (401, 403):
            raise HostingError(t("host.webdav.err.denied", code=code))
        raise HostingError(t("host.webdav.err.other", code=code))

    def test(self, cfg):
        self._check(cfg)
        code, _ = http_request("PUT", self._target(cfg, ".pp_test.txt"), self._headers(cfg), b"ok")
        if code >= 300:
            self._raise(code)
        http_request("DELETE", self._target(cfg, ".pp_test.txt"), self._headers(cfg))

    def upload(self, cfg, folder, progress=None):
        self._check(cfg)
        files = list_images(folder)
        http_request("MKCOL", self._target(cfg), self._headers(cfg))     # папка может уже существовать — это нормально
        for index, path in enumerate(files, start=1):
            headers = {**self._headers(cfg), "Content-Type": "image/jpeg"}
            code, _ = http_request("PUT", self._target(cfg, path.name), headers, path.read_bytes())
            if code >= 300:
                self._raise(code)
            if progress:
                progress(index, len(files))
        return {"count": len(files), "warnings": []}

    def delete(self, cfg, names):
        self._check(cfg)
        deleted = 0
        for name in names:
            code, _ = http_request("DELETE", self._target(cfg, name), self._headers(cfg))
            if code < 300:
                deleted += 1
            elif code not in (404, 410):
                self._raise(code)
        return {"deleted": deleted, "missing": len(names) - deleted}
