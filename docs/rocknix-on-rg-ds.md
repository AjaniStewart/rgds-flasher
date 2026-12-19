# ROCKNIX on the Anbernic RG DS: notes

What we learned getting ROCKNIX onto an RG DS from a Mac (December 2026). The app relies on all of this.

## Which image

Use the **RK3566 "Specific"** image from the [ROCKNIX releases](https://github.com/ROCKNIX/distribution/releases):
`ROCKNIX-RK3566.aarch64-<date>-Specific.img.gz`. The release table lists it for the Powkiddy X55, Powkiddy
X35s, Anbernic RG DS and RG DS Plus.

## The boot config (the usual cause of a black screen)

Because that image is shared, its `extlinux/extlinux.conf` (on the FAT `ROCKNIX` partition) points at the
X55's device tree:

```
FDT /device_trees/rk3566-powkiddy-x55.dtb
```

On an RG DS that means a black screen. Point it at the RG DS instead:

```
FDT /device_trees/rk3568-anbernic-rg-ds.dtb        # RG DS Plus: rk3568-anbernic-rg-ds-plus.dtb
```

The release notes don't mention this, but RG DS install guides do (for example
[this gist](https://gist.github.com/ggtylerr/75750b7b26627d6b9cd95edf12b6b92d) and
[Micah's Malware Club](https://micahflack.com/FqGCxrKsUnCm)). The app sets it after every flash, and its
**Fix boot config** button sets it on an existing card.

## First boot

Insert the card with the device off and power on. ROCKNIX runs an install step, grows the `STORAGE`
partition to fill the card (logged in `fs-resize.log` on the FAT partition), reboots and loads
EmulationStation ([ROCKNIX install docs](https://rocknix.org/play/install/)). It can take a few minutes
before the logo appears. Reports from RG DS owners: one had a November build go black after the logo while
20261001 booted reliably ([marius.blog](https://marius.blog/rocknix-mangmi-air-x-anbernic-rg-ds/)), and
SanDisk Ultra cards reportedly don't boot.

## Where games go

On a single-card setup the real folder is **`/storage/games-internal/roms/<system>`**. `/storage/roms` is
a view of it ([ROCKNIX: adding games](https://rocknix.org/play/add-games/),
[FriendlyELEC wiki](https://wiki.friendlyelec.com/wiki/index.php/Getting_Started_with_ROCKNIX/zh)). Files
written to a plain `/roms` folder on the partition are hidden while ROCKNIX runs. On the card, the folder
names are EmulationStation's lowercase system IDs (`gba`, `nds`, `3ds`, `snes`, `psx`, `bios`, …), they're
case-sensitive, and you should copy into the folders that already exist rather than create new ones.

## Working with the card on macOS

- macOS can't write ext4. Use e2fsprogs (`brew install e2fsprogs`); Homebrew doesn't put the tools on
  your `PATH`, they're in `$(brew --prefix e2fsprogs)/sbin` (`e2fsck`, `debugfs`, `mke2fs`). With MacPorts
  they're in `/opt/local/sbin`.
- `sudo` from a terminal can open the partitions:
  `sudo "$(brew --prefix e2fsprogs)/sbin/debugfs" -R 'ls -l /games-internal/roms' /dev/diskNs2`, where
  `diskN` is the card (`diskutil list` shows it).
- Processes started via the macOS administrator dialog can't (*Operation not permitted*).
  `/usr/libexec/authopen` works for writing the whole disk, but tools can't reuse its descriptor through
  `/dev/fd`.
- After the `ROCKNIX` volume mounts, Spotlight (`mdsync`) can briefly block ejecting it. Retry, or eject in
  Finder.

## Recovering from an unclean shutdown

A dead battery or pulling the card while ROCKNIX runs can leave the ext4 journal unreplayed. `debugfs` then
fails with *Inode bitmap checksum does not match bitmap*. Fix it with:

```bash
sudo "$(brew --prefix e2fsprogs)/sbin/e2fsck" -f -y /dev/diskNs2   # diskN is the card: see diskutil list
```

The app runs this automatically before reading or writing games. A note that the "last mount time is in
the future" is harmless; the RG DS's clock just runs ahead.
