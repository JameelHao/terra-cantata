"""Install this checkout under ~/codes and publish its main branch to a private repo.

Run from a normal terminal with filesystem access and an authenticated gh CLI.
No credentials are exported. Existing unrelated checkouts or repositories are
left untouched. A dry run only prints the intended destinations.
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
DESCRIPTION = "Terra Cantata — cinematic journeys through terrain, seasons, weather and photographs, powered by Blender."


def run(args, cwd=None, check=True):
    result = subprocess.run(args, cwd=cwd, capture_output=True, text=True)
    if check and result.returncode:
        raise RuntimeError(result.stderr.strip() or result.stdout.strip() or f"{args[0]} failed")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--destination", type=Path, default=Path.home() / "codes/terra-cantata")
    parser.add_argument("--repository", default="JameelHao/terra-cantata")
    parser.add_argument("--dry-run", action="store_true")
    options = parser.parse_args()
    target = options.destination.expanduser().resolve()
    if not re.fullmatch(r"[A-Za-z0-9-]+/[A-Za-z0-9._-]+", options.repository):
        raise ValueError("Use an explicit OWNER/REPOSITORY name.")
    owner, name = options.repository.split("/")
    remote = f"git@github.com:{owner}/{name}.git"
    if options.dry_run:
        print(
            json.dumps(
                {
                    "mode": "dry-run; no files or GitHub resources changed",
                    "source": str(SOURCE),
                    "destination": str(target),
                    "github": f"https://github.com/{options.repository}",
                    "visibility": "private",
                    "branch": "main",
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return
    for executable in ("git", "gh"):
        if not shutil.which(executable):
            raise RuntimeError(f"{executable} is required.")
    if run(["git", "status", "--porcelain"], cwd=SOURCE).stdout.strip():
        raise RuntimeError("The source checkout has uncommitted changes; commit them first.")
    source_head = run(["git", "rev-parse", "main"], cwd=SOURCE).stdout.strip()
    login = run(["gh", "api", "user", "--jq", ".login"]).stdout.strip()
    if login.lower() != owner.lower():
        raise RuntimeError(f"Authenticated account {login} does not match requested owner {owner}.")

    if target != SOURCE:
        if target.exists():
            if not (target / ".git").is_dir():
                raise RuntimeError(f"Target already exists and is not this Git checkout: {target}")
            target_head = run(["git", "rev-parse", "HEAD"], cwd=target).stdout.strip()
            branch = run(["git", "branch", "--show-current"], cwd=target).stdout.strip()
            if (
                target_head != source_head
                or branch != "main"
                or run(["git", "status", "--porcelain"], cwd=target).stdout.strip()
            ):
                raise RuntimeError(
                    f"Target has different history, branch or local edits; leaving it untouched: {target}"
                )
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            run(["git", "clone", "--no-hardlinks", "--branch", "main", str(SOURCE), str(target)])
        binding = SOURCE / ".local/asset-bindings.json"
        destination_binding = target / ".local/asset-bindings.json"
        if binding.is_file() and not destination_binding.exists():
            destination_binding.parent.mkdir(exist_ok=True)
            shutil.copy2(binding, destination_binding)

    fields = "nameWithOwner,isPrivate,isEmpty,url,defaultBranchRef"
    lookup = run(["gh", "repo", "view", options.repository, "--json", fields], check=False)
    if lookup.returncode:
        if not any(
            marker in lookup.stderr for marker in ("Could not resolve to a Repository", "HTTP 404")
        ):
            raise RuntimeError(lookup.stderr.strip())
        run(["gh", "repo", "create", options.repository, "--private", "--description", DESCRIPTION])
        lookup = run(["gh", "repo", "view", options.repository, "--json", fields])
    info = json.loads(lookup.stdout)
    if info["nameWithOwner"].lower() != options.repository.lower() or not info["isPrivate"]:
        raise RuntimeError(
            "Existing repository identity or visibility differs; leaving it untouched."
        )
    if not info["isEmpty"]:
        existing = run(
            ["gh", "api", f"repos/{options.repository}/git/ref/heads/main", "--jq", ".object.sha"]
        ).stdout.strip()
        if existing != source_head:
            raise RuntimeError(
                "GitHub repository already contains different history; refusing to overwrite it."
            )

    remotes = run(["git", "remote"], cwd=target).stdout.splitlines()
    if "origin" in remotes:
        run(["git", "remote", "set-url", "origin", remote], cwd=target)
    else:
        run(["git", "remote", "add", "origin", remote], cwd=target)
    run(["git", "push", "-u", "origin", "main"], cwd=target)
    published = run(
        ["gh", "api", f"repos/{options.repository}/git/ref/heads/main", "--jq", ".object.sha"]
    ).stdout.strip()
    if published != source_head:
        raise RuntimeError("Remote commit does not match the prepared project.")
    receipt = {
        "status": "complete",
        "local_checkout": str(target),
        "github": info["url"],
        "private": True,
        "branch": "main",
        "commit": published,
    }
    receipt_path = target / ".local/repository-setup.json"
    receipt_path.parent.mkdir(exist_ok=True)
    receipt_path.write_text(json.dumps(receipt, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(receipt, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Setup stopped: {error}", file=sys.stderr)
        sys.exit(1)
