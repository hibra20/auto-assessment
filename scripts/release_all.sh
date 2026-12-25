#!/bin/sh
# Complete release in one command: check, commit, tag, push and publish on GitHub.
#
#   scripts/release_all.sh                          patch release, asks for the commit message
#   scripts/release_all.sh minor -m "message"       also: major
#   scripts/release_all.sh current                  release the version as it is, without raising it
#
#   --draft        create the GitHub release as a draft
#   --build-only   only build the files of the last commit into dist/; no commit, no upload
#
# All questions come first. Nothing is committed unless the checks pass. Older releases are kept.
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
python="$root/.venv/bin/python"
version_file=outage-assessment/outage_assessment/version.py
documentation=docs/tool-dokumentation.html
template=MASTER_OUTAGE_ASSESSMENT_TABLES

fail() {
  printf '%s\n' "$1" >&2
  exit 1
}

read_version() {
  sed -n "s/^PUBLISHER_VERSION = '\([0-9][0-9.]*\)'.*/\1/p" "$version_file"
}

# Zips of the two delivered folders as the last commit has them, the packed template and the checksums.
build() {
  out="$root/dist/$1"
  rm -rf "$out"
  mkdir -p "$out"
  git archive --format=zip -o "$out/outage-assessment-$1.zip" HEAD outage-assessment
  git archive --format=zip -o "$out/designer-pages-$1.zip" HEAD designer-pages
  git show "HEAD:output/report/$template.mrt" >"$out/$template.mrt"
  (cd "$out" && shasum -a 256 ./*.zip ./*.mrt >SHA256SUMS)
}

part=patch
message=
draft=
build_only=
while [ $# -gt 0 ]; do
  case $1 in
    patch | minor | major | current) part=$1 ;;
    -m)
      [ $# -ge 2 ] || fail 'Nach -m fehlt die Commit-Nachricht.'
      message=$2
      shift
      ;;
    --draft) draft=--draft ;;
    --build-only) build_only=yes ;;
    -h | --help)
      sed -n '2,11s/^# \{0,1\}//p' "$0"
      exit 0
      ;;
    *) fail "Unbekannte Angabe: $1 (Hilfe: scripts/release_all.sh --help)" ;;
  esac
  shift
done

current=$(read_version)
[ -n "$current" ] || fail "Keine Version in $version_file gefunden."

if [ -n "$build_only" ]; then
  build "$current"
  printf 'Gebaut aus dem letzten Commit (ohne uncommittete Änderungen): %s\n' "$root/dist/$current"
  ls -l "$root/dist/$current"
  exit 0
fi

[ -x "$python" ] || fail 'Umgebung fehlt: python3 -m venv .venv && .venv/bin/python -m pip install --group dev'
for tool in git gh shasum; do
  command -v "$tool" >/dev/null 2>&1 || fail "$tool nicht gefunden."
done
[ "$(git branch --show-current)" = main ] || fail 'Bitte auf dem Branch main starten.'
gh auth status >/dev/null 2>&1 || fail 'gh ist nicht angemeldet: gh auth login'
git fetch --quiet --tags origin main || fail 'origin ist nicht erreichbar.'
git merge-base --is-ancestor origin/main HEAD || fail 'origin/main ist weiter als main. Zuerst: git pull --ff-only'

target=$("$python" -c 'import sys
major, minor, patch = map(int, sys.argv[1].split("."))
print({"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0",
       "patch": f"{major}.{minor}.{patch + 1}", "current": sys.argv[1]}[sys.argv[2]])' "$current" "$part")
tag="v$target"
git rev-parse -q --verify "refs/tags/$tag" >/dev/null && fail "Den Tag $tag gibt es schon."

printf '\nRelease %s (bisher %s)\n' "$target" "$current"
[ -z "$draft" ] || printf '%s\n' 'Das Release wird nur als Entwurf angelegt.'

changes=$(git status --porcelain)
if [ -n "$changes" ] || [ "$target" != "$current" ]; then
  if [ -n "$changes" ]; then
    printf '\nDiese Änderungen werden mit committet:\n'
    git status --short
  fi
  if [ -z "$message" ]; then
    printf '\nCommit-Nachricht [release: %s]: ' "$target"
    read -r message || message=
    message=${message:-"release: $target"}
  fi
fi

printf '\nPrüfen, committen, pushen und auf GitHub veröffentlichen? [j/N] '
read -r answer || answer=
case $answer in
  j | J | ja | Ja | y | Y) ;;
  *) fail 'Abgebrochen. Nichts wurde geändert.' ;;
esac

# The version goes into the script, the documentation (a test compares them) and the changelog. Undone when a check fails.
backup=$(mktemp -d)
cp "$version_file" "$backup/version.py"
cp CHANGELOG.md "$backup/CHANGELOG.md"
cp "$documentation" "$backup/documentation.html"
cp "output/report/$template.mrt" "$backup/template.mrt"
undo() {
  cp "$backup/version.py" "$version_file"
  cp "$backup/CHANGELOG.md" CHANGELOG.md
  cp "$backup/documentation.html" "$documentation"
  cp "$backup/template.mrt" "output/report/$template.mrt"
}
committed=
trap '[ -n "$committed" ] || undo; rm -rf "$backup"' EXIT
trap 'exit 130' INT TERM

if [ "$target" != "$current" ]; then
  "$python" - "$current" "$target" "$version_file" "$documentation" <<'PY'
import pathlib
import sys

old, new, version_file, documentation = sys.argv[1:]


def replace(name, before, after, count=-1):
    path = pathlib.Path(name)
    path.write_bytes(path.read_bytes().replace(before.encode(), after.encode(), count))


replace(version_file, f"PUBLISHER_VERSION = '{old}'", f"PUBLISHER_VERSION = '{new}'")
replace(documentation, old, new)
replace('CHANGELOG.md', '## Unreleased\n', f'## Unreleased\n\n## {new}\n', 1)
PY
fi

# The .mrt is packed from the pages, so both belong to the same state. Without .NET the committed file is used.
if command -v dotnet >/dev/null 2>&1 || [ -x /usr/local/share/dotnet/dotnet ]; then
  printf '\n== Vorlage packen\n'
  "$python" ui/pack_report.py || fail 'Vorlage ließ sich nicht packen. Nichts wurde committet.'
else
  printf '%s\n' 'Warnung: dotnet fehlt, die .mrt aus dem Repository wird nicht neu gepackt.'
fi

printf '\n== Prüfungen (vor dem Commit)\n'
{
  "$python" -m ruff check . &&
    PYTHONDONTWRITEBYTECODE=1 "$python" -m pytest -q -m 'not gui' --gui-timeout=600
} || fail 'Prüfungen fehlgeschlagen. Nichts wurde committet oder veröffentlicht.'

# Release text: the section of this version, else what is still listed as unreleased.
awk -v wanted="## $target" '/^## /{on = ($0 == wanted); next} on' CHANGELOG.md >"$backup/notes.md"
if ! grep -q '[^[:space:]]' "$backup/notes.md"; then
  awk '/^## /{on = ($0 == "## Unreleased"); next} on' CHANGELOG.md >"$backup/notes.md"
fi
grep -q '[^[:space:]]' "$backup/notes.md" || printf 'Version %s\n' "$target" >"$backup/notes.md"

if [ -n "$(git status --porcelain)" ]; then
  printf '\n== Commit\n'
  git add -A
  git commit -m "${message:-release: $target}"
fi
committed=yes

printf '\n== Bauen\n'
build "$target"

printf '\n== Veröffentlichen\n'
git tag -a "$tag" -m "Release $target"
if ! git push --atomic origin main "$tag"; then
  git tag -d "$tag" >/dev/null
  fail 'Push fehlgeschlagen. Der Commit liegt lokal; nach dem Beheben: scripts/release_all.sh current'
fi
# shellcheck disable=SC2086
gh release create "$tag" "$out"/*.zip "$out"/*.mrt "$out/SHA256SUMS" \
  --title "Outage Assessment $target" --notes-file "$backup/notes.md" --verify-tag $draft ||
  fail "Tag $tag ist gepusht, das Release fehlt. Nachholen: gh release create $tag dist/$target/* --generate-notes"
printf '\nFertig: Release %s\n' "$target"
