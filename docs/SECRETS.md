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
| `definitions/secrets/cloudflare-api-token-secret.yml` | `Secret/cloudflare-api-token-secret` (key `api-token`) | `cert-manager` | `solvers[0].dns01.cloudflare.apiTokenSecretRef` in `definitions/cert-manager/cluster-issuer.yml` | Cloudflare API token | object created 2025-12-22; untracked since 2026-12-14 (`a65f304`). File value == live value (len 40, `sha256[:12]` `927e86f91d`); Cloudflare `GET /user/tokens/verify` -> `success: true`, token id `6f8bd70f9c087312cbc0e659223bbea9`, `status: active` |

There **was** one exception to the rule, in `definitions/cert-manager/`; it is closed. That directory is
root-owned (`drwxr-xr-x root root`), so moving the file out of it was an unlink a normal user could not
do until `sudo chown -R araustin:araustin /shared/kubernetes/definitions/cert-manager` was run once.
The file now sits in `definitions/secrets/`, `a65f304` removed it from tracking, and no tracked manifest
declares a Secret - `git ls-files '*.yml' '*.yaml' | xargs grep -l "kind: *Secret"` prints nothing
(measured 2026-12-14; grep exit 123 = no match). The value is still in git **history**, which is a
different problem, handled below.

The ghcr file deliberately carries no `namespace:` key: one file, applied into each namespace with
`microk8s kubectl apply -n <ns> -f`.

## To rotate a credential

1. Edit the file in place under `definitions/secrets/`. Do not commit it.
   (There used to be one exception, `definitions/cert-manager/cloudflare-api-token-secret.yml`. It moved
   into this directory on 2026-12-14 once the directory was writable; the live object was never touched,
   and no tracked manifest declares a Secret now. Scope the pattern to manifests when you check, or the
   rule matches this document's own prose:
   `git ls-files '*.yml' '*.yaml' | xargs grep -l "kind: *Secret"`.)
2. Apply it: `microk8s kubectl apply -n <ns> -f definitions/secrets/<file>` - once per namespace for
   the ghcr file.
3. Verify the object changed before claiming the rotation worked:
   - pull Secret - read it back and compare a hash of the credential with the old one, so that kubectl's
     `configured` is not mistaken for "carries the new value":
     `microk8s kubectl -n discord-bots get secret ghcr-secret -o jsonpath="{.data.\.dockerconfigjson}"
     | base64 -d`. A pull only happens when a pod starts, and `rollout restart` of `smplive-deployment`
     interrupts the bot. The cheap honest test is a throwaway pod in the namespace you care about:
     `microk8s kubectl -n <ns> run pull-test --image=<a private image that namespace may pull>
     --image-pull-policy=Always --restart=Never --overrides='{"spec":{"imagePullSecrets":[{"name":"ghcr-secret"}]}}' -- true`
     then read `Succeeded` from its status and delete it. Done for all three namespaces on 2026-12-14.
     Do not conclude anything from a hand-rolled `GET https://ghcr.io/v2/...`: the registry accepts that
     only with a Bearer token minted at `https://ghcr.io/token?service=ghcr.io`, and that exchange began
     returning 401 for a credential that was pulling fine in the same minute (`api.github.com/user` 200,
     a `restart=Never` pod with `imagePullPolicy: Always` reaching `Succeeded`). Measured 2026-12-14.
     The pod is the check; the raw registry call is not.
   - `cloudflare-api-token-secret` - `microk8s kubectl get clusterissuer letsencrypt-prod -o
     jsonpath="{.status}"` should report Ready=True. This credential is not dormant; measured 2026-12-14:
     `kube-system/kubernetes-dashboard-certs` (CN `k8s.alexraustin.com`) names this ClusterIssuer, the
     issuer's solver is `dns01.cloudflare` reading this Secret, and the Certificate's measured validity is
     2026-10-30 to 2027-01-28, so cert-manager tries to renew near 2026-12-29. A revoked token fails
     that renewal quietly; the Certificate only becomes a visible problem on 2027-01-28.
4. Revoking the old value at the provider is a separate act, and it opens a window: any pod that has
   to pull between the revoke and step 2 fails. Measured consumers today: `smplive-deployment`
   (Always, `ghcr.io/araustin01/smplive-bot:latest`) and nothing else running - the minecraft and
   `alexraustin-com` manifests that reference the Secret are not deployed, and the only other ghcr
   image on the node (`web-services/pds`, `ghcr.io/bluesky-social/pds:0.4.5027`) is public, pinned,
   and declares no pull Secret.

## What history already exposes

This repository is **public** - now at `github.com/araustin01/mir-cluster` (renamed from `mir-registry`
on 2026-12-14; the old URL 301s) - and it answers anonymously over both the web URL and
`info/refs?service=git-upload-pack`. Walking every revision that touched
`definitions/cert-manager/cloudflare-api-token-secret.yml` and decoding the value in each: the file was
**added** in `e11dc8f` (2026-03-11) already carrying this same value, unchanged at `4c6ee04`
(2026-10-06), removed from tracking by `a65f304` (2026-12-14). One value, public since 2026-03-11. (An
earlier note of mine dated the introducing commit to `4c6ee04`; that was the *later* touch, not the
first - seven months of difference.) The ghcr pull token was never committed: no `ghp_` value appears
in any revision; it has only ever lived in the live object and the gitignored file.

The file is untracked as of 2026-12-14, so a rotated value stays out of history. `git filter-repo`
would scrub the existing one; rotating the token at Cloudflare makes the question moot, and the renewal
near 2026-12-29 means that is not hypothetical.
To rotate it, the steps are §"To rotate a credential" above; the order matters because this credential
feeds a live renewal. **Identifying it at the provider:** it is an API Token, not a Global API Key -
established by asking it, because its own permissions do not let it read token records
(`/user/tokens/detail` -> 400). `GET /user/tokens/verify` returns `success: true` with
`id: 6f8bd70f9c087312cbc0e659223bbea9`, `status: active`; that id is what appears in the dashboard's
per-token URL, so `dash.cloudflare.com/profile/api-tokens` can be matched by id rather than by name.
Secondary identifiers: length 40 and fingerprint `sha256[:12] = 927e86f91d`. Nothing in this repository
records the value itself.

(How *not* to measure this: `git grep '<token-shaped>' $(git rev-list --all)` prints each hit prefixed
with the commit SHA, so a 30+ character pattern counts the SHAs themselves as values. The count above
came from `git show <commit>:<file>` per commit instead.)

## Not this rule

`definitions/configs/` is gitignored by the same line and holds env and ConfigMap values that are not
credentials but do not belong in a public history either. And `definitions/secrets/` is not a backup:
it is a directory on one host. Anything whose loss would hurt belongs wherever this machine is backed
up.
