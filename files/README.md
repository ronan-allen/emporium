[← Emporium](../README.md)

# Files and media

Run from the directory you want to process. Use Python 3.10+ and curl on Linux or macOS. The Windows commands use the Python launcher and PowerShell 7.3+ with standard native argument passing. See [private access](../README.md#how-the-commands-work) if raw downloads return 404.

## Organize files and folders

[organize.py](organize.py) works one level at a time. It skips dotfiles and symlinks. All four modes preview changes by default. Review the plan, then append `--apply` after the mode inside the command. Back up important files first. A conflict stops the initial plan, but a failure during a move can leave earlier moves in place.

| Mode | Example |
| --- | --- |
| `trim` | Remove leading spaces from folder names |
| `brackets` | Rename `Film (2025) [HD] {cut}` to `Film` |
| `file` | Move `Film.mkv` to `Film/Film.mkv` |
| `subtitles` | Move `Film.srt` into an existing `Film/` |

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py) && python3 -IB -c "$src" trim )
```

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py) && python3 -IB -c "$src" brackets )
```

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py) && python3 -IB -c "$src" file )
```

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py) && python3 -IB -c "$src" subtitles )
```

## Create comic archives

[create-cbz.py](create-cbz.py) writes one CBZ per visible, nonempty child folder. It verifies the ZIP contents, skips existing archives and keeps the source folders. Use a filesystem supporting hard links. The optional `--delete-originals` flag requires typing `DELETE` for each converted folder.

```sh
( src=$(curl -fsSL https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/create-cbz.py) && python3 -IB -c "$src" )
```

## Windows PowerShell

Change `file` to any mode above. Use PowerShell 7.3+ so quotes in the Python source survive native argument passing.

```powershell
& { $src = Invoke-RestMethod -ErrorAction Stop 'https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py'; py -3 -IB -c $src file }
```

```powershell
& { $src = Invoke-RestMethod -ErrorAction Stop 'https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/organize.py'; py -3 -IB -c $src subtitles }
```

```powershell
& { $src = Invoke-RestMethod -ErrorAction Stop 'https://raw.githubusercontent.com/ronan-allen/emporium/e73c5c5236d2c49b0cc88e587b67aca06a15a389/files/create-cbz.py'; py -3 -IB -c $src }
```
