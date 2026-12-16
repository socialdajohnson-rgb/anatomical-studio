# Privacy and security notes

Anatomical Studio is built for people to explore **their own** CT scans. A CT scan is personal
health information, so privacy shaped every part of the design. This page explains, honestly,
what the app does to protect you and where its limits are.

## Who made this, and what that means

Anatomical Studio is a **hobby project**, made by someone with an interest in the patient
community and built with the help of AI coding assistants (Anthropic's Claude Code and OpenAI's
Codex). It is **designed for privacy, but it is not a high-end secure system**. It has not been
independently audited or penetration-tested, it is not certified as a medical device or a
security product, and it comes with no warranty (see the Apache-2.0 `LICENSE`).

If you need strong guarantees, for example on a shared or managed computer, or for anyone
else's scans, treat this as experimental software and decide carefully.

## What it does to protect your scan

- **Local only.** Your scan is processed on your own computer. There is no account, no upload,
  no cloud service, no analytics and no usage statistics. The segmentation model's own usage
  statistics are switched off.
- **No network while your scan is open.** Each step that reads your scan runs in a sandbox with
  networking removed (bubblewrap on Linux, `sandbox-exec` on macOS). Before doing anything, each
  step checks that it really cannot reach a network, and stops if it can.
- **Limited writing.** Those steps can only write inside a private temporary workspace, which is
  deleted after each build (unless you ask to keep it). Your original scan folder is only read.
- **No identifying details in the results.** Names, ID numbers, dates, hospital names and other
  record fields from the scan's headers are not copied into the 3D model, the viewer or the
  report.
- **Private results.** Each build's results go into their own folder that only your user account
  can open. On a Mac they're saved in your home folder rather than Documents, because Documents
  may be synced to iCloud.
- **An offline viewer.** The viewer is a single file that works without the internet. It is
  locked so it cannot contact any website, even by accident.
- **Checked downloads.** Setup downloads software and the segmentation model once, and checks
  every file against a fixed fingerprint (SHA-256) before using it.

## What it cannot protect against

- **Your computer's own security.** Anyone who can use your computer account, or malware on it,
  can open your results. Keep your system updated and your account password-protected.
- **Copies you make.** The results *are* your scan in another form. If you email, upload or post
  the viewer file, the Blender file or screenshots, they go with them. Faces are not blurred or
  removed: it's your own scan, for your own use.
- **Backups and sync.** Cloud backup tools (iCloud, Dropbox, OneDrive, Google Drive, Time Machine
  to a shared drive) may copy your scan and results if they cover those folders.
- **Your browser.** Opening the viewer may leave it in your browser history. The **Save image**
  button saves a picture to your Downloads folder.
- **AI assistants.** If you use an AI assistant (such as Claude or Codex) to help install the app,
  anything it reads is sent to that company's servers. Let it set up the software, but keep it
  away from your scan files and results, unless you've decided you're comfortable sharing them.
- **Setup downloads.** Setup contacts PyPI, PyTorch and GitHub to fetch software. Your scan is
  never involved, but those services will see that a download happened.
- **Bugs.** Despite testing, the software may have flaws. If you find one that affects privacy,
  please report it (see below).

## Good habits

- Keep your scan and results in a folder that isn't synced to the cloud.
- Delete results you no longer want: they're ordinary files in the **Anatomical Studio** folder.
- Don't post scans, screenshots of them or health details on GitHub or other public sites.

## Reporting a privacy or security problem

Please open an issue on the project's GitHub page describing the problem **without** including
any scan, screenshot of a scan or personal health information. If the problem is sensitive, say
so in the issue and ask for a private way to share details.
