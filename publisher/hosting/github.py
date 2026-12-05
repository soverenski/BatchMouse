"""GitHub Pages: картинки загружаются в репозиторий одним коммитом через REST API."""
import base64
import json

from .base import Field, HostingError, Provider, http_request, list_images
from ..i18n import t

API = "https://api.github.com"


def pages_base_url(repo, repo_dir):
    owner, _, name = repo.partition("/")
    host = f"https://{owner.lower()}.github.io/"
    if name.lower() != f"{owner.lower()}.github.io":
        host += f"{name}/"
    repo_dir = (repo_dir or "").strip("/")
    return host + (repo_dir + "/" if repo_dir else "")


def validate_repo(repo):
    parts = (repo or "").strip().split("/")
    if len(parts) != 2 or not all(parts):
        raise HostingError(t("host.github.err.repo"))
    return f"{parts[0]}/{parts[1]}"


def _friendly(code, message):
    if code == 401:
        return t("host.github.err.401")
    if code in (403, 404):
        return t("host.github.err.403", code=code)
    if code == 409:
        return t("host.github.err.409")
    return t("host.github.err.other", code=code, message=message)


def _api(method, path, token, payload=None):
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "batchmouse",
        "Content-Type": "application/json",
    }
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    code, body = http_request(method, API + path, headers, data, timeout=180)
    if code >= 400:
        try:
            message = json.loads(body.decode("utf-8", "replace")).get("message", "")
        except Exception:
            message = ""
        raise HostingError(_friendly(code, message))
    return json.loads(body) if body else {}


class GitHub(Provider):
    key = "github"
    fields = [Field("repo", "text", ""), Field("branch", "text", "main"),
              Field("path", "text", "images"), Field("token", "password", "")]

    def base_url(self, cfg):
        repo = validate_repo(cfg.get("repo", ""))
        return pages_base_url(repo, cfg.get("path", ""))

    def test(self, cfg):
        repo = validate_repo(cfg.get("repo", ""))
        if not cfg.get("token", "").strip():
            raise HostingError(t("host.github.err.token"))
        info = _api("GET", f"/repos/{repo}", cfg["token"].strip())
        if info.get("private"):
            raise HostingError(t("host.github.warn.private"))

    def upload(self, cfg, folder, progress=None):
        repo = validate_repo(cfg.get("repo", ""))
        token = cfg.get("token", "").strip()
        if not token:
            raise HostingError(t("host.github.err.token"))
        branch = cfg.get("branch", "").strip() or "main"
        repo_dir = cfg.get("path", "").strip().strip("/")
        files = list_images(folder)

        warnings = []
        info = _api("GET", f"/repos/{repo}", token)
        if info.get("private"):
            warnings.append(t("host.github.warn.private"))
        if info.get("size", 0) > 800_000:
            warnings.append(t("host.github.warn.size"))

        ref = _api("GET", f"/repos/{repo}/git/ref/heads/{branch}", token)
        parent_sha = ref["object"]["sha"]
        base_tree = _api("GET", f"/repos/{repo}/git/commits/{parent_sha}", token)["tree"]["sha"]

        entries = []
        for index, path in enumerate(files, start=1):
            if progress:
                progress(index, len(files))
            blob = _api("POST", f"/repos/{repo}/git/blobs", token, {
                "content": base64.b64encode(path.read_bytes()).decode("ascii"), "encoding": "base64"})
            target = f"{repo_dir}/{path.name}" if repo_dir else path.name
            entries.append({"path": target, "mode": "100644", "type": "blob", "sha": blob["sha"]})

        tree = _api("POST", f"/repos/{repo}/git/trees", token, {"base_tree": base_tree, "tree": entries})
        commit = _api("POST", f"/repos/{repo}/git/commits", token, {
            "message": f"Add images ({len(files)})", "tree": tree["sha"], "parents": [parent_sha]})
        _api("PATCH", f"/repos/{repo}/git/refs/heads/{branch}", token, {"sha": commit["sha"]})
        return {"count": len(files), "warnings": warnings}

    def delete(self, cfg, names):
        repo = validate_repo(cfg.get("repo", ""))
        token = cfg.get("token", "").strip()
        if not token:
            raise HostingError(t("host.github.err.token"))
        branch = cfg.get("branch", "").strip() or "main"
        repo_dir = cfg.get("path", "").strip().strip("/")

        ref = _api("GET", f"/repos/{repo}/git/ref/heads/{branch}", token)
        parent_sha = ref["object"]["sha"]
        base_tree = _api("GET", f"/repos/{repo}/git/commits/{parent_sha}", token)["tree"]["sha"]
        listing = _api("GET", f"/repos/{repo}/git/trees/{base_tree}?recursive=1", token)
        targets = [f"{repo_dir}/{n}" if repo_dir else n for n in names]
        if listing.get("truncated"):
            present = targets
        else:
            existing = {x["path"] for x in listing.get("tree", []) if x.get("type") == "blob"}
            present = [x for x in targets if x in existing]
        if not present:
            return {"deleted": 0, "missing": len(targets)}
        tree = _api("POST", f"/repos/{repo}/git/trees", token, {
            "base_tree": base_tree,
            "tree": [{"path": x, "mode": "100644", "type": "blob", "sha": None} for x in present]})
        commit = _api("POST", f"/repos/{repo}/git/commits", token, {
            "message": f"Remove images ({len(present)})", "tree": tree["sha"], "parents": [parent_sha]})
        _api("PATCH", f"/repos/{repo}/git/refs/heads/{branch}", token, {"sha": commit["sha"]})
        return {"deleted": len(present), "missing": len(targets) - len(present)}
