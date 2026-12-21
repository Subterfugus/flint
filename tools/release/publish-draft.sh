#!/bin/bash
# =============================================================================
#  tools/release/publish-draft.sh: puts a signed release onto GitHub as a DRAFT
#  release, downloads it again and checks it as a person's PC would. It never
#  makes anything public: publishing the draft is the owner's own button.
#  .github/workflows/release.yml runs it (real mode); its rehearsal runs it
#  with --dry-run.
#
#    tools/release/publish-draft.sh [--dry-run] --folder DIR --notes FILE \
#        --title TITLE --commit SHA [--signers FILE]
#
#      --folder   out/release/flint-<version>/ with everything for the page
#      --notes    the page's text (tools/release/release-notes.py)
#      --title    the page's title, e.g. "Flint 2026-12-21"
#      --commit   the full commit the image was built from: the release's tag,
#                 image-<version>, is made on it when the owner publishes
#      --signers  check the signature with this file instead of
#                 config/release-signers (rehearsals with a throw-away key)
#      --dry-run  check everything that can be checked without the parts and
#                 without changing anything on GitHub, and say what would be
#                 uploaded
#
#  Steps: the manifest's signature against the CURRENT key of the signers (the
#  last key line: a new release is signed with it and no other; an older line is
#  a lost or retired key that only vouches for old releases); every file the page
#  gets is there; the checkers hold every key of the signers; check-flint-image.sh says "Good" on the folder; no release
#  or tag of that name exists yet. Then: a draft release (tag image-<version>
#  on --commit, not yet made), each file uploaded (the Windows checker as
#  Check.Flint.image.cmd, as GitHub names it), the draft read back (still a
#  draft, every file there with its size), every file downloaded again with
#  the token (a draft is private) and compared, and check-flint-image.sh run
#  on the downloaded files. If anything fails after the draft was made, the
#  draft is deleted again.
#
#  Needs: GH_TOKEN (contents: write), GITHUB_REPOSITORY (owner/name), curl,
#  jq, ssh-keygen, sha256sum. Room for the image three times beside DIR.
# =============================================================================
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)
FLINT=$(cd "$HERE/../.." && pwd -P)
API=${GITHUB_API_URL:-https://api.github.com}
REPO=${GITHUB_REPOSITORY:-Subterfugus/flint}
CHECKER="Check Flint image.cmd"
RUNNER_TEMP=${RUNNER_TEMP:-/tmp}
DRY=0 FOLDER="" NOTES="" TITLE="" COMMIT="" SIGNERS=$FLINT/config/release-signers
say() { printf 'publish-draft: %s\n' "$*"; }
die() { printf '::error::publish-draft: %s\n' "$*" >&2; exit 1; }
while [ $# -gt 0 ]; do
    case $1 in
        --dry-run) DRY=1 ;;
        --folder)  FOLDER=$(realpath -e -- "${2:?}"); shift ;;
        --notes)   NOTES=$(realpath -e -- "${2:?}"); shift ;;
        --title)   TITLE=${2:?}; shift ;;
        --commit)  COMMIT=${2:?}; shift ;;
        --signers) SIGNERS=$(realpath -e -- "${2:?}"); shift ;;
        -h|--help) sed -n '3,/^# =====/p' "$0" | sed '$d; s/^# \{0,1\}//'; exit 0 ;;
        *) die "unknown: $1 (see --help)" ;;
    esac
    shift
done
[ -n "$FOLDER" ] && [ -n "$NOTES" ] && [ -n "$TITLE" ] && [ -n "$COMMIT" ] || die "--folder, --notes, --title and --commit are needed"
[[ $COMMIT =~ ^[0-9a-f]{40}$ ]] || die "--commit must be a full commit name"
[ "$DRY" = 1 ] || [ -n "${GH_TOKEN:-}" ] || die "GH_TOKEN is missing"
STEM=$(basename "$FOLDER")
M=$FOLDER/$STEM.manifest
value() { sed -n "s/^$1=//p" "$M" | head -n 1; }
sha() { sha256sum -- "$1" | cut -c1-64; }

