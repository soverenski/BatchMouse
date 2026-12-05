"""Вручную: программа готовит папку с картинками, вы загружаете её на любой хостинг сами."""
from .base import Field, HostingError, Provider, normalize_url
from ..i18n import t


class Manual(Provider):
    key = "manual"
    can_upload = False
    fields = [Field("public_url", "text", "")]

    def base_url(self, cfg):
        return normalize_url(cfg.get("public_url", ""))

    def upload(self, cfg, folder, progress=None):
        raise HostingError(t("host.err.manual_upload"))

    def delete(self, cfg, names):
        raise HostingError(t("host.err.manual_delete"))

    def test(self, cfg):
        if not self.base_url(cfg).startswith(("http://", "https://")):
            raise HostingError(t("host.err.url_invalid"))
