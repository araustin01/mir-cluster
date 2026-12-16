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
| `alice` | - (no ollama workload ran; the provider is retired) | - | **Nothing in this namespace is unaccounted for.** Apart from livesync's own objects and the `kube-root-ca.crt` the control plane maintains, there is nothing here. The ollama leftovers came in three layers and each layer needed its own check: the manifests left this repository on 2026-12-14; the endpoint-less `ollama-service` NodePort `11434:30434` and the four ConfigMaps (`ollama-config`, `-performance-config`, `-startup-script`, `-client-scripts`) were deleted 2026-12-15 after 16 workloads were scanned and 0 references found; the same day `ollama-pvc`/`ollama-pv` (20 GiB claim, hostPath `/data/ollama`) were deleted and the four untracked ConfigMap files were removed from `definitions/configs/ollama/`. Every deleted object was dumped to `local/pruned-2026-12-15/` first, and the four file sources are in the same directory under `ollama-config-sources/`. Re-running `microk8s kubectl get all,cm,secret,pvc,pv,ingress -A` and `get svc -A` now matches nothing containing `ollama`. The hostPath data is still on disk: `Retain` means deleting the objects frees nothing, so the 49 GB waits on one root command, recorded under Drift below. |
| `minecraft` | - (no Deployment runs) | `ghcr.io/araustin01/minecraft-smp`, built here by `.github/workflows/build.yml` (**no Deployment runs; the image is pullable**: this workflow publishes `<sha>` and moves `latest` when this run built a new image, and publishes nothing at all when no container input changed (measured on the registry 2026-12-15: three master runs that touched no container each built a *new* digest and each published it) and a pod pulling `latest` through `ghcr-secret` was proved on 2026-12-15, so these manifests would pull if they were applied. The package is `visibility=public`, which is why they need no `imagePullSecrets`; if it is ever made private they will. The earlier failure under the pre-amendment name, and the `mc-smp` tag inside the `mir-registry` package that nothing names, are recorded with their measurements in `notes/images.md`) | `plus-service` LoadBalancer `10.0.0.240:25567` holds the address with **no pods behind it** | The three manifests name `:latest` **and** declare `imagePullPolicy: Always` (all three, line 22) - the same value Kubernetes infers by default for a `latest` tag, which is what the live `smplive-deployment` reports without declaring it. What that does and does not do: a push to the registry never touches a running pod, and no rollout happens on its own; the newest image is taken when a pod is **created** (rollout, scale-up, reschedule). Measured 2026-12-15: **0** live workloads reference `minecraft-smp`, so pushing this image cannot restart anything today.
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


Measured again 2026-12-15 with `microk8s kubectl apply -R -f definitions/ --dry-run=server`, which mutates nothing and answers the question directly. It reports `created` for exactly these 13 objects: Deployments `nginx-deployment`, `our-deployment`, `plus-deployment`, `smp-deployment`; Services `nginx-service`, `our-service`, `smp-service`, `smplive-service`; `namespace/network`; `nginx-pv` and `nginx-pvc`; `secret/ghcr-secret` **in `default`**, because `definitions/secrets/ghcr-secret.yml` is a template with no `namespace:` field (the live copies live in `discord-bots`, `minecraft`, `web-services`, applied per namespace); and `ingress/kubernetes-dashboard`, which the disabled `ingress` add-on would accept and ignore Everything else reported `unchanged`;
  `letsencrypt-prod` and `cloudflare-api-token-secret` reported `configured`, which is the drift
  noted below - a blanket apply would push it.

Everything else reports `unchanged`; `letsencrypt-prod` and `cloudflare-api-token-secret` report `configured`, which is the drift noted below - a blanket apply would push it.
  **The same command gave two different answers twenty minutes apart, and both were correct.** Before the ollama ConfigMap sources were deleted it proposed 17 objects including those four; afterwards, 13. "What would `apply -R` create?" is a question about the tree as it is right now, so it has to be re-measured after any file moves - it cannot be read out of a note, including this one.
  **The trap stands:** `apply -R -f definitions/` is not a safe housekeeping command. Run today it would create the alexraustin nginx Deployment and Service (never applied), the four Minecraft Deployments and Services kept on standby deliberately, the `nginx-pv`/`nginx-pvc` pair deleted on 2026-12-15 over hostPath directories that still hold their data, a `network` namespace, and a pull Secret in `default`. Apply the files you mean, by name.