# --- What is to be published -------------------------------------------------------------
[ -f "$M" ] && [ "$(head -n 1 "$M")" = "flint-image-manifest 1" ] || die "$M isn't a Flint manifest"
VERSION=$(value version)
[ "$STEM" = "flint-$VERSION" ] && [ "$(value channel)" = release ] || die "$STEM is not a release"
case "$COMMIT" in "$(value git)"*) ;; *) die "the image was built from $(value git), not from $COMMIT" ;; esac
TAG=image-$VERSION
KEYS=$(sed -n '/^[[:space:]]*#/d; s/^\(flint-release[[:space:]].*ssh-rsa [A-Za-z0-9+\/=]*\).*/\1/p' "$SIGNERS")
[ -n "$KEYS" ] || die "$SIGNERS holds no key"
CURRENT=$(tail -n 1 <<<"$KEYS")
CURRENT_FILE=$(mktemp)
printf '%s\n' "$CURRENT" > "$CURRENT_FILE"
signed_by_current=1
ssh-keygen -Y verify -f "$CURRENT_FILE" -I flint-release -n flint-image -s "$M.sig" < "$M" >/dev/null || signed_by_current=0
rm -f -- "$CURRENT_FILE"
if [ "$signed_by_current" = 0 ]; then
    ssh-keygen -Y verify -f "$SIGNERS" -I flint-release -n flint-image -s "$M.sig" < "$M" >/dev/null 2>&1 \
        && die "$STEM.manifest.sig is signed by an OLD key in $SIGNERS, not by the current one (its last key line). A new release is signed with the current key only."
    die "$STEM.manifest.sig is not a signature by the current key in $SIGNERS"
fi
fpr=$(sed 's/.*ssh-rsa //' <<<"$CURRENT" | base64 -d | sha256sum | cut -c1-64 | tr a-f A-F | sed 's/..../& /g; s/ $//')
say "$STEM: signed by the current key in ${SIGNERS#"$FLINT"/} (fingerprint ${fpr:0:39} / ${fpr:40:39}); built from $COMMIT"
# name on disk -> name on the page
declare -a FILES=() NAMES=()
while read -r part _; do FILES+=("$part"); NAMES+=("$part"); done < <(sed -n 's/^part=//p' "$M")
[ "${#FILES[@]}" -gt 0 ] || die "the manifest lists no parts"
for f in "$STEM.manifest" "$STEM.manifest.sig" "$STEM.bom.tsv" "$CHECKER" check-flint-image.sh flint-card.html; do
    FILES+=("$f"); NAMES+=("${f// /.}")
done
missing=""
for f in "${FILES[@]}"; do
    [ -f "$FOLDER/$f" ] || missing="$missing $f"
done
if [ "$DRY" = 1 ]; then
    for f in $missing; do case $f in *.img.zst.[0-9][0-9][0-9]) ;; *) die "$f is missing from $FOLDER" ;; esac; done
else
    [ -z "$missing" ] || die "missing from $FOLDER:$missing"
fi
while read -r key; do
    for f in check-flint-image.sh "$CHECKER"; do
        grep -qF -- "$key" "$FOLDER/$f" || die "$f doesn't hold every key in $SIGNERS"
    done
done <<<"$KEYS"

# Is it the newest? GitHub's "latest" shows the newest published release; a newer
# version than every other one keeps that order.
api() { curl -fsS -H "Authorization: Bearer ${GH_TOKEN:-}" -H 'Accept: application/vnd.github+json' \
            -H 'X-GitHub-Api-Version: 2022-11-28' "$@"; }
pages() {   # every release, drafts included where the token may see them
    local page=1 got
    while :; do
        got=$(api "$API/repos/$REPO/releases?per_page=100&page=$page") || return 1
        [ "$(jq length <<<"$got")" -gt 0 ] || break
        jq -r '.[] | [.tag_name, (.draft | tostring)] | @tsv' <<<"$got"
        page=$((page + 1))
    done
}
if [ -n "${GH_TOKEN:-}" ]; then
    RELEASES=$(pages) || die "GitHub's list of releases couldn't be read"
    if grep -q "^$TAG	" <<<"$RELEASES"; then die "a release named $TAG exists already (maybe a draft): nothing was changed"; fi
    if api -o /dev/null "$API/repos/$REPO/git/ref/tags/$TAG" 2>/dev/null; then die "the tag $TAG exists already: nothing was changed"; fi
    newer=$(cut -f1 <<<"$RELEASES" | sed -n 's/^image-\([0-9]\{8\}-[0-9]\{6\}\)$/\1/p' | sort | tail -n 1)
    [ -z "$newer" ] || [[ $newer < $VERSION ]] || die "there is a newer release already (image-$newer)"
    say "no release or tag $TAG yet"
else
    say "(no token: GitHub's releases weren't looked at)"
fi

if [ "$DRY" = 1 ]; then
    say "DRY RUN: would make a DRAFT release \"$TITLE\", tag $TAG on $COMMIT, with:"
    for i in "${!FILES[@]}"; do
        if [ -f "$FOLDER/${FILES[$i]}" ]; then size=$(stat -c %s "$FOLDER/${FILES[$i]}"); else size="(not on this machine)"; fi
        printf '    %-44s %s\n' "${NAMES[$i]}" "$size"
    done
    say "DRY RUN: and its text ($(wc -l < "$NOTES") lines, see the step summary). Nothing was changed on GitHub."
    exit 0
