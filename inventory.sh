#!/usr/bin/env bash
# List the agent-facing text of a repo, tracked or not (CLAUDE.local.md and
# .claude/skills are often git-ignored). TSV, largest first, total last:
#   bytes  lines  kind  path  note
# note: "same as X" for a symlink or a file with the same content as X; its
# bytes count once in the total.
# Usage: inventory.sh [repo-dir] > inventory.tsv
set -euo pipefail
cd "${1:-.}"
list_files() {
  if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
    git ls-files -co --exclude-standard
    # Agent files that are git-ignored on purpose still reach the agent.
    find .claude/skills .claude/agents .claude/commands .claude/rules .cursor CLAUDE.local.md \
      \( -type f -o -type l \) 2>/dev/null | sed 's|^\./||' || true
    # Files the root instructions point to reach the agent too, ignored or not.
    for root in AGENTS.md CLAUDE.md CLAUDE.local.md GEMINI.md; do
      [ -f "$root" ] || continue
      grep -oE '[A-Za-z0-9_./-]+\.(md|mdc)' "$root" | sed 's|^\./||' | sort -u | while IFS= read -r ref; do
        if [ -f "$ref" ]; then printf "%s\n" "$ref"; fi
      done
    done
  else
    find . \( -name .git -o -name node_modules \) -prune -o \( -type f -o -type l \) -print | sed 's|^\./||'
  fi
}
list_files | grep -v '^\.claude/worktrees/' | sort -u | grep -Ei \
  -e '(^|/)(AGENTS|CLAUDE|CLAUDE\.local|GEMINI|CONVENTIONS|CONTRIBUTING|STYLE|ARCHITECTURE|DESIGN|SPEC|DOCS|MANGLING)\.md$' \
  -e '(^|/)\.cursorrules$' -e '^\.cursor/rules/' -e '^\.github/(copilot-instructions\.md|instructions/)' \
  -e '^\.claude/(skills|agents|commands|rules)/' -e '(^|/)skills/[^/]+/SKILL\.md$' \
  -e '^docs?/.*\.(md|mdc)$' -e '^[^/]+\.md$' \
  | while IFS= read -r f; do
      [ -e "$f" ] || continue
      grep -Iq . "$f" 2>/dev/null || continue   # binary or empty: not text an agent reads
      case "$f" in
        .claude/skills/*|*/skills/*/SKILL.md) kind=skill ;;
        .claude/agents/*) kind=agent ;;
        .claude/commands/*) kind=command ;;
        .cursor/*|.cursorrules) kind=cursor-rule ;;
        AGENTS.md|CLAUDE.md|CLAUDE.local.md|GEMINI.md|.github/copilot-instructions.md) kind=root ;;
        */AGENTS.md|*/CLAUDE.md) kind=nested-root ;;
        *) kind=doc ;;
      esac
      printf '%s\t%s\t%s\t%s\t%s\n' "$(wc -c <"$f")" "$(wc -l <"$f")" "$kind" "$f" "$(sha1sum <"$f" | cut -c1-12)"
    done | sort -t$'\t' -k1,1nr -k4,4 | awk -F'\t' '
      BEGIN { OFS = "\t"; print "bytes", "lines", "kind", "path", "note" }
      { note = ($5 in first) ? "same as " first[$5] : ""
        if (note == "") { first[$5] = $4; b += $1; l += $2; n++ }
        print $1, $2, $3, $4, note }
      END { print b, l, "TOTAL", n " distinct files", "" }'
