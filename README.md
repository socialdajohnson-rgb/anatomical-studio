# Anatomical Studio

**Turn your CT scan into an interactive 3D model you can explore, on your own computer.**

![Anatomical Studio in action: fading the skin, adjusting body systems, slicing through the CT and naming structures](docs/media/anatomical-studio-demo.gif)

Spin your own anatomy around, fade the skin, show or hide bones, organs and blood vessels, and
slice through the real scan, all in your web browser, without the internet. Artists can also
open the result in Blender.

> **For curiosity, learning and art. Not a medical device.** The 3D shapes are made
> automatically and can be wrong or incomplete. Never use them for health decisions.

## New here? Start with the plain-language guide

**[Getting started →](GETTING-STARTED.md)**: no GitHub or coding knowledge needed. It covers
getting a copy of your scan, downloading, installing (or letting an AI assistant like
Claude or Codex install it for you), and exploring your model.

| | |
|---|---|
| **Download** | Get `AnatomicalStudio-0.9.1.zip` under **Assets** on the [official Releases page](https://github.com/socialdajohnson-rgb/anatomical-studio/releases). GitHub lists separate **Source code** archives for developers. |
| **Mac** (Apple silicon) | [Mac install guide](app/INSTALL-MAC.md) for the 0.9.1 preview. |
| **Linux** | [Linux guide](app/README.md): three commands |
| **Windows** | Not yet. [Help wanted!](CONTRIBUTING.md) |
| **Cost** | Free and open source |

## Privacy, honestly

Your scan **never leaves your computer**: no upload, no account, no tracking. Every step that
reads your scan runs in a sandbox with **no internet access**, and the results carry **no names,
IDs or dates** from the scan records.

This is a **hobby project made by someone with an interest in the patient community**. It is
designed for privacy, but it is **not a high-end, audited security system**. Please read
[the privacy notes](app/PRIVACY.md) to understand what it does and doesn't protect.

## Get involved

**Input and collaboration are heavily encouraged!** Whether you're a patient, carer, clinician,
artist, teacher or developer, your feedback, ideas and help are welcome. You don't need to code:
telling us what was confusing helps a lot. See [CONTRIBUTING.md](CONTRIBUTING.md), or open an
[issue](https://github.com/socialdajohnson-rgb/anatomical-studio/issues/new/choose).

*Please never post your scan, screenshots of it, or health details on GitHub. It's public.*

---

## How it works

1. Reads one CT series from a folder of DICOM files (for example, a copied hospital disc) and
   checks it.
2. Finds up to 117 structures (organs, bones, vessels, muscles) with
   [TotalSegmentator](https://github.com/wasserth/TotalSegmentator) on the CPU by default, plus
   the skin outline and any unlabelled bone. The [Mac guide](app/INSTALL-MAC.md#for-terminal-users)
   shows how to try the Apple GPU.
3. Builds smooth 3D surfaces in true position and scale, and section planes that show the CT.
4. Writes a single-file offline viewer and, if Blender is installed, an editable Blender scene,
   then reopens it to check it.

Tested on nine public CT scans covering the chest, breast, abdomen, male and female pelvis, arms
with head, and legs and feet: see [evidence/release-0.9.0.md](evidence/release-0.9.0.md) and
[app/docs/ENGINEERING.md](app/docs/ENGINEERING.md).

## For developers

On Linux:

```bash
cd app
./studio.sh setup          # once: pinned, hash-checked packages and models
./studio.sh demo           # fabricated test scan, checks everything works
./studio.sh build ~/CT/disc --series 3 --name Chest
```

| Path | Contents |
|---|---|
| `app/` | The application: code, installer, locks, tests, docs |
| `evidence/` | Test and review records for each piece of work |
| `plan/` | Plan, decisions and case-selection rules |
| `tasks/`, `checks/`, `tools/`, `pipeline/` | Development history: work orders, checks and earlier pipeline tools |
| `agents/`, `skills/`, `ops/` | The AI-agent workflow used to build it |

This project was planned, built and tested with AI coding assistants (OpenAI Codex and Anthropic
Claude Code), directed by the project owner; the commit history records that process.
[START_HERE.md](START_HERE.md) is the working status page. No scan data, model weights or
scan-derived files are stored in this repository, apart from the demo animation of a public scan
credited below.

## Licence and credits

Apache License 2.0: see [LICENSE](LICENSE). Third-party software keeps its own licence: see
[app/NOTICE.md](app/NOTICE.md). Segmentation by TotalSegmentator (Apache-2.0; Wasserthal et al.,
*Radiology: Artificial Intelligence* 2023). Blender is a separate program under the GPL.

Demo animation and test scans: public data from [The Cancer Imaging Archive](https://www.cancerimagingarchive.net)
(CC BY 3.0 / 4.0). The animation shows one subject from the CMB-LCA collection (CC BY 4.0,
doi:10.7937/3cx3-s132); full test citations are in `tools/anatomy_palette.py`.
