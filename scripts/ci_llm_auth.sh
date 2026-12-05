# Sourced by the GitHub workflows before a run. Picks how the LLM steps authenticate and sets LLM_AUTH:
#   wif   keyless: a GitHub OIDC token exchanged through an Anthropic workload identity federation rule
#   key   the ANTHROPIC_API_KEY secret (fallback)
#   none  neither works; the run should use --no-llm
#
# Inputs (job env): WIF_RULE_ID, WIF_ORG_ID, WIF_SERVICE_ACCOUNT_ID, WIF_WORKSPACE_ID (repository variables),
# API_KEY_SECRET (the ANTHROPIC_API_KEY secret). The job needs `permissions: id-token: write` for wif.

# An API key, even an empty one, overrides federation in the SDK, so start with neither set.
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN
LLM_AUTH=none

_llm_check() {
  # A free call that proves the credentials work before hours of pipeline time are spent.
  python -c "import anthropic; anthropic.Anthropic().models.list(limit=1)" >/dev/null 2>"$RUNNER_TEMP/llm_auth.err"
}

_oidc_fetch() {
  curl -sSf -H "Authorization: Bearer $ACTIONS_ID_TOKEN_REQUEST_TOKEN" \
    "$ACTIONS_ID_TOKEN_REQUEST_URL&audience=https://api.anthropic.com" \
    | jq -r .value > "$ANTHROPIC_IDENTITY_TOKEN_FILE.tmp" \
    && mv "$ANTHROPIC_IDENTITY_TOKEN_FILE.tmp" "$ANTHROPIC_IDENTITY_TOKEN_FILE"
}

# Pasted IDs often carry stray spaces or newlines.
_trim() { printf '%s' "$1" | tr -d '[:space:]'; }
WIF_RULE_ID=$(_trim "$WIF_RULE_ID"); WIF_ORG_ID=$(_trim "$WIF_ORG_ID")
WIF_SERVICE_ACCOUNT_ID=$(_trim "$WIF_SERVICE_ACCOUNT_ID"); WIF_WORKSPACE_ID=$(_trim "$WIF_WORKSPACE_ID")
# Pull the ID out of a pasted line such as `"fdrl_..."` or `Rule ID: fdrl_...`.
_pick() { local id; id=$(printf '%s' "$1" | grep -oE "$2[A-Za-z0-9_-]+" | head -1); printf '%s' "${id:-$1}"; }
WIF_RULE_ID=$(_pick "$WIF_RULE_ID" fdrl_); WIF_SERVICE_ACCOUNT_ID=$(_pick "$WIF_SERVICE_ACCOUNT_ID" svac_)
WIF_ORG_ID=$(_pick "$WIF_ORG_ID" '[0-9a-fA-F]{8}-[0-9a-fA-F-]{27}'); WIF_ORG_ID=${WIF_ORG_ID//\"/}
# Show only the first 5 characters (the ID type, e.g. svac_ or fdis_) so a wrong paste is easy to spot.
case "$WIF_RULE_ID" in ""|fdrl_*) ;; *) echo "::warning::ANTHROPIC_FEDERATION_RULE_ID should start with fdrl_ (the rule's ID); it starts with '${WIF_RULE_ID:0:5}' and has ${#WIF_RULE_ID} characters";; esac
case "$WIF_SERVICE_ACCOUNT_ID" in ""|svac_*) ;; *) echo "::warning::ANTHROPIC_SERVICE_ACCOUNT_ID should start with svac_";; esac

if [ -n "$WIF_RULE_ID" ] && [ -n "$WIF_ORG_ID" ]; then
  if [ -z "$ACTIONS_ID_TOKEN_REQUEST_URL" ]; then
    echo "::warning::Workload identity is configured but this job cannot request an OIDC token (id-token: write missing)"
  else
    export ANTHROPIC_FEDERATION_RULE_ID="$WIF_RULE_ID" ANTHROPIC_ORGANIZATION_ID="$WIF_ORG_ID"
    [ -n "$WIF_SERVICE_ACCOUNT_ID" ] && export ANTHROPIC_SERVICE_ACCOUNT_ID="$WIF_SERVICE_ACCOUNT_ID"
    [ -n "$WIF_WORKSPACE_ID" ] && export ANTHROPIC_WORKSPACE_ID="$WIF_WORKSPACE_ID"
    export ANTHROPIC_IDENTITY_TOKEN_FILE="$RUNNER_TEMP/anthropic-oidc.jwt"
    if _oidc_fetch && _llm_check; then
      LLM_AUTH=wif
      # GitHub's OIDC token lasts about 5 minutes and the SDK rereads the file on every exchange,
      # so keep it fresh for the length of the run.
      ( while sleep 240; do _oidc_fetch || true; done ) >/dev/null 2>&1 &
      echo "LLM auth: workload identity federation (rule ${WIF_RULE_ID:0:9}..., ref $GITHUB_REF)"
    else
      echo "::warning::Workload identity exchange failed: $(grep -E 'Error|error' "$RUNNER_TEMP/llm_auth.err" 2>/dev/null | tail -1 | cut -c1-1200)"
      # The token's public claims are what the federation rule is matched against.
      python - "$ANTHROPIC_IDENTITY_TOKEN_FILE" <<'PY' || true
import base64, json, sys
part = open(sys.argv[1]).read().strip().split(".")[1]
claims = json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))
for k in ("iss", "aud", "sub", "ref", "repository", "event_name"):
    print(f"GitHub token {k}: {claims.get(k)}")
PY
      unset ANTHROPIC_FEDERATION_RULE_ID ANTHROPIC_ORGANIZATION_ID ANTHROPIC_SERVICE_ACCOUNT_ID \
            ANTHROPIC_WORKSPACE_ID ANTHROPIC_IDENTITY_TOKEN_FILE
    fi
  fi
fi

if [ "$LLM_AUTH" = none ] && [ -n "$API_KEY_SECRET" ]; then
  export ANTHROPIC_API_KEY="$API_KEY_SECRET"
  if _llm_check; then
    LLM_AUTH=key
    echo "LLM auth: ANTHROPIC_API_KEY secret"
  else
    echo "::warning::ANTHROPIC_API_KEY was rejected: $(tail -c 400 "$RUNNER_TEMP/llm_auth.err" 2>/dev/null)"
    unset ANTHROPIC_API_KEY
  fi
fi

[ "$LLM_AUTH" = none ] && echo "::warning::No working Anthropic credentials; running without the LLM steps"
unset API_KEY_SECRET
