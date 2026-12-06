#!/usr/bin/env python3
"""What a run was given versus what it opened.

Usage: audit_transcript.py RUN.jsonl [--docs inventory.tsv] [--json]

RUN.jsonl is `claude -p --output-format stream-json --verbose` output, or a
session file under ~/.claude/projects. Prints the context the run loaded
(skills, plugins, MCP servers, agents from the init event), the skills it
invoked, the files it read, and with --docs, for every listed file: read
(Read tool), read-shell (cat, sed, head... in Bash), invoked (its skill ran),
named (only named in a grep, a glob or a command that ran it), or never.
"""
import json, sys, os, re, argparse

# A shell command that prints a file: cat, sed -n, head, tail, less, bat, nl.
SHELL_READ = r"\b(cat|sed|head|tail|less|more|bat|nl|view)\b[^|;&]*?"

def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values():
            yield from walk(v)
    elif isinstance(o, list):
        for v in o:
            yield from walk(v)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("--docs")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()

    init, skills_used, read, shell, mentioned = None, [], set(), [], []
    seen_ids = set()
    with open(a.run, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            if rec.get("type") == "system" and rec.get("subtype") == "init" and init is None:
                init = rec
            for d in walk(rec):
                if d.get("type") != "tool_use" or d.get("id") in seen_ids:
                    continue
                seen_ids.add(d.get("id"))
                name, inp = d.get("name", ""), d.get("input") or {}
                if name == "Skill":
                    skills_used.append(inp.get("skill", "?"))
                elif name in ("Read", "NotebookRead"):
                    read.add(os.path.normpath(inp.get("file_path", "")))
                elif name == "Bash":
                    shell.append(inp.get("command", ""))
                else:
                    mentioned.append(json.dumps(inp, ensure_ascii=False))

    names = lambda xs: sorted(x["name"] if isinstance(x, dict) else x for x in (xs or []))
    out = {
        "loaded": {k: names(init.get(k)) for k in ("skills", "plugins", "mcp_servers", "agents")} if init else None,
        "skills_invoked": skills_used,
        "files_read": sorted(read),
    }
    if a.docs:
        cwd = init.get("cwd", "") if init else ""
        status = {}
        with open(a.docs, encoding="utf-8") as fh:
            for row in fh:
                parts = row.rstrip("\n").split("\t")
                if len(parts) < 4 or parts[0] == "bytes" or parts[2] == "TOTAL" or (len(parts) > 4 and parts[4]):
                    continue
                rel = parts[3]
                full = os.path.normpath(os.path.join(cwd, rel))
                skill_dir = rel.split("/")[-2] if rel.endswith("SKILL.md") and "/" in rel else None
                if full in read or any(r.endswith("/" + rel) for r in read):
                    status[rel] = "read"
                elif skill_dir and skill_dir in [s.split(":")[-1] for s in skills_used]:
                    status[rel] = "invoked"
                elif any(re.search(SHELL_READ + re.escape(rel), c) for c in shell):
                    status[rel] = "read-shell"
                elif any(rel in m for m in mentioned + shell):
                    status[rel] = "named"
                else:
                    status[rel] = "never"
        out["docs"] = status

    if a.json:
        json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
        print()
        return
    if out["loaded"] is None:
        print("loaded: (no init event: not a stream-json run, the loaded context is unknown)")
    else:
        for k, v in out["loaded"].items():
            print(f"loaded {k} ({len(v)}): {', '.join(v)}")
    print(f"skills invoked ({len(skills_used)}): {', '.join(skills_used)}")
    print(f"files read ({len(read)}):")
    for f in sorted(read):
        print(f"  {f}")
    if a.docs:
        print("docs:")
        rank = {"read": 0, "read-shell": 1, "invoked": 2, "named": 3, "never": 4}
        for rel, s in sorted(out["docs"].items(), key=lambda kv: (rank[kv[1]], kv[0])):
            print(f"  {s:10} {rel}")

if __name__ == "__main__":
    main()
