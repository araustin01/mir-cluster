# mir-cluster

Cluster configuration for one machine: the desktop at `10.0.0.147`, running a single-node microk8s
(v1.31.14 on Ubuntu 22.04.5). Everything under `definitions/` is applied by hand with
`microk8s kubectl`. There is no CI and no GitOps controller here - nothing in this repository applies
itself.

The LLM control plane these services feed is specified in the `estuary` repository (`docs/PLAN.md`).
Its `svc:cluster` tickets land in this tree; decisions about *this* repository and its workloads
belong in this repository, not there - one decision, one place, by file path
(`estuary/docs/decisions/ADR-0008-repository-per-service.md`).

## Name

The repository is **`github.com/araustin01/mir-cluster`**. The operator renamed it from `mir-registry` on
2026-12-14; measured the same day, `https://github.com/araustin01/mir-registry` answers
`301 -> /araustin01/mir-cluster`, `https://github.com/araustin01/mir-cluster` answers `200`, and the API
reports `full_name: araustin01/mir-cluster`, `private: false`, `default_branch: master`. This working
tree's remote was updated to match:

```bash
git remote set-url origin git@github.com:araustin01/mir-cluster.git   # then: git ls-remote --heads origin
```

**The container images keep the old name, and that is not drift.** They live in the ghcr *package*
`ghcr.io/araustin01/mir-registry`, which is a registry path rather than a repository: renaming a
repository does not rename a package, and the manifests and compose files name it. No package called
`mir-cluster` exists - with the pull credential, `GET /user/packages?package_type=container` returns
exactly four container packages for the account (`toxic-git-agent`, `alexraustin-com`, `mir-registry`,
`smplive-bot`), measured before and after the rename on 2026-12-14.

So: `mir-registry` inside an `image:` line is the package; `mir-cluster` in a URL is this repository.

### The working-tree path, and why it still says `kubernetes`

The rename moved the remote, not the directory. Four names now look alike and mean four different things,
each correct where it is used: **`mir-cluster`** is the repository, **`mir-registry`** is the ghcr package,
**`MIR-0`** is what `estuary`'s docs call this machine, and **`/shared/kubernetes`** is a directory whose
name describes the software rather than the project. Renaming the directory is deferred deliberately: it is
cheap but not free, and no measurement says it is needed yet. The cost, counted rather than imagined -
`grep -rn "/shared/kubernetes" --exclude-dir=.git` returns **1** hit here (a `sudo chown` note in
`docs/SECRETS.md`) and **2** in `estuary` (`docs/LABELS.md`, `docs/decisions/ADR-0008-*`); under
`definitions/` and `containers/` it returns **0**, so no manifest, script, or systemd unit depends on the
path. If it ever costs a real mistake, the move is `mv /shared/kubernetes /shared/cluster` plus those three
text edits. Do that before another machine's checkout joins the same history, so the change appears once.

## Reaching GitHub from this machine

A plain `git push`/`git fetch` over ssh cannot work for a normal user on this host, and the cause is the
host, not GitHub: `~/.ssh/known_hosts` is root-owned mode 700, so ssh stops with
`hostkeys_find_by_key_hostfile: ... Permission denied` then `Host key verification failed`, and the
root-owned `~/.ssh/config` pins `IdentityFile ~/.ssh/id_rsa`, which is also root-owned mode 700. The form
that reaches the remote is explicit about both:

```bash
GIT_SSH_COMMAND="ssh -i ~/.ssh/estuary_deploy_ed25519 -o IdentitiesOnly=yes \
  -o UserKnownHostsFile=$HOME/.ssh/known_hosts.github" git push origin HEAD
```

That key's **write** permission is a property of how the deploy key was created on GitHub - a deploy key
is read-only unless "Allow write access" was ticked - so it is checked by trying, and the outcome of each
attempt is recorded in the operations note for that day rather than assumed here. Anonymous read works
without any of this: `git ls-remote --heads https://github.com/araustin01/mir-cluster.git master`.


## How a change is made

```bash
microk8s kubectl apply --dry-run=client -f definitions/<dir>/<file>.yml   # shape only, no API call
microk8s kubectl diff          -f definitions/<dir>/<file>.yml           # what would change
microk8s kubectl apply         -f definitions/<dir>/<file>.yml
microk8s kubectl -n <ns> get <kind> <name> -o yaml                       # verify - always
```

Three rules this cluster taught me the hard way:

- `apply` rewrites **every** object a file declares, not only what changed. That is why no Secret lives
  in a tracked manifest: see `docs/SECRETS.md`.
- A `--dry-run=server` over a directory reports `namespaces "<ns>" not found` for every object in a
  namespace that does not exist yet, because a dry run does not persist the namespace. Use
  `--dry-run=client` first; the server dry run is only meaningful after the namespace exists. Measured
  2026-12-13, and it invalidated a validation step that used to be written in the ES-034 runbook.
- A `create`-ed `ClusterRole` needs delete + recreate to change its rules; `apply` reports `unchanged`.

## What is running

Measured 2026-12-14 by listing every object kind this repository declares against the live cluster. The
commands to re-derive every table on this page are at the bottom.

