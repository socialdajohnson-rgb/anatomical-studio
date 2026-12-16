# B1 and T1 · Two more public CT scans through the anatomy pipeline · 15 December 2026

Alex asked for one more scan of the same body region as A1 and one of a new region, each run through the full pipeline. Both are **unscored development runs**. Neither is a selected case. A1 has not been accepted, so B1 is a candidate only, not slot B. T1 lies outside the A/B/C plan. The reserved C collection was not touched. Sanitized results only. Nobody viewed any image while this record was written.

## Sources

| Case | Region | Collection | Licence | Series | Bytes |
|---|---|---|---|---|---|
| B1 | Abdomen, same as A1 | Pancreas-CT v2: the next subject in the pinned AS-009 order whose series and subject both differ from A1 | CC BY 3.0 | 247 images, 512×512, 0.78 × 0.78 × 1.0 mm | 129,799,764 |
| T1 | Chest, new region | LIDC-IDRI: single-series subject, uncompressed, 150–400 images, ≤ 250 MiB, chosen by a fixed seeded order | CC BY 3.0 | 214 images, 512×512, 0.82 × 0.82 × 1.25 mm | 112,708,650 |

Citations: Roth H. et al. (2016) Data From Pancreas-CT (Version 2), TCIA, https://doi.org/10.7937/K9/TCIA.2016.tNB1kqBU. Armato S.G. III et al. (2015) Data From LIDC-IDRI, TCIA, https://doi.org/10.7937/K9/TCIA.2015.LO9QL9SX. Accessed through the NCI Imaging Data Commons open bucket. Local engineering use only: no redistribution, identification or medical use. Derivatives keep this attribution.

## Transfer

`tools/fetch_series.py` resolves each series offline from the pinned local catalog, then makes one bounded listing request. It receives each object once under the shared scan meter, with exact lengths, conditional ETag requests, MD5 validators and SHA-256 per object. The listings are charged to the meter as their own attempts. Everything was received on the first attempt, with no retries or rejections.

- **Meter:** 374,538,541 of 2,147,414,341 bytes spent, leaving 1,772,875,800. That total covers A1, both listings and both series.
- **T1 pool:** T1 was metered under the existing AB per-series limit of 250 MiB, and the ledger names it series-T1. Adding a separate exploratory pool would have meant changing the meter validator, so the validator was left unchanged.
- **Stop check:** the receiver first carried over the `runs/return/STOP` check from the A1 receiver. That marker halts the retired hourly worker loop. Alex removed the check from `fetch_series.py` and ran the transfer. The marker itself stays in place.
- **Offline verification:** `fetch_series.py verify B1|T1` re-reads every object against the stored listing and checks identity and geometry. Both pass.
  - B1 has no age tag, the same as A1, so its age evidence is the collection cohort.
  - T1 carries an adult age in the header.

## Pipeline runs

`bash tools/run_anatomy.sh B1` and `bash tools/run_anatomy.sh T1`, at commit 88451f1, with the dashboard template e89e025f unchanged from A1. Both exited 0.

| | B1 | T1 |
|---|---|---|
| Run | runs/anatomy.B1.f2UHC4 | runs/anatomy.T1.XfYzHX |
| Time | 9.6 min (segment 310 s, meshes 87 s, render 128 s) | 9.7 min (segment 288 s, meshes 92 s, render 155 s) |
| Structures meshed, none failed | 63 | 77 |
| Interior layers (failed) | 14 (colon, heart and liver dark layers; right lower lobe dense layer) | 12 (right upper lobe dense layer) |
| Scene objects | 77 | 89 |
| Reopen max displacement | 1.9e-05 mm | 1.7e-05 mm |
| Structures touching the scan edge | 36 | 45 |
| .blend | 256 MB | 268 MB |
| Dashboard | 23.3 MB, 1.11 M triangles | 22.4 MB, 1.13 M triangles |

Structures by system:

| System | B1 | T1 |
|---|---|---|
| Skin and body outline | Body | Body |
| Skeletal | T6–T12 and L1–L4 vertebrae, ribs 4–12 on both sides, sternum, costal cartilages, both scapulae | C7 and T1–T12 vertebrae, left ribs 1–12, right ribs 1–11, sternum, costal cartilages, both scapulae, clavicles and humeri |
| Muscular | Both autochthon muscles, both iliopsoas | Both autochthon muscles |
| Circulatory | Heart, aorta, IVC, SVC, portal and splenic vein, pulmonary vein | Heart, left atrial appendage, aorta, brachiocephalic trunk, both brachiocephalic veins, both common carotids, both subclavian arteries, SVC, IVC, portal and splenic vein, pulmonary vein |
| Respiratory | Five lung lobes | Five lung lobes, trachea |
| Digestive | Liver, stomach, pancreas, gallbladder, duodenum, small bowel, colon, oesophagus | Liver, stomach, small bowel, colon, oesophagus |
| Lymphatic and immune | Spleen | Spleen |
| Urinary | **Both kidneys** | Left kidney |
| Endocrine | Both adrenals | Left adrenal, thyroid |
| Nervous | Spinal cord | Spinal cord |

The model found both kidneys in B1, so A1's missing right kidney is specific to that scan. T1 is a chest scan, so it extends only into the upper abdomen. Its abdominal structures are partial and flagged as touching the scan edge. These are model outputs, not anatomy claims. Coverage needs a visual check by Alex.

## Dashboard check

`bash tools/check_dashboard.sh RUN` passed for both runs in headless Chrome on the local GPU, with networking disabled:

| | B1 | T1 |
|---|---|---|
| Ready | 0.77 s | 0.66 s |
| Frame | 0.3 ms | 0.3 ms |
| Object pick | — | 4.3 ms |
| Plane pick | 0.7 ms | 0.7 ms |

- Every system and structure toggle and opacity check passed. Hide all drew 0 objects, and Show all drew all of them.
- There were no GL errors and no page errors.

## Open

- **Visual review:** Alex to open `07-dashboard/Anatomy-B1.html` and `Anatomy-T1.html`. No A1, B1 or T1 image has been viewed in model context.
- **Interior layers:** small dark or dense interior layers sometimes fail to mesh. They are left out and listed above.
- **Case status:** B1 stays a development candidate until A is accepted under plan/cases.md. T1 is never a scored case.
