# Images built on this host, and the ghcr packages

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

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

## Every image the cluster names, and who builds it

The full set of `image:` strings in tracked manifests (`git grep -n "image: *[^ ]" -- definitions deploy
containers`) falls into three sources. Measured 2026-12-14.

| Source | Images | Note |
| --- | --- | --- |
| **Built in this repo** (`containers/`, exactly two build definitions exist) | `ghcr.io/araustin01/mir-registry:mc-smp`, `:dev-snapshot` | see the table above |
| **Built outside this repo, but pulled by this cluster** | `ghcr.io/araustin01/smplive-bot:latest` - source is on this box at `/usr/src/applications/bots/smplive/` (root-owned, its own git repo, its own `Dockerfile` + `docker-compose.yml`); `ghcr.io/araustin01/alexraustin-com:app-latest` - named by `definitions/deployments/alexraustin-deployment.yml`, which is **not applied**; that package *is* linked to `araustin01/alexraustin-com`, and there are no build files for it on this box | `smplive-deployment` is a **running** workload that pulls with `pullPolicy: Always`, so its provenance matters |
| **Public upstream, nothing to build** | `couchdb:3.4.3`, `postgres:17-alpine`, `busybox:1.36`, `python:3.11-slim`, `ollama/ollama:latest`, `kubernetesui/dashboard:v2.7.0`, `quay.io/outline/shadowbox@sha256:545c…`, `ghcr.io/bluesky-social/pds:0.4.5027` | the only one of these on ghcr answered `200` for an anonymous pull token, so the single `ghcr-secret` is not needed for it |

## The four packages under the account, as the registry reports them

Read with the cluster's pull credential - `GET /user/packages?package_type=container` answers `200` with it
(`read:packages` is what minting a pull token needs), and that response is what names each package's owning
repository. Push dates are GitHub's `updated_at`, corroborated by the `created` field inside each image config.

| Package | Tags | Last push | Owning repository, per GitHub |
| --- | --- | --- | --- |
| `mir-registry` | `mc-smp` **only** | **2025-12-27** | not linked |
| `smplive-bot` | `latest` | 2025-01-06 (image built 2025-01-05) | not linked |
| `alexraustin-com` | `app-latest` | 2024-06-14 | `araustin01/alexraustin-com` |
| `toxic-git-agent` | `latest` | 2024-03-23 | not linked - **no manifest in this repo names it** |

All four lack `org.opencontainers.image.source`. The two that this repo builds now carry it in the Dockerfile
(commit `dd4909b`); it takes effect on the next `docker push`, and **at the same tag** - the tag is not part of
the change.

## What tag a new push should use

The convention in this repo is one package (`mir-registry`) with the **image kind in the tag slot** -
`:mc-smp`, `:dev-snapshot`. There is no `latest` and no version tag in that package, and the three Minecraft
Deployments name `:mc-smp` exactly. So a rebuild pushes the **same** tag the compose file already sets
(`docker compose build && docker compose push`); nothing in `definitions/` needs editing.

Two consequences of that scheme, recorded so nobody is surprised: a re-push under a mutable tag is **not** picked
up by running pods (`imagePullPolicy: IfNotPresent` on all three Minecraft Deployments), and moving to
per-image package names (`mir-cluster/mc-smp`) would require editing every Deployment that pulls it.

`dev-snapshot` has never been pushed. Its build input is regenerated by `copy-paths.sh` from `programs.env` plus
`/home/araustin/.ssh`, `.zshrc`, `.oh-my-zsh` into the gitignored `temp/` - the copy on disk is from **2025-06-24**,
so a build today would bake an 18-month-old home tree, including private keys, into image layers.
