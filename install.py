"""Install a persistent, per-user LoomLedger CLI and connect the current checkout.

Run with uv or Python 3.11+. Extra arguments are passed to loomledger setup.
"""

import os
import shutil
import subprocess
import sys
import venv
from pathlib import Path

TAG = "v1.0.0-rc.2"
VERSION = "1.0.0rc2"
WHEEL = f"https://github.com/cogniloom/loomledger/releases/download/{TAG}/loomledger-{VERSION}-py3-none-any.whl"


def install(wheel=WHEEL):
    suffix = ".exe" if os.name == "nt" else ""
    if uv := shutil.which("uv"):
        cmd = [uv, "--no-config", "tool"]
        folder = Path(
            subprocess.check_output([*cmd, "dir", "--bin"], text=True).strip()
        )
        subprocess.run([*cmd, "install", "--python", ">=3.11", wheel], check=True)
    else:
        if sys.version_info < (3, 11):
            sys.exit("Install Python 3.11 or newer, or run this script using uv.")
        home = Path.home() / ".local/share/loomledger/cli"
        folder = home / ("Scripts" if os.name == "nt" else "bin")
        python = folder / ("python" + suffix)
        if not (home / "pyvenv.cfg").is_file():
            if home.exists() and any(home.iterdir()):
                sys.exit(f"Choose another install method. {home} is already in use.")
            venv.create(home, with_pip=True)
        subprocess.run(
            [
                str(python),
                "-I",
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                wheel,
            ],
            check=True,
        )
    return folder / ("loomledger" + suffix)


def main():
    os.umask(0o077)
    args = sys.argv[1:]
    if args == ["--help"]:
        print(__doc__)
        print(
            "Use --project owner/repo for an explicit ID, --url https://memory.example.org for OAuth or --demo to try sample data without registering Codex."
        )
        return
    demo = args == ["--demo"]
    if not demo and not shutil.which("codex"):
        sys.exit(
            "Install the Codex CLI first (npm install -g @openai/codex) or use --demo to try LoomLedger without Codex."
        )
    binary = install()
    print(f"LoomLedger installed at {binary}", file=sys.stderr)
    if not shutil.which("loomledger"):
        print(
            f"Add {binary.parent} to PATH to use loomledger by name.", file=sys.stderr
        )
    sys.exit(subprocess.call([str(binary), *(["demo"] if demo else ["setup", *args])]))


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(
            f"Installation stopped with exit code {error.returncode}. Check the installer output above."
        )
    except OSError as error:
        sys.exit(f"Could not install LoomLedger. {error}")
