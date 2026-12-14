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
would still scrub the exposed one, but the question is moot now: **the token was rotated at the provider
on 2026-12-14**, before the renewal that would have exercised it - see §"The Cloudflare rotation, as
performed" below.
To rotate it, the steps are §"To rotate a credential" above; the order matters because this credential
feeds a live renewal. **Identifying it at the provider:** it is an API Token, not a Global API Key -
established by asking it, because its own permissions do not let it read token records
(`/user/tokens/detail` -> 400). `GET /user/tokens/verify` returns `success: true`, `status: active`, and an `id`
field - for that token `6f8bd70f9c087312cbc0e659223bbea9`. **Do not identify a token by that id.** The
API reference calls the field a "Token identifier tag", but measured the same day: the replacement token
(length 53, fingerprint `4505a6a2a5`) returns the *same* `id`, so the value cannot distinguish one token
from another and cannot be matched to a row in the dashboard. Identifying a token from a machine means
**length + `sha256[:12]` of the value**, cross-read against the dashboard's own "last used" timestamp;
nothing in this repository records the value itself.

(How *not* to measure this: `git grep '<token-shaped>' $(git rev-list --all)` prints each hit prefixed
with the commit SHA, so a 30+ character pattern counts the SHAs themselves as values. The count above
came from `git show <commit>:<file>` per commit instead.)

## The Cloudflare rotation, as performed (2026-12-14)

Identifiers only, no values: the retired token was length **40**, `sha256[:12] = 927e86f91d`; the
replacement is length **53**, `sha256[:12] = 4505a6a2a5`. Each lived only in the live object and the
gitignored `definitions/secrets/cloudflare-api-token-secret.yml` (`stringData.api-token`); neither appears
in any tracked file (`git grep -lE 'cfut_[A-Za-z0-9]{10,}|ghp_[A-Za-z0-9]{10,}' $(git rev-list --all)`
prints nothing - the pattern also matches the SHAs, which is why the count in §above came from trees).

The order, and the check at each step:

| Step | Check | Measured |
| --- | --- | --- |
| provider: create the replacement | `GET /user/tokens/verify` | `success: true`, `status: active` |
| provider: revoke the old one | same call against the value still in the live Secret | `HTTP 401` - already revoked when I read it |
| rewrite the gitignored manifest, `kubectl apply -f` | `get secret -o json`, decode, fingerprint | fingerprint `927e86f91d → 4505a6a2a5`, length 40 → 53 |
| can it still do DNS-01? | `GET /zones`, then `POST` and `DELETE` of a TXT at `_acme-challenge.k8s` | visible zone: `alexraustin.com` (`048e9cce72e9…`) - the zone `definitions/cert-manager/dashboard-certificate.yml` needs (`dnsNames: [k8s.alexraustin.com]`); write and delete both `success: true`, record deleted again afterwards |
| did anything break? | `get clusterissuer`, `get certificate` | `letsencrypt-prod  Ready=True`; `kubernetes-dashboard-certs  Ready=True`, `notAfter 2027-01-28` |

Two things the check surfaced, neither a break today:

- The replacement is **narrower** than the one it replaced. It sees one zone (`GET /zones` → 1), no
  account (`GET /accounts` → `count: 0`), and `/user` answers `403 code 9109`. The old token's policy
  covered `zone.*`. This Certificate only needs `alexraustin.com`, so DNS-01 works - but a certificate for
  any other zone would fail at the challenge, and that failure would look like a cert-manager problem
  rather than a permission one.
- The zone holds **five** stale TXT records at `_acme-challenge.k8s.alexraustin.com`
  (`GET /zones/<id>/dns_records?name=…&type=TXT` → 5). They do not block validation - Let's Encrypt
  accepts the expected value among several - but they are leftovers from earlier challenges and are worth
  deleting.

Renewal timing, re-read rather than inherited from the note above: the Certificate's `notAfter` is
2027-01-28 and cert-manager asks to renew a third of the lifetime ahead of that, so the next DNS-01
challenge lands near **2026-12-29**. The credential is in place before it.

## The ghcr pull credential, as rotated (2026-12-14)

All three `ghcr-secret` objects were updated **in place** on 2026-12-14 to a classic PAT created that day
for read-only package access. `definitions/secrets/ghcr-secret.yml` and the three live objects
(`discord-bots`, `minecraft`, `web-services`) now hold the **same** credential. It is identified here by
GitHub's own display form - the last four characters, `f62u` - and by `sha256[:12]` over the PAT bytes,
`d35ab9e307ee`; the value itself is never written into this repository.

What was measured after the change, in that order:

- With that credential, `GET https://ghcr.io/token?scope=repository:<pkg>:pull` mints a scoped token for
  both private packages the cluster names - `araustin01/smplive-bot` and `araustin01/mir-registry`
  (HTTP 200 for each). That is the registry protocol path, not the kubelet path.
- The kubelet path, which is the one that matters: a `restart=Never` pod in `discord-bots` with
  `imagePullPolicy: Always` and `imagePullSecrets: [ghcr-secret]`, pulling
  `ghcr.io/araustin01/smplive-bot:latest`, reached **Succeeded** and printed the expected line. Its status
  was read **before** the pod was deleted; the pod is gone.
- No other registry credential exists on this cluster: `get secrets -A` returns exactly three
  `kubernetes.io/dockerconfigjson` Secrets - the three named above, all identical - **no** ServiceAccount
  declares `imagePullSecrets`, and the only workload that does is `discord-bots/smplive-deployment`.
  `web-services/pds` pulls a public image and needs no credential at all.

Two cautions this file previously lacked, both of which caused a wrong claim on 2026-12-14:

- A Secret object's **creation timestamp says nothing about the credential's age.** `apply` rewrites the
  `data` in place, so `creationTimestamp: 2024-12-06` sat on top of a token created in December 2026.
  Never date a token from the object that holds it - read the token, or ask.
- The credential that this one replaced is not recorded anywhere, by design, so its revocation cannot be
  re-tested from this box. What can be measured is that nothing on this cluster references any pull
  credential other than `…f62u`, and that one works.

The host's **push** credential is separate, lives outside this repository, and is covered in
`notes/workflow.md`.

## Not this rule

`definitions/configs/` is gitignored by the same line and holds env and ConfigMap values that are not
credentials but do not belong in a public history either. And `definitions/secrets/` is not a backup:
it is a directory on one host. Anything whose loss would hurt belongs wherever this machine is backed
up.
