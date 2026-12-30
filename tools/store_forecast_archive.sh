#!/usr/bin/env bash
set -euo pipefail

archive=$1
month=$2
tag="forecast-archive-$month"
name=$(basename "$archive")
repo="/repos/$GH_REPO"
releases=$(gh api --paginate --slurp "$repo/releases?per_page=100")
release_id=$(jq -r --arg tag "$tag" 'flatten | map(select(.tag_name == $tag))[0].id // empty' <<< "$releases")
if [[ -z "$release_id" ]]; then
  release_id=$(gh api --method POST "$repo/releases"     -f tag_name="$tag" -f target_commitish="$GITHUB_SHA"     -f name="As-issued experimental forecasts $month"     -f body="UTC cycle bundles contain the published forecast and its issuance, provenance, and integrity manifest. Experimental, unvalidated research guidance."     -F draft=true -F prerelease=true --jq .id)
fi

# Upload to a draft so the completed monthly archive can be published even
# in repositories that enforce asset immutability on published releases.
if ! gh api --method POST "https://uploads.github.com$repo/releases/$release_id/assets?name=$name"   -H 'Content-Type: application/gzip' --input "$archive" --jq .name; then
  digest="sha256:$(sha256sum "$archive" | cut -d ' ' -f1)"
  gh api --paginate --slurp "$repo/releases/$release_id/assets?per_page=100" |
    jq -e --arg name "$name" --arg digest "$digest"       'flatten | any(.name == $name and .digest == $digest)' >/dev/null
fi

while read -r prior_release; do
  gh api --method PATCH "$repo/releases/$prior_release" -F draft=false -F prerelease=true --jq .html_url
done < <(jq -r --arg tag "$tag" 'flatten[] |
  select(.draft and (.tag_name | test("^forecast-archive-[0-9]{4}-[0-9]{2}$")) and .tag_name < $tag) | .id' <<< "$releases")
