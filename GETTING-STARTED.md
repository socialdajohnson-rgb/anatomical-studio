# Getting started: a plain-language guide

This guide is for anyone, including people who have never used GitHub or a command line. It
walks you from "I have a CT scan on a disc" to "I'm turning my own anatomy around in 3D on my
screen".

> **First, the important bit.** Anatomical Studio is for curiosity, learning and art. It is
> **not** a medical device. The 3D shapes are made automatically by a computer model and can be
> wrong or incomplete. Never use them to make health decisions, and never read a missing or odd
> shape as a sign of anything. Questions about your scan belong with your doctor or care team.

---

## What you'll end up with

- **A 3D viewer** that opens in your web browser. Spin your body around, fade the skin, hide or
  show bones, organs and blood vessels, and slice through the actual scan.
- **A Blender file** (optional) if you'd like to make pictures, animations or art.

Everything happens on your own computer. Your scan is not uploaded anywhere. See
[Your privacy](#your-privacy) below.

## What you need

| | |
|---|---|
| **A computer** | A **Mac with Apple silicon** (M1 or newer, macOS 14 or later), or a **Linux** PC. Windows isn't supported yet. |
| **Space and memory** | About 25 GB of free disk space and at least 16 GB of memory (RAM). |
| **Internet** | Only once, for setup (about 2 GB of downloads). After that it works offline. |
| **Your CT scan** | A copy of your CT images, usually on a CD, DVD or USB stick. See below. |
| **Time** | About 20 minutes to set up, then 5 to 45 minutes for each scan. |

**You don't need a GitHub account** to download or use Anatomical Studio.

### Getting a copy of your CT scan

Ask the hospital's imaging (radiology) department or medical records office for **"a copy of my
CT images in DICOM format, on a disc or USB stick"**. In many countries you have a right to a copy
of your own images. "DICOM" is simply the standard file format for medical images; almost every
hospital disc uses it.

Only **CT** scans work for now (not MRI, ultrasound or X-ray). Scans of any part of the body work.

---

## Step 1: Download

1. Go to the **[download page](https://github.com/socialdajohnson-rgb/anatomical-studio/releases)**.
2. Under **Anatomical Studio 0.9.1**, open **Assets** and click **AnatomicalStudio-0.9.1.zip**.
   GitHub's separate **Source code (zip)** archive does not contain the files needed by the launcher.
3. Your browser saves it, usually in your **Downloads** folder.
4. Double-click the zip file to unpack it. You get a folder called **AnatomicalStudio-0.9.1**.

## Step 2: Set it up (once)

**On a Mac:** double-click **Start.command** in the unpacked folder. If macOS blocks it because
the developer cannot be verified, follow [the Mac guide](app/INSTALL-MAC.md#3-open-the-launcher).
Click **Install** when prompted, then use **Test** to make a model from fabricated shapes.

**On Linux:** open a terminal in the folder and run:

```bash
sudo apt install python3.12 python3.12-venv bubblewrap
./studio.sh setup
./studio.sh demo
```

The last command builds a 3D model from made-up test shapes, to check everything works.

**Prefer to have an AI assistant do this for you?** See
[Install with Claude or Codex](#install-with-claude-or-codex).

## Step 3: Copy your scan to the computer

Put the disc or USB stick in, and copy **the whole thing** (every folder on it) into a new folder
on your computer, for example `CT scan` in your home folder. Reading straight from a disc is slow
and sometimes fails.

You don't need to know which files are which. Anatomical Studio searches all the folders and
finds the CT images itself.

## Step 4: Build your 3D model

**On a Mac:** double-click **Start.command**, click **Choose CT folder**, and pick the folder from
Step 3. If your disc has several scans, choose one (the one with the most slices is usually best).

**On Linux:**

```bash
./studio.sh list ~/"CT scan"
./studio.sh build ~/"CT scan" --series 1 --name MyScan
```

`list` shows the scans it found and a number for each; use that number after `--series`.

Then wait. The computer is doing a lot of work, and the fan may get loud. That's normal.

## Step 5: Explore

Open the file that ends in **viewer.html** (on a Mac, click **Open viewer**). It opens in your
web browser, without needing the internet.

- **Drag** to spin the model. **Scroll** to zoom. **Right-drag** to move it.
- **Opacity**: fade the skin, organs or any body system in and out.
- **Section planes**: slice through your body and see the real scan on the cut.
- **Point at** (or click) any structure to see its name.
- **Whole view** clears all cuts. **Reset** puts everything back.

Your results are saved in a folder called **Anatomical Studio** (on a Mac, in your home folder;
on Linux, in Documents).

---

## Install with Claude or Codex

If command lines feel daunting, an **AI coding assistant** can do the setup for you. Two
popular ones are [Claude Code](https://claude.com/claude-code) (from Anthropic) and
[Codex](https://github.com/openai/codex) (from OpenAI). Both run in a terminal or desktop app,
can read instructions and run the commands, and explain what they're doing as they go. They
are separate products from other companies and may need an account or a subscription.

1. Install the assistant by following its own instructions.
2. Open it **in the AnatomicalStudio-0.9.1 folder** you unpacked.
3. Copy and paste this message to it:

```text
Please install Anatomical Studio from this folder. Read README.md (and INSTALL-MAC.md if
I'm on a Mac) and follow the setup steps for my computer, then run the demo with the
made-up test scan to check that it works. Explain each step in plain language before you
run it, and ask me before installing anything system-wide.

Privacy rules: do not open, read, list, upload or describe any of my medical scan files or
any results built from them. Only work with this app folder and the made-up test scan.
```

4. Once the demo works, **build your own scan yourself** (Steps 3 to 5 above), or keep the
   assistant out of your scan folder.

**Why that last step matters:** AI assistants send what they read to their company's servers to
think about it. Setting up the software is fine to share. Your scan, and the 3D model made from
it, are personal health information. Keep them away from any online service, including AI
assistants, unless you have decided you are comfortable with that.

---

## Your privacy

**In short:** Anatomical Studio was designed to keep your scan private. It is also a
hobby project, made by someone with an interest in the patient community, and **not a
professionally audited, high-security system**. Please read
[the full privacy notes](app/PRIVACY.md). The main points:

**What it does to protect you**

- Your scan is processed **only on your computer**. Nothing is uploaded, and there's no
  account, tracking or usage statistics.
- While it works on your scan, each step runs in a **locked-down sandbox with no internet
  access**, and stops if it can still reach a network.
- Your **name, ID numbers, dates and other details** from the scan's records are not copied into
  the results.
- Result files are readable only by your own user account on the computer.

**What it can't do**

- It **can't protect a computer that isn't secure**. Anyone who can use your computer account
  can open your results.
- It has **not had an independent security review**. It was built carefully, with AI coding
  assistants, but it is not certified for anything.
- Your results **are your scan**, in a new form. If you share the viewer file, you share your
  anatomy. Faces are not blurred or removed (it's your own scan, for your own use).
- **Cloud backups** (iCloud, Dropbox, OneDrive, Google Drive) may copy your results off your
  computer if they sync the folder where they're saved.
- **Setup uses the internet** to download the software and the segmentation model. Your scan is
  never involved in that.

---

## Questions

**Is it free?** Yes. It's open source under the Apache-2.0 licence.

**Do I need to understand coding or GitHub?** No. Download, unzip, double-click (Mac) or paste
three commands (Linux). An AI assistant can help, as described above.

**Windows?** Not yet. If you'd like to help make it work on Windows, please
[get in touch](CONTRIBUTING.md).

**It says my scan is "held". What does that mean?** It found the images but can't build that
particular series, and tells you why: for example, a scout image (the flat preview picture), a
gap between slices, or a compressed format. Try another series from the same disc.

**A structure is missing or looks wrong.** The model makes mistakes, especially on unusual
anatomy, after surgery, or on thick or low-dose scans. It says nothing about your health.

**Can I show the 3D model to my doctor?** You can share it like any picture of yourself, but it is
not a medical image and your doctor should rely on the original scan and report.

**Can I 3D print it?** The Blender file has every structure as a separate object, and Blender can
export them for printing. It's for art and display, not medical use.

**It's slow or stops.** Close other programs. Long scans (whole legs, chest to pelvis) need 32 GB
of memory. See the troubleshooting tables in [README](app/README.md) and
[the Mac guide](app/INSTALL-MAC.md).

---

## Help make it better

**Your ideas, questions and help are warmly welcome**, whether you're a patient, a carer, a
clinician, an artist, a teacher or a developer. You don't need to write code to help: telling us
what was confusing is just as valuable. See [CONTRIBUTING.md](CONTRIBUTING.md).

**Please never post your scan, screenshots of it, or health details on GitHub.** Everything there
is public.

---

## Words you might see

| Word | Meaning |
|---|---|
| **GitHub** | A website where software projects are shared. You can download from it without an account. |
| **Repository ("repo")** | The project's page and files on GitHub. |
| **Release** | A finished, downloadable version of the software. |
| **Zip file** | A single file holding a whole folder. Double-click to unpack it. |
| **Terminal** | A window where you type commands. On a Mac it's in Applications > Utilities. |
| **CT scan** | A series of X-ray images that together show the inside of the body in slices. |
| **DICOM** | The standard file format hospitals use for medical images. |
| **Series** | One set of slices from a scan. A disc often holds several. |
| **Segmentation** | Working out which parts of the scan are which organ, bone or vessel. |
| **Blender** | Free 3D art software, from [blender.org](https://www.blender.org). |
