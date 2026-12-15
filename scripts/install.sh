#!/usr/bin/env bash
# Symlink every skill in skills/<category>/<name>/ into ~/.agents/skills and
# ~/.claude/skills so installed agents (Claude Code, opencode, ...) discover
# them. Safe to re-run; a symlink left at an old location, or broken, is
# repointed at its skill directory.
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
skills_dir="$repo_root/skills"

# Both roots, if the client directories exist: ~/.agents/skills is the
# cross-client standard, ~/.claude/skills is where Claude Code looks.
roots=("$HOME/.agents/skills")
[ -d "$HOME/.claude/skills" ] && roots+=("$HOME/.claude/skills")

[ -d "$skills_dir" ] || { echo "no skills/ directory at $repo_root" >&2; exit 1; }

shopt -s nullglob
skill_dirs=("$skills_dir"/*/*/)
if [ "${#skill_dirs[@]}" -eq 0 ]; then
  echo "no skills found under $skills_dir/<category>/<name>/" >&2
  exit 1
fi

linked=0
for skill_dir in "${skill_dirs[@]}"; do
  skill_dir="${skill_dir%/}"
  name="$(basename "$skill_dir")"
  category="$(basename "$(dirname "$skill_dir")")"
  if [ ! -f "$skill_dir/SKILL.md" ]; then
    echo "skip  $category/$name (no SKILL.md)" >&2
    continue
  fi
  desired="$(cd "$skill_dir" && pwd)"

  for target in "${roots[@]}"; do
    pretty="$(printf '%s' "$target" | sed "s|^$HOME|~|")"
    mkdir -p "$target"
    dest="$target/$name"
    if [ -L "$dest" ]; then
      current="$(readlink "$dest" || true)"
      current="${current%/}"
      if [ "$current" = "$desired" ] && [ -f "$dest/SKILL.md" ]; then
        echo "ok    $name -> $pretty"
        continue
      fi
      ln -sfn "$desired" "$dest"
      echo "link  $name -> $pretty"
      linked=$((linked + 1))
      continue
    fi
    if [ -e "$dest" ]; then
      echo "error $name exists at $dest and is not a symlink — move it aside" >&2
      exit 1
    fi
    ln -sfn "$desired" "$dest"
    echo "link  $name -> $pretty"
    linked=$((linked + 1))
  done
done

echo
echo "$linked symlink(s) created"
