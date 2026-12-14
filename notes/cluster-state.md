# Measured cluster state, and the drift against this repository

Internal working note for this cluster. Not needed to read or apply the manifests; README.md is the only public-facing summary. The state below was measured against this box; re-derive it before trusting it.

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
| `definitions/deployments/ollama/ollama-deployment.yml`, `definitions/deployments/ollama/ollama-client-deployment.yml` | Deployments `alice/ollama-deployment`, `alice/ollama-client` |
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
