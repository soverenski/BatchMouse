"""FTP / FTPS: загрузка на обычный веб-хостинг."""
import ftplib

from .base import Field, HostingError, Provider, list_images, normalize_url
from ..i18n import t


class FTP(Provider):
    key = "ftp"
    fields = [Field("host", "text", ""), Field("port", "text", "21"), Field("username", "text", ""),
              Field("password", "password", ""), Field("remote_dir", "text", "/"),
              Field("tls", "bool", "1"), Field("public_url", "text", "")]

    def base_url(self, cfg):
        return normalize_url(cfg.get("public_url", ""))

    def _connect(self, cfg):
        absent = self.missing(cfg, optional=("remote_dir", "port"))
        if absent:
            raise HostingError(t("host.err.fill_fields", fields=", ".join(t(f"host.ftp.{k}") for k in absent)))
        try:
            port = int(str(cfg.get("port", "21")).strip() or 21)
            use_tls = str(cfg.get("tls", "0")) == "1"
            ftp = ftplib.FTP_TLS() if use_tls else ftplib.FTP()
            ftp.connect(cfg["host"].strip(), port, timeout=30)
            ftp.login(cfg["username"].strip(), cfg["password"])
            if use_tls:
                ftp.prot_p()
            directory = (cfg.get("remote_dir") or "/").strip() or "/"
            try:
                ftp.cwd(directory)
            except ftplib.error_perm:
                ftp.mkd(directory)
                ftp.cwd(directory)
            return ftp
        except ftplib.error_perm as exc:
            raise HostingError(t("host.ftp.err.denied", error=exc))
        except (OSError, ftplib.Error, ValueError) as exc:
            raise HostingError(t("host.err.network", error=exc))

    def test(self, cfg):
        ftp = self._connect(cfg)
        ftp.quit()

    def upload(self, cfg, folder, progress=None):
        files = list_images(folder)
        ftp = self._connect(cfg)
        try:
            for index, path in enumerate(files, start=1):
                with path.open("rb") as stream:
                    ftp.storbinary(f"STOR {path.name}", stream)
                if progress:
                    progress(index, len(files))
        except (OSError, ftplib.Error) as exc:
            raise HostingError(t("host.err.network", error=exc))
        finally:
            try:
                ftp.quit()
            except Exception:
                pass
        return {"count": len(files), "warnings": []}

    def delete(self, cfg, names):
        ftp = self._connect(cfg)
        deleted = 0
        try:
            for name in names:
                try:
                    ftp.delete(name)
                    deleted += 1
                except ftplib.error_perm:
                    pass                     # файла уже нет
        finally:
            try:
                ftp.quit()
            except Exception:
                pass
        return {"deleted": deleted, "missing": len(names) - deleted}
