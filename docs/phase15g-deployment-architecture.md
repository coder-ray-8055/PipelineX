# Phase 15G deployment architecture

PipelineX retains one FastAPI worker, embedded dispatcher, authenticated MongoDB replica-set primary, private artifact volume and same-origin TLS proxy. Compose remains the provider-neutral deployment contract. See [production configuration](phase15f-production-configuration.md) for the exact variables, secrets, resource limits and native startup steps. Staging and production use distinct Compose project names, databases, credentials, loopback ports and persistent volumes. A single runtime owns each database and artifact volume.

## Hosting choices

| Option | Fit and limitations |
| --- | --- |
| Dedicated VM or existing Linux host | Supports Compose, persistent volumes, TLS and the single runtime. Operator maintains patches, backups and capacity. |
| Managed container platform | Evaluate persistent local artifact volume, single replica guarantees, request/job termination behavior, CPU/RAM and authenticated replica-set connectivity. Ephemeral or scale-to-zero services require further architecture work. |
| Free static hosting | Frontend alone is feasible, but the current integrated ML runtime and private artifact volume need a compatible backend host. |

No provider or paid capacity is approved. Production capacity needs measured active ML workloads. GHCR is the proposed registry, with digest-based deployment references. Publication is a separate authorized operation.

## Promotion

The release candidate workflow is manually dispatched on main and requires successful CI for its exact commit. It produces a SHA-tagged compressed image archive, image IDs and checksum. Registry publishing or version tags require explicit authorization. After container verification and image scanning, an authorized publisher can load the archive, push immutable SHA tags, and record the registry digests for staging. Promote the same digests to production only after verified staging, release-gate signoff, backup and explicit production approval. Never rebuild during promotion. A semantic release version may alias the same digests after acceptance. No deployment credentials are stored in Actions.
