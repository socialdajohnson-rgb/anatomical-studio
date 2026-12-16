"""macOS front-end: native dialogs around studio.py. Start.command runs this after setup.

The same pipeline as the command line (studio.py), with folder and series chosen in dialogs.
Untested on a Mac at release 0.9.0: see README, "Platform status".
"""
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'studio'))
import studio  # noqa: E402


def dialog(script, *args):
    result = subprocess.run(['/usr/bin/osascript', '-e', script, *args], capture_output=True, text=True)
    if result.returncode:
        raise studio.Stopped('Cancelled.')
    return result.stdout.rstrip('\n')


def choose_series(rows):
    studio.print_rows(rows)
    eligible = [r for r in rows if 'token' in r]
    if not eligible:
        raise studio.Stopped('No supported CT series in that folder. The reasons are listed above.')
    if len(eligible) == 1:
        return eligible[0]['number']
    labels = ['Series %d  •  %d slices  •  %.0f mm long' % (r['number'], r['slices'], r['length_mm'])
              for r in eligible]
    choice = dialog('''on run names
set chosen to choose from list names with title "Anatomical Studio" with prompt "Select one series (the one with the most slices is usually best)."
if chosen is false then return ""
return item 1 of chosen
end run''', *labels)
    if choice not in labels:
        raise studio.Stopped('Cancelled.')
    return eligible[labels.index(choice)]['number']


def main():
    action = dialog('button returned of (display dialog "Anatomical Studio builds a 3D model from a CT scan, '
                    'on this Mac only. Try it first with fabricated shapes (Test). Automatic shapes can be wrong '
                    'or incomplete; never use them for medical decisions. Keep the results private." '
                    'with title "Anatomical Studio" buttons {"Cancel", "Choose CT folder", "Test"} '
                    'default button "Test" cancel button "Cancel")')
    print('Processing on this Mac. Press Control-C here to cancel.', flush=True)
    if action == 'Test':
        dest = studio.main(['demo'])
    elif action == 'Choose CT folder':
        folder = dialog('POSIX path of (choose folder with prompt "Choose the folder with the CT scan '
                        '(DICOM files, for example copied from a CD)")')
        number = choose_series(studio.list_rows(studio.default_home(), folder))
        dest = studio.main(['build', folder, '--series', str(number)])
    else:
        raise studio.Stopped('Cancelled.')
    viewer = next(Path(dest).glob('* viewer.html'))
    answer = dialog('''on run args
return button returned of (display dialog (item 1 of args) with title "Anatomical Studio" buttons {"Done", "Show folder", "Open viewer"} default button "Open viewer")
end run''', 'Finished. The results contain your scan: keep them private. Your usual browser may keep history.')
    if answer == 'Open viewer':
        subprocess.run(['/usr/bin/open', viewer], check=True)
    elif answer == 'Show folder':
        subprocess.run(['/usr/bin/open', dest], check=True)


if __name__ == '__main__':
    try:
        main()
    except studio.Stopped as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        sys.exit('Cancelled.')