The reverse direction, re-run the same day after the ollama objects were deleted: for every Service, workload, ConfigMap, Secret, PVC and Ingress in the app namespaces, grep this tree for its name. What is live and named by nothing: `kube-root-ca.crt` in every namespace, which the control plane makes itself - that is the empty result, and it is worth stating as one, because the answer earlier in the day included `alice/ollama-pvc` and its Bound PV. There are no undeclared workloads.
## Drift between this repository and the cluster

Measured 2026-12-14. Each line is an observation, not a recommendation; several are the residue of work
that stopped, and only you know which.

- `ollama-pv`: the live object's hostPath is `/data/ollama`; the manifest that used to declare it said
  `/var/lib/ollama/`. That manifest is now removed from this repository, so the mismatch no longer bites —
  but the live object still means `/data/ollama`, which holds **18 GB** of model files (measured 2026-12-14).
  There is a **second store** at `/var/lib/ollama` — **31 GB**, the default location for a local
  install, and the path the deleted manifests declared — claimed by no cluster object. The two are
  distinct: an earlier line here reported their sum (49 GB) against `/data/ollama` alone, which is
  why that number did not reproduce.
  Re-measured 2026-12-15. `/data/ollama` holds 3 model manifests — `glm-4.7-flash:latest` (one 17.7
  GB blob) plus `glm-5:cloud` and `minimax-m2.5:cloud`, which are cloud references and carry no
  local weights. `/var/lib/ollama` holds 5 from the 2024 install: `llama2:7b-chat-q4_0`,
  `llama2:13b-chat-q4_0`, `codellama:13b-instruct-q4_0`, `gpt-oss:latest`, `tinyllama:latest`.
  Exactly one blob is shared between the two stores, and no ollama process runs on the box. Note
  that deleting the PV/PVC frees no disk: a `Retain` hostPath PV only stops naming the directory.
  The 49 GB is reclaimed only by removing the directories themselves.
  **Closed 2026-12-15: the provider is retired**, on the operator's instruction. The PV and PVC are deleted, the ConfigMap sources are gone from `definitions/configs/` (which is why they left the `apply -R` proposal above), and no cluster object matches `ollama`. It was never a host service either: no binary on `PATH`, no unit file, `is-active ollama` inactive - so the only host state was the two data stores, both `root`-owned (`drwxr-xr-x root root`), released by `sudo rm -rf /data/ollama /var/lib/ollama`. **That command had not been run when this line was written**: `df -h /` showed 968G free before it. A Deployment delete is the smallest of three layers - API objects, manifest files, and hostPath data. The middle layer is the sneaky one: `definitions/configs` and `definitions/secrets` are gitignored, so `git status` and `git grep` cannot see those files at all, while `apply -R` reads the directory and not git - an ignored file there is still a state change waiting to be applied. The third layer is only visible to `du`.
- ~~`web-services/nginx-pvc` / `nginx-pv`~~ — deleted 2026-12-15; both were dumped to
  `local/pruned-2026-12-15/` first. They were the confusing part of the old inventory. `nginx-pvc`
  was `Lost` with a VOLUME column naming `ollama-pv`, which is in fact Bound to `alice/ollama-pvc`;
  `nginx-pv` was `Released` with a claimRef naming **`default/nginx-pvc`** — a third namespace,
  which is why it never bound. The columns read like a binding; only the claimRef says otherwise.
  Nothing referenced either object and no data was touched.
  The alexraustin site itself remains **declared and unapplied** —
  `definitions/deployments/alexraustin-deployment.yml`,
  `definitions/services/alexraustin-nginx-service.yml`,
  `definitions/claims/alexraustin-persistent-volume-claim.yml`,
  `definitions/volumes/alexraustin-persistent-volume.yml` — and `/var/www/alexraustin` holds one
  file, `index.html` of 648 bytes dated Jun 2024. Whether to bring the site up or retire those
  manifests is an operator call.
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
