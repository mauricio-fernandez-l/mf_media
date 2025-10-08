# MF Media

<p align="center">
	<img src="./mf_media/assets/icon.png" alt="MF Media icon" width="80" />
</p>

My personal package for media tools, e.g., reorganizing a folder with subfolders, photos and videos.

![Screenshot](./images/screenshot.png)

## Installation

Python must be available in the command line. Run the script `install.bat`. This script does the following 

* Creates a python environment
* Installs all dependencies
* Creates a desktop shortcut to the GUI

## Usage

### GUI 

Start with desktop shortcut. 

### CLI

Run the command without arguments to see the available options:

```powershell
mf_media -h
```

Check the installed release details any time:

```powershell
mf_media --version
```

Reorganize media in the current folder based on timestamp metadata:

```powershell
mf_media -r -f .
```

Limit the reorganize step to files ordered by their file name pattern:

```powershell
mf_media -r -f "C:\\Users\\Mauricio\\Pictures" -ri 1
```

Keep the original folder untouched by copying files into the reorganized
structure instead of moving them:

```powershell
mf_media -r -f "C:\\Users\\Mauricio\\Pictures" --copy
```

When experimenting with alternate time sources (`-ri` other than `0`), keep the
default reorganized folder (`_reorganized`) in sync by copying the alternate
results into it immediately:

```powershell
mf_media -r -f "C:\\Users\\Mauricio\\Pictures" -ri 2 --merge-into-default
```

The intermediate `_reorganized_<choice>` folder is removed automatically once the
merge succeeds, so you only need to review the default `_reorganized` tree.

Progress feedback: the command-line workflow displays a `tqdm` progress bar when
reorganizing, giving you a live count of processed files. The GUI mirrors this
with a built-in progress bar that updates in real time.

Compress photos and videos in a directory, keeping the originals optimized in-place:

```powershell
mf_media -c -f "D:\\Backups\\Family"
```