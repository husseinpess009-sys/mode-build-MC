# RMAAD Mod Builder

Build Fabric / Gradle mod projects inside **Termux** with one command.

## Features

- Simple menu that lists the mod projects found in your Download folder
- Accepts a `.zip` file or a project folder
- Installs Java (OpenJDK 21) and Gradle if they are missing
- Creates `gradlew` if the project does not include it
- Shows a clean progress line and saves the raw output to a log file
- Copies the finished `.jar` to your Download folder
- Creates a short error report when a build fails

## Requirements

- Android device with Termux
- Python (`pkg install python`)
- Internet connection
- Storage permission for Termux

## Usage

Put `build_moded.py` and your mod `.zip` in the Download folder, then run:

```bash
termux-setup-storage
pkg install python
cd ~/storage/downloads
python build_moded.py
```

Pick your mod from the list. You can also pass it directly:

```bash
python build_moded.py my-mod.zip
python build_moded.py ~/my-project-folder
```

## Output

| Item | Location |
|---|---|
| Built mod (`.jar`) | `~/storage/downloads/` |
| Unzipped projects | `~/mod-builds/<zip name>/` |
| Full log | `~/mod_build.log` |
| Error report | `~/storage/downloads/build_error.txt` |

## Disclaimer

This tool is provided "as is", without any warranty. Building a project runs its build scripts on your device, so only build projects from sources you trust.

## License

**Copyright © 2026 RMAAD. All rights reserved.**

You may not publish, re-upload, redistribute or sell this project, in whole or in part, without prior permission from the owner.

## Contact

**Owner:** RMAAD
**Email:** [husseinpess009@gmail.com](mailto:husseinpess009@gmail.com)
