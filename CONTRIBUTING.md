# Contributing

**Your input and collaboration are warmly encouraged.** Anatomical Studio is a hobby project made
for, and hopefully with, the patient community. It gets better every time someone says "this
confused me", "this would be lovely" or "I fixed this".

You don't need to be a programmer to help.

## Ways to help

- **Tell us how it went.** Did setup work? Where did you get stuck? Which words made no sense?
  Plain feedback from first-time users is the most valuable thing we can get.
- **Suggest ideas.** New views, better colours, easier steps, other scan types, other languages.
- **Report problems.** Something crashed, a scan was refused, a shape looks wrong.
- **Test on your computer.** Especially **Macs** (the Mac version hasn't been tested on a real Mac
  yet) and **Windows** (not supported yet: help wanted).
- **Improve the guides.** Fix a typo, clarify a step, add a screenshot of the app's controls.
- **Write code.** Bug fixes, features, tests, packaging.
- **Share your expertise.** Clinicians, radiographers, anatomists, artists, educators and
  accessibility experts: your eye for what's right or missing is invaluable.

## How to get in touch

Everything happens on the project's GitHub page. You'll need a free
[GitHub account](https://github.com/signup).

1. Go to the **[Issues](https://github.com/socialdajohnson-rgb/anatomical-studio/issues)** tab.
2. Click **New issue** and pick the form that fits: help with setup, a problem, or an idea.
3. Fill it in and submit. That's it.

## Please keep yourself safe

**GitHub is public. Anyone in the world can read issues.** Never post:

- your CT scan or any of its files;
- screenshots, renders or exports of your scan or 3D model;
- your name, date of birth, hospital, diagnosis or other health details;
- the contents of `report.json` from your own scan.

Describing the problem in words is enough: for example, "chest CT, about 300 slices, it stopped
while segmenting". If you need to show something, reproduce it with the built-in test scan
(`studio.sh demo`) or a public scan.

## For developers

- The app lives in [`app/`](app/): see [app/docs/ENGINEERING.md](app/docs/ENGINEERING.md) for how
  it fits together, and [app/README.md](app/README.md) for setup.
- Run the tests with the app's own Python:
  `"$RUNTIME/bin/python" -I -m unittest discover -s app/tests`
  (`$RUNTIME` is the `runtime` folder inside the app's data folder).
- Use **public or fabricated data only** in code, tests, examples and issues. Never commit
  scans or anything derived from a real person's scan.
- Keep the privacy design intact: scan-reading stages run without network access, results carry
  no header identifiers, nothing is uploaded. Changes that touch this deserve extra care and a
  clear explanation.
- Keep it friendly for non-technical users: plain words, clear messages, sensible defaults.
- Pull requests are welcome. For bigger changes, open an issue first so we can talk it through.

## Be kind

Many people here are patients, sometimes dealing with difficult health news. Be patient,
welcoming and respectful. Don't offer medical interpretations of anyone's scan.

By contributing you agree that your contribution is licensed under the project's
[Apache-2.0 licence](LICENSE).
