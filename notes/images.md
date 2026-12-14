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
