"""Collect source from a fresh, ephemeral Codex CLI invocation."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    args = parser.parse_args()
    prompt = sys.stdin.read()
    with TemporaryDirectory(prefix="csc491-codex-") as temp:
        response = Path(temp) / "response.txt"
        subprocess.run(
            ["codex", "-a", "never", "exec", "--ephemeral", "--ignore-user-config",
             "--ignore-rules", "--skip-git-repo-check", "--sandbox", "read-only",
             "--disable", "memories", "--disable", "shell_tool",
             "--model", args.model, "--output-last-message", str(response), "-"],
            input=prompt, cwd=temp, text=True, stdout=subprocess.DEVNULL, check=True,
        )
        sys.stdout.write(response.read_text())


if __name__ == "__main__":
    main()
