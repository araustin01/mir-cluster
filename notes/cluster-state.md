# Measured cluster state, and the drift against this repository

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

## Host and platform

Measured 2026-12-15, re-derive with `microk8s kubectl get nodes -o wide` and
`microk8s kubectl version`. One node: `localhost.localdomain`, `Ready`, 418 d old, internal address
`10.0.0.147`. Kubernetes **v1.31.14**, `containerd://1.6.28`, `Ubuntu 24.04.4 LTS`, kernel
`6.8.0-138-generic`. The public README used to state `Ubuntu 22.04.5` in its opening line; that was
stale - the node reports 24.04.4. Platform facts belong here, not in the README, because they are
measurements and they move.

## What is running

Measured 2026-12-14 by listing every object kind this repository declares against the live cluster. The
commands to re-derive every table on this page are at the bottom.

| Namespace | Workload | Image | Reached at |
| --- | --- | --- | --- |
| `discord-bots` | `smplive-deployment` | `ghcr.io/araustin01/smplive-bot:latest` (`imagePullPolicy: Always`) | nothing - the `smplive-service` declared here is not applied; the container mounts host `/usr/src/applications/bots/smplive/src` |
| `web-services` | `pds` | `ghcr.io/bluesky-social/pds:0.4.5027` (public image, version-pinned tag) | LoadBalancer `10.0.0.241` |
| `web-services` | `outline-server` | `quay.io/outline/shadowbox@sha256:545c...` | LoadBalancer `10.0.0.242` via `outline-proxy` |
| `alice` | `livesync-couchdb` | `couchdb:3.4.3` | LoadBalancer `10.0.0.243:5984`, one replica. Its three manifests are tracked and committed (`04f4b22`) - an earlier revision of this note called them staged-but-uncommitted, which was true at the moment of that measurement and is not now. |
| `alice` | - (ollama is not running) | - | `ollama-service` NodePort `11434:30434` still exists with **no endpoints** (`selectors app=ollama`, no workload matches it); `ollama-pvc`/`ollama-pv` (20 GiB claim, hostPath `/data/ollama`, which holds **18 GB** of model files as measured 2026-12-14) stay Bound. The manifests were removed from this repository on 2026-12-14; the live objects were left for the operator to delete. Four ConfigMaps (`ollama-config`, `-performance-config`, `-startup-script`, `-client-scripts`) are also still live in `alice`; their source files are in the gitignored `definitions/configs/ollama/`, which stays on disk. |
| `minecraft` | - (no Deployment runs) | `ghcr.io/araustin01/minecraft-smp`, built here by `.github/workflows/build.yml` (**the package exists but has no tag to pull**: the CI run under this name, Actions `49456354380`, failed at its push with `error from registry: denied`, and `tags/list` answers 200 with `tags: null`, so the manifests here would not pull today. It is `visibility=public`, which is why these manifests need no `imagePullSecrets`; if it is ever made private they will. The earlier run under the pre-amendment name did publish a tag, and that name is gone from the registry. One older image, the tag `mc-smp` inside the `mir-registry` package, is named by nothing and stays until the operator deletes it — all of it is recorded, with its measurements, in `notes/images.md`) | `plus-service` LoadBalancer `10.0.0.240:25567` holds the address with **no pods behind it** |
| `kube-system`, `metallb-system`, `cert-manager` | microk8s add-ons, MetalLB 0.13.3, cert-manager 1.13.3 | - | dashboard NodePort; pool `default` = `10.0.0.240-10.0.0.250`, 4 of 11 addresses held (`.240-.243`) |

Add-ons enabled: `cert-manager dashboard dns ha-cluster helm3 hostpath-storage metallb metrics-server`.
**`ingress` is disabled**, which is why no `Ingress` declared in this repository has any effect today.

TLS, measured 2026-12-14: one `Certificate` is live - `kube-system/kubernetes-dashboard-certs`
(CN `k8s.alexraustin.com`), issued by the ClusterIssuer `letsencrypt-prod` through a Cloudflare DNS-01
solver, valid **2026-10-30 → 2027-01-28**, so cert-manager attempts renewal near **2026-12-29**. That
renewal reads a Secret in the `cert-manager` namespace that no tracked manifest declares, so a
rotation or deletion there stops renewal; the certificate itself is unaffected until then.
This repository declares the same Certificate in `definitions/cert-manager/dashboard-certificate.yml`.

## Declared here, not applied

Measured 2026-12-14. Do not read this list as intent - some of it is retired, some is standby, and the
cluster is the authority on what runs.

| File | Object that is not in the cluster |
| --- | --- |
| `definitions/deployments/alexraustin-deployment.yml` | Deployment `web-services/nginx-deployment` |
| `definitions/services/alexraustin-nginx-service.yml` | Service `web-services/nginx-service` |
| `definitions/deployments/minecraft/our-deployment.yml` etc. | the Minecraft Deployments are **maintained on purpose** (operator, 2026-12-14: keep them even though they are not applied) — standby, not stale |
| `definitions/services/minecraft/{smp,our}-service.yml` | two Minecraft Services (`plus-service` *is* applied) |
| `definitions/services/smplive-service.yml` | Service `discord-bots/smplive-service` |
| `definitions/cert-manager/dashboard-ingress.yml` | Ingress `default/dashboard-ingress` (the add-on is disabled anyway) |
| `definitions/namespaces/network-namespace.yml` | Namespace `network` |

## Drift between this repository and the cluster

Measured 2026-12-14. Each line is an observation, not a recommendation; several are the residue of work
that stopped, and only you know which.

- `ollama-pv`: the live object's hostPath is `/data/ollama`; the manifest that used to declare it said
  `/var/lib/ollama/`. That manifest is now removed from this repository, so the mismatch no longer bites —
  but the live object still means `/data/ollama`, which holds **18 GB** of model files (measured 2026-12-14).
  There is a **second store** at `/var/lib/ollama` — **31 GB**, the default location for a local install, and
  the path the deleted manifests declared — claimed by no cluster object. The two are distinct: an earlier line
  here reported their sum (49 GB) against `/data/ollama` alone, which is why that number did not reproduce.
- `web-services/nginx-pvc` is `Lost`, and its VOLUME column still names **`ollama-pv`** — while `ollama-pv`'s
  own `claimRef` points at `alice/ollama-pvc`, which is Bound. `nginx-pv` (Retain, hostPath
  `/var/www/alexraustin`) in turn names `nginx-pvc`. The host directory exists; nothing serves it. Deleting the
  ollama PV/PVC does not disturb the nginx leftovers (they are already `Lost`), but three objects name each
  other in ways that only look like a bug once something is removed.
- `definitions/cert-manager/cluster-issuer.yml` has ACME email `araustincs@gmail.com`; the live
  `letsencrypt-prod` has `geeveloper@gmail.com` and is `Ready=True` with the dashboard Certificate
  hanging off it. Applying this file would change a working issuer's registration identity.
- The Minecraft manifests describe three servers with data under `/shared/minecraft/*`; no Deployment is
  running and only `plus-service` survives.
- `definitions/deployments/smplive-deployment.yml` mounts a host path instead of building an image, so
  the bot's source is not in this repository.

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
