# TotalSegmentator skill review

**13 December 2026 · Reference only.** The [upstream commit](https://github.com/wasserth/TotalSegmentator/commit/88060518cc3d556fbcf1894d05f1d1e65de52277) dates to 17 November 2026. GitHub reported tree `495b771def0d1c3bb3ff692c9fbd13905a1971c2`. Raw file bytes matched the tree’s Git blob IDs. The original Markdown has a .txt suffix here to prevent automatic skill discovery. No installer, model, server or downloaded code was run.

| Local copy | Source at the pinned revision | Git blob |
|---|---|---|
| TotalSegmentator-SKILL.md.txt | [Official skill](https://github.com/wasserth/TotalSegmentator/blob/88060518cc3d556fbcf1894d05f1d1e65de52277/skills/totalsegmentator/SKILL.md) | `1537f821d47c8ca548759027d88295a6c0434077` |
| TotalSegmentator-LICENSE.txt | [Apache-2.0 license](https://github.com/wasserth/TotalSegmentator/blob/88060518cc3d556fbcf1894d05f1d1e65de52277/LICENSE) | `261eeb9e9f8b2b4b0d119366dda99c6fd7d35c64` |

Verify both copies from this directory with `sha256sum -c SHA256SUMS`. This pins the reference material only. The eventual segmentation engine, weights, data sources and applicable terms need their own records.

## Reuse in the public CT pilot

- Check the installed task and label catalog before implementing custom mappings. The [pinned command reference](https://github.com/wasserth/TotalSegmentator/blob/88060518cc3d556fbcf1894d05f1d1e65de52277/README.md) documents `totalseg_info --json` and `totalseg_info --classes -ta total`. The CT task `total` lists `spleen`, `kidney_right` and `kidney_left`. Verify names rather than relying on numeric positions.
- Prefer local run metadata from `--report` where supported. Add input and output checksums, geometry checks and review status separately. Freeze versions, device, speed, full versus subset mode and affected labels before repeated runs. A subset may change predictions.
- Output into a fresh run directory. Flag cut-off or missing structures for review. Do not invent missing anatomy.

## Boundaries

The upstream skill favors a server interface, proposes clinical and body-statistics operations and suggests placing results with the input. Those defaults do not match this project. Keep the original as a source reference. Never activate it globally or send it to the patient-facing guide unchanged. Interpret no medical findings. No personal data belongs in the pilot. Disable outgoing usage telemetry and verify offline behavior separately from the optional image-statistics setting. No private workflow has been tested.
