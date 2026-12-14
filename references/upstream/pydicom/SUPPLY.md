# K-Dense pydicom skill review

**13 December 2026 · Reference only.** The original K-Dense project now publishes as [Scientific Agent Skills](https://github.com/K-Dense-AI/scientific-agent-skills/tree/06ce43d059369d7e1d7c3dad9f9df57c120f9368). This snapshot uses commit `06ce43d059369d7e1d7c3dad9f9df57c120f9368` from 7 December 2026, tree `6ee7a04e849d83618ec435a3bc98fa0122b0bee8`. Skill version 1.4 declares MIT, consistent with the bundled license. Keep K-Dense’s copyright and permission notice with copied material.

| Local inert text | Source at pinned revision | Verified Git blob |
|---|---|---|
| SKILL.md.txt | [K-Dense pydicom](https://github.com/K-Dense-AI/scientific-agent-skills/blob/06ce43d059369d7e1d7c3dad9f9df57c120f9368/skills/pydicom/SKILL.md) | `0838076f751c64e4669a3d5e3ab5b94847e36e58` |
| LICENSE.md.txt | [MIT license](https://github.com/K-Dense-AI/scientific-agent-skills/blob/06ce43d059369d7e1d7c3dad9f9df57c120f9368/LICENSE.md) | `eb246475fd5a66b9bb56176f3a718984632dd98d` |

Both downloads matched GitHub’s tree. Verify the local bytes with `sha256sum -c SHA256SUMS` from this directory. The copies retain the original text and have a .txt suffix to avoid discovery as an active skill.

## Reuse for CT import

- Bound file count, file size, frames and expected decoded bytes before decoding. Begin with a small allowlist of technical fields via [pydicom.dcmread](https://pydicom.github.io/pydicom/stable/reference/generated/pydicom.filereader.dcmread.html) using `specific_tags`, `stop_before_pixels=True` and `force=False`. Emit aggregate status only. Keep raw datasets, identifiers, names, paths, overlays and pixel data out of logs and agent prompts.
- Check the transfer syntax and required decoder separately. Preserve source files. Handle unsupported or ambiguous frames explicitly. Verify CT rescaling before reconstruction and keep display windowing separate from reconstruction inputs.
- Use public or synthetic series only. Recheck library versions and licenses independently before choosing any dependency.

## Exclusions

No helper scripts, installers, plugins, optional packages or external services were retrieved or run. The file contains installation examples, helper invocations, key-generation steps and a request for additional citation lookups. Treat these as reference text. No patient import, compliance assertion, de-identification workflow, production codec verification or clinical interpretation is part of this review.
