"""Resolve a checkout using a credential-free canonical repository identifier."""

import re
import subprocess
from urllib.parse import urlsplit

from .store import identifier


def canonical(remote):
    if "://" not in remote:
        remote = re.sub(r"^(?:[^/@:]+@)?([\w.-]+):", r"https://\1/", remote)
    parts = urlsplit(remote)
    if parts.scheme not in ("https", "http", "ssh", "git") or not parts.hostname:
        raise ValueError("Use a Git remote or explicit project")
    path = parts.path.strip("/").removesuffix(".git")
    owner, slash, repo = path.rpartition("/")
    if (
        not slash
        or not owner
        or not repo
        or any(p in ("", ".", "..") for p in path.split("/"))
    ):
        raise ValueError("Expected owner/repository")
    if parts.hostname == "github.com":
        owner, repo = owner.lower(), repo.lower()
    return identifier(f"coding-agent::{parts.hostname}::{owner}::{repo}")


def git(*args):
    return subprocess.run(
        ["git", *args], capture_output=True, check=True, text=True, timeout=5
    ).stdout.strip()


def local_project(explicit=None):
    if explicit:
        return identifier(explicit)
    try:
        return canonical(git("remote", "get-url", "origin"))
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        raise ValueError(
            "Set --project to the existing project ID for this checkout"
        ) from exc
