# Secrets in this repository

**Rule: a manifest that carries a credential belongs in `definitions/secrets/`, and nothing under that
directory is committed.** `.gitignore` lists `definitions/secrets` and `definitions/configs` for this
reason. The check on the rule: `git ls-files | xargs grep -l "kind: Secret"` must print nothing.

Why this shape: the tree describes a live cluster and is edited over ssh, so a credential committed
here is readable from every clone and stays in git history forever - rotating the value does not
remove it from the archive. The file stays on disk, so applying it is still one command, and stays out
of version control, so the value is not published.

## What is on this cluster

| file, untracked | object | namespace | consumed by | credential | measured 2026-12-14 |
|---|---|---|---|---|---|
| `definitions/secrets/ghcr-secret.yml` | `Secret/ghcr-secret` (dockerconfigjson) | `discord-bots`, `minecraft`, `web-services` | `imagePullSecrets` in `definitions/deployments/smplive-deployment.yml`, `alexraustin-deployment.yml`, `minecraft/smp-deployment.yml`, `minecraft/our-deployment.yml`, `minecraft/plus-deployment.yml` | GitHub classic PAT, account `araustin01` | objects created 2024-12-06 (twice) and 2025-02-12; `web-services` holds the Secret but its live pods declare no `imagePullSecrets` |
| `definitions/cert-manager/cloudflare-api-token-secret.yml` | `Secret/cloudflare-api-token-secret` | `cert-manager` | `solvers[0].dns01.cloudflare.apiTokenSecretRef` in `definitions/cert-manager/cluster-issuer.yml` | Cloudflare API token | object created 2025-12-22; **still tracked in git, and still the only tracked file that declares a Secret** |

That last row is the exception to the rule, and it is a known one: `definitions/cert-manager/` is
root-owned (`drwxr-xr-x root root`), so the move to `definitions/secrets/` is an unlink that a normal
user cannot do. To clear it:
`sudo chown -R araustin:araustin /shared/kubernetes/definitions/cert-manager`, then move the file and
commit the deletion. Until then, `git grep -l api-token` finds a live token in history.

The ghcr file deliberately carries no `namespace:` key: one file, applied into each namespace with
`microk8s kubectl apply -n <ns> -f`.

## To rotate a credential

1. Edit the file in place under `definitions/secrets/`. Do not commit it, and do not move it back.
2. Apply it: `microk8s kubectl apply -n <ns> -f definitions/secrets/<file>` - once per namespace for
   the ghcr file.
3. Verify the object changed before claiming the rotation worked:
   - pull Secret - read it back: `microk8s kubectl -n discord-bots get secret ghcr-secret -o
     jsonpath="{.data.\.dockerconfigjson}" | base64 -d`. A pull only happens when a pod starts;
     `smplive-deployment` is `imagePullPolicy: Always`, so `rollout restart` is the honest test - it
     restarts the bot, so that is an operator call.
   - `cloudflare-api-token-secret` - `microk8s kubectl -n cert-manager get clusterissuer
     letsencrypt-prod -o wide` should report Ready=True. Certificates here carry 15-year lifetimes
     (D30 in the Estuary plan), so no renewal is scheduled; the token matters at the next issuance.
4. Revoking the old value at the provider is a separate act, and it opens a window: any pod that has
   to pull between the revoke and step 2 fails. Measured consumers today: `smplive-deployment`
   (Always, `ghcr.io/araustin01/smplive-bot:latest`) and nothing else running - the minecraft and
   `alexraustin-com` manifests that reference the Secret are not deployed, and the only other ghcr
   image on the node (`web-services/pds`, `ghcr.io/bluesky-social/pds:0.4.5027`) is public, pinned,
   and declares no pull Secret.

## Not this rule

`definitions/configs/` is gitignored by the same line and holds env and ConfigMap values that are not
credentials but do not belong in a public history either. And `definitions/secrets/` is not a backup:
it is a directory on one host. Anything whose loss would hurt belongs wherever this machine is backed
up.
