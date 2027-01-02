"""Repository hygiene: the project is public — no credential may ever be versioned."""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {"__pycache__", ".pytest_cache", "hail-data", "modules", "backups", ".git"}
TEXT_SUFFIXES = {".py", ".md", ".html", ".yml", ".yaml", ".toml", ".txt", ".sh", ".service", "json", ".cfg", ".ini",
                 ".example", "Dockerfile"}
SECRET_PATTERNS = {
    "32-hex API key assigned to a variable": re.compile(r"(?i)(api[_-]?key|apikey)\w*\s*[=:]\s*['\"]?[0-9a-f]{32}\b"),
    "Neon/PostgreSQL password in a connection string": re.compile(
        r"(?i)postgres(?:ql)?(?:\+\w+)?://[^:/@\s]+:(?!(?:user|password|change_me|\*+|\$\{[A-Z_]+\})[^@\s]*@)[^@\s]+@"),
    "Neon password token": re.compile(r"\bnpg_[A-Za-z0-9]{10,}\b"),
    "Zhipu/z.ai style API key": re.compile(r"\b[0-9a-f]{32}\.[A-Za-z0-9]{12,}\b"),
}


def _files():
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file() or any(part in SKIP_DIRS for part in p.relative_to(ROOT).parts):
            continue
        if p.name == ".env" or (p.name.startswith(".env.") and p.name != ".env.example"):
            continue
        if p.suffix in TEXT_SUFFIXES or p.name in ("Dockerfile", ".env.example", ".gitignore"):
            yield p


def test_gitignore_protects_every_env_file():
    rules = (ROOT / ".gitignore").read_text().splitlines()
    assert ".env" in rules and ".env.*" in rules and "!.env.example" in rules


def test_secrets_file_exists_only_when_ignored_and_is_never_scanned_into_the_tree():
    # The real secrets file may exist locally; it must never be referenced by code or docs.
    for p in _files():
        text = p.read_text(errors="replace")
        for label, pattern in SECRET_PATTERNS.items():
            assert not pattern.search(text), f"{label} found in {p.relative_to(ROOT)}"


def test_render_blueprint_has_no_secret_values():
    yaml_text = (ROOT / "render.yaml").read_text()
    for key in ("HAIL_DATABASE_URL", "HAIL_ADMIN_PASSWORD", "FRED_API_KEY", "TWELVEDATA_API_KEY", "GLM_API_KEY"):
        block = re.search(rf"- key: {key}\n((?:\s+.+\n)+)", yaml_text)
        assert block, f"{key} missing from render.yaml"
        assert "value:" not in block.group(1), f"{key} must not carry a value in render.yaml"
    assert re.search(r"- key: HAIL_SECRET_KEY\n\s+generateValue: true", yaml_text)
    assert "0.0.0.0" in yaml_text and "/api/health" in yaml_text
