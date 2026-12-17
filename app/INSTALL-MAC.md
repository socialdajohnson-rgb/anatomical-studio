# Installing Anatomical Studio on a Mac

Anatomical Studio turns a CT scan (a folder of DICOM files, for example copied from a hospital
CD) into a 3D model you can explore in your browser and edit in Blender. Everything runs on
your Mac; the scan never leaves it.

> **Preview status.** Release 0.9.0 was built and tested on Linux. The Mac launcher, packages
> and network isolation are included, but they have not yet been run on a real Mac. If a step
> below fails, note the message and the step number.

## What you need

| | |
|---|---|
| Mac | Apple silicon (M1, M2, M3, M4 or later). Intel Macs are not supported. |
| macOS | 14 (Sonoma) or later. Check with  > About This Mac. |
| Memory | 16 GB minimum; 32 GB for long scans (whole legs, chest to pelvis). |
| Disk | 25 GB free. |
| Internet | Only for the one-time setup (about 1.8 GB). Building scans is offline. |
| Blender | Optional, for the editable 3D scene. Version 4.2 or later. |

## 1. Optional: install Blender

Download Blender for **macOS Apple Silicon** from blender.org, open the `.dmg`, and drag
**Blender** into **Applications**. Anatomical Studio looks for it at
`/Applications/Blender.app`. Without Blender you still get the browser viewer.

## 2. Unzip

Double-click `AnatomicalStudio-0.9.0.zip` in Downloads. You get a folder
`AnatomicalStudio-0.9.0`. You can move it anywhere, for example into your home folder.

## 3. Allow the launcher to open (first time only)

The app is not signed by Apple, so macOS blocks it the first time.

1. Double-click **Start.command** in the folder. macOS says it cannot verify the app. Click
   **Done** (or **Cancel**). Do not move it to the Bin.
2. Open  > **System Settings** > **Privacy & Security**. Scroll down to the message about
   "Start.command" and click **Open Anyway**. Confirm with your password or Touch ID.
3. Double-click **Start.command** again and click **Open**.

Alternative in Terminal (does the same thing for the whole folder):

```bash
xattr -dr com.apple.quarantine ~/Downloads/AnatomicalStudio-0.9.0
```

## 4. Setup (once, about 10 to 20 minutes)

A Terminal window opens, then a dialog asks **Install the local 3D preview?** Click
**Install**. Setup downloads a private Python runtime, 114 pinned packages and the
segmentation models. Every file is checked against a fixed SHA-256 fingerprint, and
everything is stored in `~/Library/Application Support/Anatomical Studio`. When it says
**Setup complete**, the dialogs start.

## 5. Try it with test shapes

Click **Test**. This runs the real model on fabricated shapes (no person) and takes a few
minutes. When it finishes, click **Open viewer**. If you see 3D shapes you can rotate, the
installation works.

## 6. Build your own scan

1. Copy the CT folder from the disc or USB stick to your Mac (reading straight from a disc is
   slow). If macOS asks whether Terminal may access a folder or removable volume, click
   **Allow**.
2. Double-click **Start.command**, click **Choose CT folder**, and pick the folder. Subfolders
   are searched.
3. If the folder holds several series, pick one. The one with the most slices is usually best.
   Series that cannot be built are listed in the Terminal window with the reason.
4. Wait. Segmentation time depends on the size of the scan and the device. Keep the Mac awake
   and plugged in. Press Control-C in the Terminal window to cancel.
5. Click **Open viewer** or **Show folder**.

## Where the results go

`~/Anatomical Studio/<name>-<date>/` in your home folder (deliberately not Documents, which
iCloud may sync):

```
<name> viewer.html   open in Safari, Chrome or Firefox
<name>.blend         open in Blender (if Blender was found)
report.json          what was built
```

The results contain your scan. Keep them private; don't move them into iCloud Drive, Dropbox or
similar unless you mean to.

## Viewer controls

Drag to rotate, right-drag or Shift-drag to pan, scroll or pinch to zoom. The view buttons set
standard directions; **Whole view** removes all cuts; **Reset** restores everything. Under
*Section planes*, choose which side of each plane to remove. Untick a body system to hide it, or
open it to show single structures. **Save image** saves a picture.

## Good to know

- **Not for diagnosis.** Shapes are automatic estimates and can miss or mislabel structures.
- **Supported scans:** uncompressed CT DICOM. Compressed discs (JPEG, JPEG 2000, RLE) are listed
  as held; convert them first (for example with `gdcmconv --raw`).
- **No network while building.** Each step runs in a macOS sandbox that blocks network access
  and can only write to its own temporary folder. It stops if it can still reach a network.
- **Faces are not removed.** It is your own scan, for your own use.

## Troubleshooting

| Message | What to do |
|---|---|
| "This preview needs an Apple silicon Mac running natively." | Intel Mac, or Terminal set to open using Rosetta: Finder > Applications > Utilities > Terminal > Get Info, untick **Open using Rosetta**. |
| "Incomplete or changed download." | A file in the folder was changed. Unzip a fresh copy. |
| "Please free up 25 GB and try again." | Free disk space, then double-click Start.command again. |
| "An incomplete runtime exists." | Setup was interrupted. In Finder, Go > Go to Folder, enter `~/Library/Application Support/Anatomical Studio`, move the `cpython-3.12.16` folder to the Bin, and start again. |
| "Setup could not finish." | Usually the network dropped. Double-click Start.command to retry; finished downloads are kept. |
| "Stopped while segmenting" | Usually memory. Close other apps and retry. |
| No Blender scene | Install Blender 4.2 or later in Applications. The viewer is complete without it. |
| Viewer page is blank | Use a current browser with hardware acceleration on. |

## Getting help

An AI assistant such as Claude or Codex can walk you through these steps; the
[getting started guide](https://github.com/socialdajohnson-rgb/anatomical-studio/blob/main/GETTING-STARTED.md#install-with-claude-or-codex)
has a ready-made message to paste in. Keep the assistant away from your scan files: what it reads
is sent to its company's servers. Questions and feedback are welcome on the
[project's issues page](https://github.com/socialdajohnson-rgb/anatomical-studio/issues)
(public: never post your scan or health details). Privacy details: [PRIVACY.md](PRIVACY.md).

## Removing it

Move the `AnatomicalStudio-0.9.0` folder and
`~/Library/Application Support/Anatomical Studio` to the Bin. Your results in
`~/Anatomical Studio` stay until you delete them.

## For Terminal users

To try the Apple GPU through Metal, run `STUDIO_DEVICE=mps ./Start.command`. The Terminal shows
which device is in use. A fabricated scan was verified on an Apple M5. If Metal is unavailable
or a scan runs out of shared memory, retry with `STUDIO_DEVICE=cpu ./Start.command`.

After setup, the same commands as on Linux are available:

```bash
cd ~/Downloads/AnatomicalStudio-0.9.0
PY="$HOME/Library/Application Support/Anatomical Studio/cpython-3.12.16/python/bin/python3.12"
"$PY" -I studio/studio.py doctor
"$PY" -I studio/studio.py list ~/CT/disc
"$PY" -I studio/studio.py build ~/CT/disc --series 3 --name Chest --render --device mps
```
