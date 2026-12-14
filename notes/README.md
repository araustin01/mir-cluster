# notes/

Internal working notes on this cluster. They are not needed to read or apply the manifests, and they
are deliberately not in the README: they carry measurements, history, and the traps that only matter to
whoever is operating this box.

| File | What it holds |
| --- | --- |
| `cluster-state.md` | What is running, what is declared but not applied, and every measured difference between this repository and the cluster |
| `workflow.md` | How a change reaches the cluster and GitHub from this host, and the three ways it bites |
| `images.md` | The images built on this host, the ghcr packages, and why they do not appear on the repository page |
| `naming.md` | Four names that look alike and mean four different things, and what this repository used to be |

Every measurement is dated. Where a note says a number, re-derive it before trusting it — each file ends
with the commands that produce it.
