#!/usr/bin/env python3
"""Regenerate mindcraft_patch/experiment.patch from the committed HEAD of the local Mindcraft-CE branch.

  python3 -I tools/make_mindcraft_patch.py [--scratch DIR] [--ref experiment-haiku] [--check-only]

The public repo rebuilds the exact agent code as
    upstream Mindcraft-CE at bench.config.json mindcraft.commit (0cbe67b)
  + mindcraft.patch            (mindcraft_patch/bench_hooks.patch, the original logging hooks)
  + mindcraft.extra_patches    (mindcraft_patch/experiment.patch, everything else, made here)
so experiment.patch is the diff from the tree of (commit + bench_hooks.patch) to the tree of the branch's HEAD commit.
Uncommitted work in mindcraft-ce/ is never included: commit it first, then re-run this script.

Steps (all git work happens in a new folder under --scratch, with its own object store; the real mindcraft-ce/ is
only read: no checkout, no index, no objects written, no refs moved):
  1. resolve the branch's HEAD commit and tree in mindcraft-ce/ (read only);
  2. `git clone --no-local --no-checkout` mindcraft-ce/ into <scratch>/make-<stamp>/repo;
  3. build the tree of (base commit + bench_hooks.patch) with a scratch index file;
  4. `git diff --binary --full-index --no-renames <that tree> <HEAD tree>` (a plain diff: no author, email or date);
  5. verify: check out the base commit in a scratch worktree, `git apply` both patches exactly as
     setup/install_mindcraft.sh does, and compare the resulting git tree hash with HEAD's tree. It must be identical;
     the reverse check that the installer uses for idempotency must pass too;
  6. privacy check of the patch bytes (tools/public_repo_patch_check.py, private bench only): no /Users/ paths,
     emails, names, keys, .env/keys.json values, and the public-copy scrubber must leave every byte unchanged;
  7. only if 5 and 6 pass: write mindcraft_patch/experiment.patch and mindcraft_patch/experiment.patch.json
     (base commit, bench_hooks sha256, Mindcraft HEAD commit and tree, patch sha256, size, file counts, the
     content hash that runs record as code.worktree.sha256_16, date).

--check-only does 1-6 and writes nothing into the bench. The script never deletes anything: each run leaves its
scratch folder (about 60 MB; the path is printed) for you to inspect or remove.
Exit status: 0 written (or check passed), 1 verification failed, 2 privacy check failed (nothing written unless
--allow-privacy-findings), 3 usage/setup error.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

BENCH = Path(__file__).resolve().parent.parent
DEFAULT_OUT = "mindcraft_patch/experiment.patch"
# fixed diff options, so the user's git config (diff.renames, diff.noprefix, color, external diff, ...) cannot change
# the bytes
DIFF_OPTS = ["--binary", "--full-index", "--no-renames", "--no-color", "--no-ext-diff", "--no-textconv",
             "--src-prefix=a/", "--dst-prefix=b/", "--diff-algorithm=myers", "--ignore-submodules=none"]
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "LC_ALL": "C"}


def die(msg: str, code: int = 3):
    print(f"make_mindcraft_patch: {msg}", file=sys.stderr)
    sys.exit(code)


def git(repo: Path, *args: str, env: dict | None = None, input: bytes | None = None, check: bool = True) -> bytes:
    e = {**os.environ, **GIT_ENV, **(env or {})}
    r = subprocess.run(["git", "--no-optional-locks", "-c", "core.autocrlf=false", "-c", "core.safecrlf=false",
                        "-c", "apply.whitespace=nowarn", "-C", str(repo), *args],
                       env=e, input=input, capture_output=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed ({r.returncode}): {r.stderr.decode(errors='replace')[-800:]}")
    return r.stdout


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def patch_stats(data: bytes) -> dict:
    heads = re.findall(rb"^diff --git a/.* b/(.*)$", data, re.M)
    return {"bytes": len(data), "files": len(heads),
            "new_files": len(re.findall(rb"^new file mode ", data, re.M)),
            "deleted_files": len(re.findall(rb"^deleted file mode ", data, re.M)),
            "binary_files": len(re.findall(rb"^GIT binary patch$", data, re.M)),
            "mode_changes": len(re.findall(rb"^old mode ", data, re.M))}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scratch", type=Path, default=Path(tempfile.gettempdir()) / "make_mindcraft_patch",
                    help="parent folder for this run's scratch folder (default: the system temp folder)")
    ap.add_argument("--ref", default="experiment-haiku", help="local branch of mindcraft-ce/ to export")
    ap.add_argument("--mindcraft", type=Path, default=None, help="the Mindcraft-CE repo (default: bench.config dir)")
    ap.add_argument("--check-only", action="store_true", help="generate and verify, write nothing into the bench")
    ap.add_argument("--skip-privacy-check", action="store_true",
                    help="only when tools/public_repo_patch_check.py is not available (public copy)")
    ap.add_argument("--allow-privacy-findings", action="store_true",
                    help="write the files even if the privacy check fails (recorded as privacy_check.passed=false; "
                         "tools/make_public_repo.sh then refuses to build a public copy until it is regenerated "
                         "clean)")
    a = ap.parse_args()
    sys.stdout.reconfigure(line_buffering=True)

    cfg = json.loads((BENCH / "bench.config.json").read_text())
    mc = cfg["mindcraft"]
    base = mc["commit"]
    hooks_rel = mc["patch"]
    extra = mc.get("extra_patches") or [DEFAULT_OUT]
    out_rel = extra[0]
    if len(extra) != 1:
        die(f"expected exactly one entry in mindcraft.extra_patches, found {extra}")
    repo = (a.mindcraft or BENCH / mc["dir"]).resolve()
    hooks = BENCH / hooks_rel
    out = BENCH / out_rel
    meta_out = out.with_name(out.name + ".json")
    if not (repo / ".git").exists():
        die(f"no git repo at {repo.name}/")
    if not hooks.exists():
        die(f"missing {hooks_rel}")

    # ---- 1. what to export (read only) -------------------------------------------------------------------------
    try:
        head = git(repo, "rev-parse", "--verify", f"refs/heads/{a.ref}^{{commit}}").decode().strip()
    except RuntimeError:
        die(f"no local branch {a.ref!r} in {repo.name}/")
    head_tree = git(repo, "rev-parse", f"{head}^{{tree}}").decode().strip()
    head_subject = git(repo, "log", "-1", "--format=%s", head).decode().strip()
    checked_out = git(repo, "rev-parse", "--abbrev-ref", "HEAD", check=False).decode().strip()
    status = git(repo, "status", "--porcelain", "--untracked-files=no", check=False).decode()
    print(f"mindcraft:  {repo.name}/ branch {a.ref} HEAD {head[:12]} tree {head_tree[:12]}  \"{head_subject[:70]}\"")
    if subprocess.run(["git", "--no-optional-locks", "-C", str(repo), "merge-base", "--is-ancestor", base, head],
                      capture_output=True).returncode != 0:
        print(f"  note: {base[:12]} is not an ancestor of {a.ref}; the patch is still a plain tree diff")
    if checked_out == a.ref and status.strip():
        n = len(status.strip().splitlines())
        print(f"  WARNING: {n} uncommitted change(s) to tracked files in {repo.name}/ are NOT in the patch "
              f"(only the committed HEAD is exported). Commit them and re-run to include them.")

    # ---- 2. scratch clone with its own object store ------------------------------------------------------------
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    work = (a.scratch / f"make-{stamp}").resolve()
    if work.exists():
        die(f"scratch folder exists already: {work}")
    try:
        work.relative_to(repo)
        die("--scratch must not be inside the Mindcraft repo")
    except ValueError:
        pass
    work.mkdir(parents=True)
    scr = work / "repo"
    print(f"scratch:    {work}")
    subprocess.run(["git", "clone", "--quiet", "--no-local", "--no-checkout", "--no-hardlinks", str(repo), str(scr)],
                   env={**os.environ, **GIT_ENV}, check=True)
    for sha in (base, head):
        if subprocess.run(["git", "-C", str(scr), "cat-file", "-e", f"{sha}^{{commit}}"]).returncode != 0:
            die(f"{sha[:12]} is not in the clone (did {a.ref} move or get rewritten during the run?); re-run")

    # ---- 3. tree of base + bench_hooks ---------------------------------------------------------------------
    idx = {"GIT_INDEX_FILE": str(work / "base_hooks.index")}
    git(scr, "read-tree", base, env=idx)
    git(scr, "apply", "--cached", "--whitespace=nowarn", str(hooks), env=idx)
    base_hooks_tree = git(scr, "write-tree", env=idx).decode().strip()
    print(f"base:       {base[:12]} + {hooks_rel} -> tree {base_hooks_tree[:12]}")

    # ---- 4. the patch --------------------------------------------------------------------------------------------
    data = git(scr, "diff", *DIFF_OPTS, base_hooks_tree, head_tree)
    if not data:
        die("HEAD's tree equals base + bench_hooks: nothing to export")
    cand = work / Path(out_rel).name
    cand.write_bytes(data)
    st = patch_stats(data)
    short = git(scr, "diff", "--shortstat", "--no-renames", base_hooks_tree, head_tree).decode().strip()
    print(f"patch:      {st['bytes'] / 1e6:.2f} MB ({st['bytes']} bytes), {st['files']} files "
          f"({st['new_files']} new, {st['deleted_files']} deleted, {st['binary_files']} binary, "
          f"{st['mode_changes']} mode changes); {short}")

    # ---- 5. verify on a fresh checkout, the way install_mindcraft.sh applies it ----------------------------------
    vdir = work / "verify"
    git(scr, "-c", "advice.detachedHead=false", "worktree", "add", "--quiet", "--detach", str(vdir), base)
    for p in (hooks, cand):
        git(vdir, "apply", "--check", "--whitespace=nowarn", str(p))
        git(vdir, "apply", "--whitespace=nowarn", str(p))
    vidx = {"GIT_INDEX_FILE": str(work / "verify.index")}
    git(vdir, "read-tree", base, env=vidx)
    git(vdir, "add", "--all", "--force", ".", env=vidx)          # every file on disk, ignored or not
    got_tree = git(vdir, "write-tree", env=vidx).decode().strip()
    rev_ok = subprocess.run(["git", "-C", str(vdir), "apply", "--reverse", "--check", str(cand)],
                            capture_output=True).returncode == 0
    # the same expected tree computed purely from the patches (what install_mindcraft.sh computes)
    iidx = {"GIT_INDEX_FILE": str(work / "install_check.index")}
    git(scr, "read-tree", base, env=iidx)
    for p in (hooks, cand):
        git(scr, "apply", "--cached", "--whitespace=nowarn", str(p), env=iidx)
    cached_tree = git(scr, "write-tree", env=iidx).decode().strip()
    ok = got_tree == head_tree and cached_tree == head_tree and rev_ok
    print(f"verify:     fresh {base[:7]} + {Path(hooks_rel).name} + {Path(out_rel).name} -> tree {got_tree} "
          f"(index-only: {cached_tree[:12]}); HEAD tree {head_tree}: {'IDENTICAL' if ok else 'MISMATCH'}; "
          f"installer reverse check {'ok' if rev_ok else 'FAILED'}")
    if not ok:
        diff = git(vdir, "diff", "--stat", head_tree, got_tree, check=False).decode()[-2000:] \
            if got_tree != head_tree else ""
        print("VERIFY FAILED: the patches do not rebuild HEAD's tree. Nothing written.\n" + diff)
        return 1
    sys.path.insert(0, str(BENCH / "common"))
    import conditions  # noqa: E402  (BENCH/common; the content hash that runs record as code.worktree)
    wt = conditions.tree_hash(vdir, conditions.CODE_PATHS, conditions.CODE_PARTS)
    live = conditions.tree_hash(repo, conditions.CODE_PATHS)       # read only
    same = live.get("sha256_16") == wt["sha256_16"]
    print(f"            code.worktree.sha256_16 of the rebuilt tree: {wt['sha256_16']} ({wt['n_files']} files); "
          f"{repo.name}/ on disk now: {live.get('sha256_16')} ({live.get('n_files')} files)"
          + ("" if same else " (differs: uncommitted or untracked code there is not in the patch)"))

    # ---- 6. privacy ----------------------------------------------------------------------------------------------
    priv: dict = {"ran": False}
    checker = BENCH / "tools" / "public_repo_patch_check.py"
    if checker.exists():
        sys.path.insert(0, str(checker.parent))
        import public_repo_patch_check as P  # noqa: E402
        values, loaded = P.load_values(BENCH, mindcraft=repo)
        found = P.check_patch(data, values, BENCH)
        clean = P.report(found, loaded)
        priv = {"ran": True, "passed": clean, **P.summary(found), "values_loaded": loaded,
                # where, never what (the json is public too)
                "blocking_findings": [{"check": f.check, "file": f.file, "line": f.new_line,
                                       "patch_line": f.patch_line} for f in found if f.must]}
        if not clean and not a.allow_privacy_findings:
            print(f"PRIVACY CHECK FAILED: nothing written into the bench. The candidate patch is {cand}.\n"
                  f"Mindcraft is not edited by this script: decide per finding, commit a fix in {repo.name}/ if "
                  f"needed, and re-run (or pass --allow-privacy-findings to write it anyway for local use).")
            return 2
        if not clean:
            print("PRIVACY CHECK FAILED, writing anyway (--allow-privacy-findings): NOT ready for the public repo. "
                  "tools/public_repo_rewrite.py refuses to run while the scrubber would change this patch.")
    elif not a.skip_privacy_check:
        die("tools/public_repo_patch_check.py not found; pass --skip-privacy-check to go on without it")
    else:
        print("privacy check: skipped (--skip-privacy-check)")

    if a.check_only:
        print(f"check only: nothing written. Candidate: {cand}")
        return 0

    # ---- 7. write ----------------------------------------------------------------------------------------------
    old = out.read_bytes() if out.exists() else None
    meta = {
        "what": "mindcraft_patch/experiment.patch rebuilds the experiment's Mindcraft-CE tree: upstream base_commit "
                "+ bench_hooks_patch + this patch == mindcraft_head_tree (git tree hash). Made by "
                "tools/make_mindcraft_patch.py; checked by setup/install_mindcraft.sh.",
        "base_repo": mc["repo"], "base_branch": mc["branch"], "base_commit": base,
        "bench_hooks_patch": hooks_rel, "bench_hooks_sha256": sha256(hooks.read_bytes()),
        "base_plus_bench_hooks_tree": base_hooks_tree,
        "mindcraft_branch": a.ref, "mindcraft_head_commit": head, "mindcraft_head_tree": head_tree,
        "mindcraft_head_subject": head_subject,
        "patch": out_rel, "patch_sha256": sha256(data), **{f"patch_{k}": v for k, v in st.items()},
        "diff_command": "git diff " + " ".join(DIFF_OPTS) + " <base_plus_bench_hooks_tree> <mindcraft_head_tree>",
        "verified": {"rebuilt_tree": got_tree, "identical_to_head_tree": True, "installer_reverse_check": rev_ok},
        "worktree_sha256_16": wt["sha256_16"], "worktree_n_files": wt["n_files"],
        "privacy_check": priv,
        "git_version": subprocess.run(["git", "--version"], capture_output=True, text=True).stdout.strip(),
        "created": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data)
    meta_out.write_text(json.dumps(meta, indent=1) + "\n")
    print(f"wrote:      {out_rel} ({'unchanged' if old == data else 'new' if old is None else 'changed'}), "
          f"{meta_out.relative_to(BENCH)}")
    print(f"            sha256 {sha256(data)}")

    # ---- the branch must not have moved meanwhile -----------------------------------------------------------------
    now = git(repo, "rev-parse", "--verify", f"refs/heads/{a.ref}^{{commit}}", check=False).decode().strip()
    if now != head:
        print(f"NOTE: {a.ref} moved during the run ({head[:12]} -> {now[:12]}); the files describe {head[:12]}. "
              f"Re-run to export the new HEAD.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