| Namespace | Workload | Image | Reached at |
| --- | --- | --- | --- |
| `discord-bots` | `smplive-deployment` | `ghcr.io/araustin01/smplive-bot:latest` (`imagePullPolicy: Always`) | nothing - the `smplive-service` declared here is not applied; the container mounts host `/usr/src/applications/bots/smplive/src` |
| `web-services` | `pds` | `ghcr.io/bluesky-social/pds:0.4.5027` (public image, version-pinned tag) | LoadBalancer `10.0.0.241` |
| `web-services` | `outline-server` | `quay.io/outline/shadowbox@sha256:545c...` | LoadBalancer `10.0.0.242` via `outline-proxy` |
| `alice` | `livesync-couchdb` | `couchdb:3.4.3` | LoadBalancer `10.0.0.243` - its three manifests are **staged in git and not committed** (2026-12-14) |
| `alice` | - (ollama is not running) | - | `ollama-service` NodePort still exists with nothing behind it; `ollama-pvc`/`ollama-pv` (20 GiB) stay Bound |
| `minecraft` | - (no Deployment runs) | `ghcr.io/araustin01/mir-registry:mc-smp`, built here | `plus-service` LoadBalancer `10.0.0.240:25567` holds the address with **no pods behind it** |
| `kube-system`, `metallb-system`, `cert-manager` | microk8s add-ons, MetalLB 0.13.3, cert-manager 1.13.3 | - | dashboard NodePort; pool `default` = `10.0.0.240-10.0.0.250`, 4 of 11 addresses held (`.240-.243`) |

Add-ons enabled: `cert-manager dashboard dns ha-cluster helm3 hostpath-storage metallb metrics-server`.
**`ingress` is disabled**, which is why no `Ingress` declared in this repository has any effect today.

TLS, measured 2026-12-14: one `Certificate` is live - `kube-system/kubernetes-dashboard-certs`
(CN `k8s.alexraustin.com`), issued by the ClusterIssuer `letsencrypt-prod` through a Cloudflare DNS-01
solver, valid **2026-10-30 → 2027-01-28**, so cert-manager attempts renewal near **2026-12-29**. That
renewal reads `cloudflare-api-token-secret`, so that token is a live dependency, not a dormant one.
This repository declares the same Certificate in `definitions/cert-manager/dashboard-certificate.yml`.

## Declared here, not applied

Measured 2026-12-14. Do not read this list as intent - some of it is retired, some is standby, and the
cluster is the authority on what runs.

| File | Object that is not in the cluster |
| --- | --- |
| `definitions/deployments/alexraustin-deployment.yml` | Deployment `web-services/nginx-deployment` |
| `definitions/services/alexraustin-nginx-service.yml` | Service `web-services/nginx-service` |
| `definitions/deployments/ollama-deployment.yml` | Deployments `alice/ollama-deployment`, `alice/ollama-client` |
| `definitions/deployments/minecraft/{smp,our,plus}-deployment.yml` | the three Minecraft Deployments |
| `definitions/services/minecraft/{smp,our}-service.yml` | two Minecraft Services (`plus-service` *is* applied) |
| `definitions/services/smplive-service.yml` | Service `discord-bots/smplive-service` |
| `definitions/cert-manager/dashboard-ingress.yml` | Ingress `default/dashboard-ingress` (the add-on is disabled anyway) |
| `definitions/namespaces/network-namespace.yml` | Namespace `network` |

## Drift between this repository and the cluster

Measured 2026-12-14. Each line is an observation, not a recommendation; several are the residue of work
that stopped, and only you know which.

- `ollama-pv`: the live object's hostPath is `/data/ollama`; `definitions/volumes/ollama-persistent-volume.yml`
  says `/var/lib/ollama/`. Applying that file would change what the volume means.
- `web-services/nginx-pvc` is `Lost`, while `nginx-pv` (Retain, hostPath `/var/www/alexraustin`) still
  names it as its claim. The host directory exists; nothing in the cluster serves it.
- `definitions/cert-manager/cluster-issuer.yml` has ACME email `araustincs@gmail.com`; the live
  `letsencrypt-prod` has `geeveloper@gmail.com` and is `Ready=True` with the dashboard Certificate
  hanging off it. Applying this file would change a working issuer's registration identity.
- The Minecraft manifests describe three servers with data under `/shared/minecraft/*`; no Deployment is
  running and only `plus-service` survives.
- `definitions/deployments/smplive-deployment.yml` mounts a host path instead of building an image, so
  the bot's source is not in this repository.

## Layout

