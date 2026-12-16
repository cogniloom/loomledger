"""Client-side checkout checks. Never invoke these from the remote server."""

import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def inspect_check(root, check):
    if check == "git:HEAD":
        result = subprocess.run(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode or not re.fullmatch(
            r"[a-f0-9]{40,64}", result.stdout.strip()
        ):
            raise ValueError("No checkout commit")
        return result.stdout.strip()
    kind, _, spec = check.partition(":")
    name, _, selector = spec.partition(":")
    if (
        kind not in ("file", "json", "yaml", "symbol")
        or not name
        or Path(name).is_absolute()
        or ".." in Path(name).parts
    ):
        raise ValueError("Expected relative checkout check")
    path = (root / name).resolve()
    if not path.is_relative_to(root):
        raise ValueError("Path leaves checkout")
    if not path.exists():
        return None
    if not path.is_file():
        raise ValueError("Expected regular file")
    with path.open("rb") as f:
        data = f.read(2**20 + 1)
    if len(data) > 2**20:
        raise ValueError("Evidence files limited to 1 MiB")
    if kind == "file":
        if selector:
            raise ValueError("File hashes take no selector")
        return digest(data)
    if not selector:
        raise ValueError("Missing dotted selector")
    if kind == "symbol":
        node = ast.parse(data)
        for key in selector.split("."):
            node = next(
                (
                    child
                    for child in node.body
                    if isinstance(
                        child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
                    )
                    and child.name == key
                ),
                None,
            )
            if node is None:
                return None
        return digest(ast.dump(node).encode())
    if kind == "yaml":
        try:
            import yaml
        except ImportError as exc:
            raise ValueError("YAML checks require PyYAML") from exc
        try:
            value = yaml.safe_load(data)
        except yaml.YAMLError:
            raise ValueError("Invalid YAML") from None
    else:
        value = json.loads(data)
    for key in selector.split("."):
        if isinstance(value, dict) and key in value:
            value = value[key]
        elif isinstance(value, list) and key.isdecimal() and int(key) < len(value):
            value = value[int(key)]
        else:
            return None
    if not isinstance(value, (bool, int, float, str, type(None))):
        raise ValueError("Select a scalar configuration value")
    return digest(json.dumps(value, allow_nan=False).encode())


def observe(root, checks):
    root = Path(root).resolve(strict=True)
    if not root.is_dir() or not 1 <= len(checks) <= 32:
        raise ValueError("Expected checkout directory and 1-32 checks")
    return {key: inspect_check(root, key) for key in checks}


def recheck(root, assertions):
    observations = observe(root, list(assertions))
    changed = [key for key in assertions if assertions[key] != observations[key]]
    return dict(observations=observations, matched=not changed, changed=changed)
