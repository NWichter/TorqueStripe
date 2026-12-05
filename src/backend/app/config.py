import os
from pathlib import Path

_here = Path(__file__).resolve().parents
REPO_ROOT = _here[3] if len(_here) > 3 else Path("/app")

DEFAULT_BASE_URL = "https://gateway.keera.ch/api/v1"
DEFAULT_MODEL = "apertus-v1-5-70b"


def llm_config() -> tuple[str, str, str]:
    return (
        os.getenv("LLM_BASE_URL") or DEFAULT_BASE_URL,
        os.getenv("LLM_NAME") or DEFAULT_MODEL,
        os.getenv("LLM_API_KEY", ""),
    )


def docs_dir() -> Path:
    if os.getenv("SFS_DOCS_DIR"):
        return Path(os.environ["SFS_DOCS_DIR"])
    base = REPO_ROOT / "data" / "sfs-docs"
    sub = base / "SFS_HackApertus_Basel_2026"
    return sub if sub.is_dir() else base


def index_dir() -> Path:
    return Path(os.getenv("SFS_INDEX_DIR") or REPO_ROOT / "data" / "index")


def upload_dir() -> Path:
    return Path(os.getenv("SFS_UPLOAD_DIR") or REPO_ROOT / "data" / "uploads")


def doc_roots() -> list[tuple[Path, str]]:
    """Document roots as (directory, source); the bundled one is optional."""
    roots = []
    d = docs_dir()
    if d.is_dir():
        roots.append((d, "bundled"))
    roots.append((upload_dir(), "uploaded"))
    return roots


def admin_token() -> str:
    return os.getenv("ADMIN_TOKEN", "")