```
definitions/
  namespaces/     Namespace objects - apply these before anything that uses them
  claims/         PersistentVolumeClaims
  volumes/        PersistentVolumes (static, hostPath, retain)
  deployments/    Deployments (minecraft/, ollama/, and one file per other workload)
  services/       Services (minecraft/, ollama/, one file per other service)
  pools/          MetalLB IPAddressPool and L2Advertisement
  cert-manager/   ClusterIssuer, Certificate, Ingress
  configs/        ConfigMaps and env files - **gitignored**
  secrets/        Secret manifests - **gitignored**, see docs/SECRETS.md
containers/       docker builds run on this host, not cluster objects - see below
deploy/           per-ticket manifest bundles, applied by hand in filename order; the applied objects
                  are ordinary cluster objects and are listed in §"Drift" until they move into
                  definitions/ (es-034/ = the estuary M0 environment: Namespace, Postgres + PVC,
                  Services, probe; its runbook is deploy/es-034/README.md)
docs/
  SECRETS.md      where credentials live, and the rule that keeps them out of history
```

`git ls-files` is the authority on what is tracked. `definitions/configs/` and `definitions/secrets/`
are gitignored by design, so a `git grep` there returns nothing - that is the rule working, not a file
being missing.

## Credentials

`docs/SECRETS.md` is the authority. In short: credentials are created on the cluster and their
manifests live in the gitignored `definitions/secrets/`; no tracked manifest declares `kind: Secret`
(check it yourself: `git ls-files '*.yml' '*.yaml' | xargs grep -l "kind: *Secret"` prints nothing).

The ghcr pull credential is `definitions/secrets/ghcr-secret.yml`, applied into `discord-bots`,
`minecraft` and `web-services`. A token scoped `read:packages` is enough - verified 2026-12-14 by
reading the granted scopes, then by a throwaway `imagePullPolicy: Always` pod that used that
namespace's Secret and reached `Succeeded` for each private image. Today only `discord-bots` pods name
the Secret in `imagePullSecrets`; no service account does; the other two copies are there for when
those workloads start.

The host's **push** credential is separate: your own `docker login`. It is not in this repository and
my user cannot read `~/.docker/config.json` or reach `/var/run/docker.sock`.

## Images built on this host

`containers/` holds docker builds driven by docker-compose **on this machine**. They are not cluster
objects, even where a Deployment happens to name the same image.

| Directory | Builds | At the registry, measured 2026-12-14 |
| --- | --- | --- |
| `containers/minecraft/smp` | `ghcr.io/araustin01/mir-registry:mc-smp` - `openjdk:22-jdk-slim-bookworm` plus tmux/reptyr, runs a Minecraft server from `/shared/minecraft/smp` | the package's **only** tag is `mc-smp`; this is also the image the three Minecraft Deployments name |
| `containers/workspace/snapshot` | `ghcr.io/araustin01/mir-registry:dev-snapshot` - `ubuntu:latest` plus the packages listed in `programs.env`; its build context copies a home tree into `temp/`, which is gitignored | **no such tag exists in the package** - it has never been pushed, or was removed |

### Why the packages do not appear on this repository's page, and what would put them there

All of the account's container packages are **user-scoped**, and GitHub's own docs say a package scoped to
a personal account "is not linked to a repository by default" - so they are listed only at
`https://github.com/users/araustin01/packages`, never under `mir-cluster`, and a `gh api
user/packages?package_type=container` with a credential lacking `read:packages` answers `403`. They are
still reachable from the node, because pulling does not need the REST API: with the pull credential,
`GET https://ghcr.io/token?scope=repository:araustin01/mir-registry:pull` then
`GET /v2/araustin01/mir-registry/tags/list` returns `["mc-smp"]`.

To make them visible on the repository instead:

- **Existing packages** - the package's own page has a "Connect repository" action (GitHub docs:
  "Connecting a repository to a user-scoped package on GitHub"). No rebuild needed.
- **Future pushes** - the image carries its source at build time, which is also how Actions does it. Both
  Dockerfiles ended with nothing of the kind until 2026-12-14 (`grep -rn org.opencontainers.image
  containers` → 0 hits); they now end with
  `LABEL org.opencontainers.image.source="https://github.com/araustin01/mir-cluster"`, placed **last** so
  it does not invalidate the cached layers above it. Attribution is recorded at push time, so a re-push is
  what makes it stick.

The image *name* is a separate decision and is unchanged: `ghcr.io/araustin01/mir-registry:*` is named by
the two compose files and the Minecraft Deployments, and renaming a package would break pulls before it
renamed anything.

## Re-derive everything above

```bash
microk8s kubectl get nodes -o wide
microk8s kubectl get deploy,sts,ds,pods -A
microk8s kubectl get svc -A
microk8s kubectl get pv,pvc -A
microk8s kubectl get certificate,clusterissuer,issuer -A -o wide
microk8s status
```

Anything without an external address: `microk8s kubectl -n <ns> port-forward pod/<name> <local>:<remote>`

## A note on the previous README

Until commit `4c6ee04` (2026-10-06, "outline vpn deployment; cleanup") this repository drove everything
through `scripts/deploy.sh`, `scripts/k8s-util.sh`, `scripts/setup.sh` and a `configs/deployments.yml`
catalogue. Those files were deleted then, and the README went on describing them - "Supported Platforms",
"Scripts", `./scripts/setup.sh` as the setup step, `./scripts/k8s-util.sh services` as the way to find
a NodePort - for more than two months. If a command in this repository names a `scripts/...` path or
`configs/deployments.yml`, it is describing something that no longer exists.