fi

# --- The checker on the folder, as a person's PC would run it --------------------------------
say "checking the folder with check-flint-image.sh"
(cd "$FOLDER" && bash ./check-flint-image.sh) | tee "$RUNNER_TEMP/check-local.txt"
grep -q "Good: signed Flint release $VERSION" "$RUNNER_TEMP/check-local.txt" || die "check-flint-image.sh didn't say Good"
rm -f -- "${FOLDER:?}/$(value file)"         # (the joined file; only the parts go up)

# --- The draft ------------------------------------------------------------------------------------
ID=""
gone() {
    local status=$?
    if [ "$status" != 0 ] && [ -n "$ID" ]; then
        printf '::error::publish-draft: something failed after the draft was made; deleting the draft again\n' >&2
        api -X DELETE "$API/repos/$REPO/releases/$ID" >/dev/null || echo "::error::the draft $ID could not be deleted: delete it by hand"
    fi
    exit "$status"
}
trap gone EXIT
body=$(jq -n --arg tag "$TAG" --arg commit "$COMMIT" --arg name "$TITLE" --rawfile body "$NOTES" \
    '{tag_name: $tag, target_commitish: $commit, name: $name, body: $body, draft: true, prerelease: false}')
made=$(api -X POST "$API/repos/$REPO/releases" -d "$body") || die "GitHub refused to make the draft"
ID=$(jq -r .id <<<"$made")
UPLOAD=$(jq -r .upload_url <<<"$made" | sed 's/{.*}$//')
PAGE=$(jq -r .html_url <<<"$made")
[ "$(jq -r .draft <<<"$made")" = true ] || die "GitHub made something that is not a draft"
say "draft made: $PAGE"

for i in "${!FILES[@]}"; do
    file=$FOLDER/${FILES[$i]} name=${NAMES[$i]}
    for try in 1 2 3; do
        say "uploading $name ($(stat -c %s "$file") bytes), try $try"
        if curl -fsS --retry 0 -X POST -T "$file" -H "Authorization: Bearer $GH_TOKEN" \
                -H 'Content-Type: application/octet-stream' -H 'Accept: application/vnd.github+json' \
                "$UPLOAD?name=$name" -o "$RUNNER_TEMP/uploaded.json"; then
            [ "$(jq -r .size "$RUNNER_TEMP/uploaded.json")" = "$(stat -c %s "$file")" ] && break
        fi
        # A half upload can stay behind as an asset of that name: remove it, then again.
        api "$API/repos/$REPO/releases/$ID/assets?per_page=100" \
            | jq -r --arg n "$name" '.[] | select(.name == $n) | .id' \
            | while read -r old; do api -X DELETE "$API/repos/$REPO/releases/assets/$old" >/dev/null || true; done
        [ "$try" != 3 ] || die "$name could not be uploaded"
        sleep 20
    done
done

# --- Read it back ---------------------------------------------------------------------------------
now=$(api "$API/repos/$REPO/releases/$ID")
[ "$(jq -r .draft <<<"$now")" = true ] || die "the release is not a draft any more"
[ "$(jq '.assets | length' <<<"$now")" = "${#FILES[@]}" ] || die "the draft has $(jq '.assets | length' <<<"$now") files, not ${#FILES[@]}"
DL=$(dirname "$FOLDER")/downloaded-$STEM      # (beside it: room for the image twice)
rm -rf "$DL" && mkdir -p "$DL"
for i in "${!FILES[@]}"; do
    name=${NAMES[$i]}
    asset=$(jq -r --arg n "$name" '.assets[] | select(.name == $n) | .id' <<<"$now")
    [ -n "$asset" ] || die "$name is not on the draft"
    say "downloading $name again"
    curl -fsSL --retry 3 -H "Authorization: Bearer $GH_TOKEN" -H 'Accept: application/octet-stream' \
        "$API/repos/$REPO/releases/assets/$asset" -o "$DL/$name"
    [ "$(sha "$DL/$name")" = "$(sha "$FOLDER/${FILES[$i]}")" ] || die "$name came back different"
done
say "checking the downloaded files with check-flint-image.sh, as a person's PC would"
(cd "$DL" && bash ./check-flint-image.sh) | tee "$RUNNER_TEMP/check-downloaded.txt"
grep -q "Good: signed Flint release $VERSION" "$RUNNER_TEMP/check-downloaded.txt" \
    || die "check-flint-image.sh didn't say Good on the downloaded files"
rm -rf -- "${DL:?}"
trap - EXIT
say "DONE: the draft is ready, and still a draft: $PAGE"
echo "DRAFT_URL=$PAGE" >> "${GITHUB_OUTPUT:-/dev/null}"
