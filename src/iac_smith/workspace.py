import subprocess
from pathlib import Path


def _run_git(repo_path: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", *args],
        cwd=repo_path,
        check=True,
        capture_output=True,
        text=True,
    )


def _safe_path(repo_path: Path, relative_path: str) -> Path:
    candidate = Path(relative_path)
    if candidate.is_absolute() or ".git" in candidate.parts or not relative_path:
        raise ValueError(f"Generated file path `{relative_path}` is not a safe repository file")
    destination = (repo_path / candidate).resolve()
    root = repo_path.resolve()
    if destination == root or root not in destination.parents:
        raise ValueError(f"Generated file path `{relative_path}` resolves outside repository")
    # A symlink can point into the repository's metadata even when its name does not.
    if ".git" in destination.relative_to(root).parts:
        raise ValueError(f"Generated file path `{relative_path}` targets git metadata")
    return destination


def apply_generated_files(repo_path: str | Path, generated_files: dict[str, str]) -> list[Path]:
    root = Path(repo_path)
    # Reject the entire batch before any generated file is written.
    destinations = [(_safe_path(root, path), content) for path, content in generated_files.items()]
    written: list[Path] = []
    for destination, content in destinations:
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(content, encoding="utf-8")
        written.append(destination)
    return written


_TF_GITIGNORE_PATTERNS = [
    ".terraform/",
    ".terragrunt-cache/",
    "*.tfplan",
    "tfplan.binary",
]


def _ensure_tf_gitignore(repo_path: Path) -> None:
    gitignore = repo_path / ".gitignore"
    if gitignore.is_symlink() or (gitignore.exists() and not gitignore.is_file()):
        raise ValueError("Refusing to update a non-regular .gitignore")
    existing = gitignore.read_text(encoding="utf-8") if gitignore.exists() else ""
    # Comments and similarly named rules do not exclude Terraform plan files.
    rules = {
        line.strip()
        for line in existing.splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    }
    missing = [p for p in _TF_GITIGNORE_PATTERNS if p not in rules]
    if not missing:
        return
    sep = "" if (not existing or existing.endswith("\n")) else "\n"
    gitignore.write_text(existing + sep + "\n".join(missing) + "\n", encoding="utf-8")


def commit_generated_files(repo_path: str | Path, message: str) -> bool:
    root = Path(repo_path)
    status = _run_git(root, ["status", "--porcelain"]).stdout.strip()
    if not status:
        return False
    _ensure_tf_gitignore(root)
    _run_git(root, ["config", "--local", "user.email", "time4116@users.noreply.github.com"])
    _run_git(root, ["config", "--local", "user.name", "time4116"])
    _run_git(root, ["add", "-A"])
    _run_git(root, ["commit", "-m", message])
    return True


def create_branch(repo_path: str | Path, branch_name: str) -> None:
    _run_git(Path(repo_path), ["switch", "-C", branch_name])


def current_head(repo_path: str | Path) -> str:
    return _run_git(Path(repo_path), ["rev-parse", "HEAD"]).stdout.strip()
