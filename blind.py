#!/usr/bin/env python3
"""Blind the candidates of an ablation run for the judge.

Usage: blind.py BASE OUT_DIR WORKTREE... [--exclude PATHSPEC ...]

For each worktree, writes OUT_DIR/cand-XXXX.diff: the diff from BASE to the
worktree (committed, uncommitted and untracked), without the files under test
(the --exclude pathspecs, e.g. CLAUDE.md AGENTS.md .claude). The worktree is
not modified: untracked files are staged into a throwaway index.

Redaction touches only what identifies a candidate, never ordinary code:
- the blob ids on `index` lines;
- the commit SHAs of BASE and of each worktree's own commits (full or
  abbreviated to 7+ chars), not every run of hex digits;
- each worktree's absolute path, and its directory and branch names as whole
  tokens. A name shared by every worktree (e.g. `main`) identifies nothing and
  is left alone. Each token replacement is reported on stderr so a name that
  collides with code can be spotted.
The mapping goes to OUT_DIR/.key.json; do not show it to the judge until the
scores are final. An existing .key.json is extended, not replaced, so run it
once per condition (each with its own condition commit as BASE) into the same
OUT_DIR.
"""
import argparse, json, os, random, re, secrets, shutil, subprocess, sys, tempfile

def git(cwd, *args, env=None):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True, env=env).stdout

def worktree_diff(wt, base, excludes):
    """Diff BASE..working tree, untracked files included, using a copy of the index."""
    index = git(wt, "rev-parse", "--path-format=absolute", "--git-path", "index").strip()
    with tempfile.TemporaryDirectory() as tmp:
        tmp_index = os.path.join(tmp, "index")
        if os.path.exists(index):
            shutil.copy2(index, tmp_index)
        env = {**os.environ, "GIT_INDEX_FILE": tmp_index}
        git(wt, "add", "-A", env=env)
        specs = ["--", "."] + [f":(exclude){p}" for p in excludes] + [f":(exclude)**/{p}" for p in excludes]
        return git(wt, "diff", "--cached", base, *specs, env=env)

def own_commits(wt, base):
    return git(wt, "rev-list", f"{base}..HEAD").split()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("out")
    ap.add_argument("worktrees", nargs="+")
    ap.add_argument("--exclude", nargs="*", default=["CLAUDE.md", "AGENTS.md", ".claude", ".cursor", ".cursorrules"])
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)

    wts = [os.path.abspath(w) for w in a.worktrees]
    base_sha = git(wts[0], "rev-parse", "--verify", a.base + "^{commit}").strip()
    shas = {base_sha}
    names = {}
    for wt in wts:
        shas.update(own_commits(wt, base_sha))
        names[wt] = {os.path.basename(wt), git(wt, "branch", "--show-current").strip()} - {""}
    shared = set.intersection(*names.values()) if names else set()
    sha_re = re.compile(r"\b(" + "|".join(rf"{s[:7]}[0-9a-f]{{0,33}}" for s in shas) + r")\b")

    def redact_sha(m):
        return "<sha>" if any(s.startswith(m.group(0)) for s in shas) else m.group(0)

    key_path = os.path.join(a.out, ".key.json")
    key = json.load(open(key_path, encoding="utf-8")) if os.path.exists(key_path) else {}
    dup = [wt for wt in wts if wt in key.values()]
    if dup:
        sys.exit(f"already in {key_path}: {', '.join(dup)}")
    order = list(wts)
    random.SystemRandom().shuffle(order)
    for wt in order:
        cid = "cand-" + secrets.token_hex(2)
        while cid in key:
            cid = "cand-" + secrets.token_hex(2)
        diff = worktree_diff(wt, base_sha, a.exclude)
        diff = re.sub(r"(?m)^index [0-9a-f]+(\.\.[0-9a-f]+)?", "index <sha>", diff)
        diff = sha_re.sub(redact_sha, diff)
        diff = diff.replace(wt, "<redacted>")
        for n in sorted(names[wt] - shared, key=len, reverse=True):
            diff, count = re.subn(rf"(?<![\w.-]){re.escape(n)}(?![\w-])", "<redacted>", diff)
            if count:
                print(f"{cid}: redacted {count} occurrence(s) of name {n!r}; check it is not code", file=sys.stderr)
        with open(os.path.join(a.out, cid + ".diff"), "w", encoding="utf-8") as fh:
            fh.write(diff)
        key[cid] = wt
        print(cid)
    with open(key_path, "w", encoding="utf-8") as fh:
        json.dump(key, fh, indent=2)

if __name__ == "__main__":
    main()
