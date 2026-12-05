"""Сменные хранилища картинок. Программе нужен только публичный адрес папки с файлами."""
from .base import HostingError, check_urls, read_csv_urls
from .ftp import FTP
from .github import GitHub
from .manual import Manual
from .s3 import S3
from .webdav import WebDAV
from .. import secrets_store

PROVIDERS = {p.key: p for p in (Manual(), GitHub(), S3(), WebDAV(), FTP())}
ORDER = ["github", "s3", "webdav", "ftp", "manual"]


def load_config(db, key):
    """Настройки хранилища из базы (секреты расшифровываются)."""
    provider = PROVIDERS[key]
    stored = db.get_settings({f"host_{key}_{f.key}": f.default for f in provider.fields})
    cfg = {}
    for field in provider.fields:
        value = stored[f"host_{key}_{field.key}"]
        cfg[field.key] = secrets_store.unprotect(value) if field.kind == "password" else value
    return cfg


def save_config(db, key, cfg):
    provider = PROVIDERS[key]
    values = {}
    for field in provider.fields:
        value = str(cfg.get(field.key, ""))
        values[f"host_{key}_{field.key}"] = (
            secrets_store.protect(value, slot=f"host_{key}_{field.key}") if field.kind == "password" else value)
    db.set_settings(values)


def current_provider(db):
    key = db.get_setting("host_provider", "")
    if key not in PROVIDERS:
        # прежние версии умели только GitHub
        key = "github"
    return key


def migrate_legacy_github(db):
    """Переносит прежние настройки GitHub (gh_repo, gh_token…) в новый формат."""
    if db.get_setting("host_migrated", "") == "1":
        return
    old = db.get_settings({"gh_repo": "", "gh_branch": "main", "gh_path": "images", "gh_token": ""})
    if old["gh_repo"]:
        cfg = {"repo": old["gh_repo"], "branch": old["gh_branch"], "path": old["gh_path"],
               "token": secrets_store.unprotect(old["gh_token"])}
        save_config(db, "github", cfg)
        db.set_setting("host_provider", "github")
    db.set_setting("host_migrated", "1")
