# Troubleshooting

The app's top screen shows a log for every job; most answers are in there. Its own output (startup errors,
crashes) goes to the terminal you started it from, or to `~/Library/Logs/rgds-flasher.log` when launched
from Raycast.

## The RG DS shows a black screen

- **Boot config set for the wrong device.** Select the card: if *Boot config* shows anything other than your
  device, press **Fix**. A freshly downloaded image always starts out set for the Powkiddy X55.
- **First boot is slow.** It can take a few minutes before the logo appears, especially on slower cards.
  Leave it on the charger.
- **The release misbehaves.** Pick an older version in the *Version* menu (20261001 has a good track record
  on the RG DS) and reflash with the backup ticked.
- **It booted before and suddenly doesn't** (often after the battery died): press **B · Repair**.

## Games don't show up on the RG DS

- Use **See what's on it**. The log's *Games folder ROCKNIX uses* line should say
  `/storage/games-internal/roms`.
- The card must have booted once after flashing. Until then there's no games folder, and the log says so.
- A system folder that doesn't exist on the card is skipped, and the log lists which ones.
- Games copied by versions before 0.2 went into a hidden `/roms` folder. They're harmless; copy them again
  with **X**.

## "Operation not permitted" or "Permission denied"

- The card steps need the Terminal (or iTerm) password window. If macOS asks whether the app, your
  terminal or Raycast may control Terminal or iTerm, click **OK**. To change it later: System Settings → Privacy & Security → Automation.
- If macOS asks about access to a removable volume, Downloads or Documents, allow it. That's for the
  `ROCKNIX` drive and your games folder.
- You shouldn't need Full Disk Access.

## "Inode bitmap checksum does not match" or e2fsck errors

The storage partition wasn't shut down cleanly. **B · Repair** fixes it, and **X**/**Y** run the same check
first. From a terminal: `sudo "$(brew --prefix e2fsprogs)/sbin/e2fsck" -f -y /dev/diskNs2`, where
`diskN` is the card (`diskutil list` shows it).

## The card won't eject

Spotlight often holds a freshly mounted `ROCKNIX` drive for a few seconds. The app retries and then forces
it. If the log still says it couldn't, eject **ROCKNIX** in Finder before pulling the card.

## Raycast (optional launcher)

- **The command doesn't appear:** add the `raycast/` folder inside the repo (not the repo root) as a script
  directory.
- **Nothing happens:** check `~/Library/Logs/rgds-flasher.log`. *uv not found* means
  `brew install uv`.
- **Old icon or title:** remove and re-add the script directory.

## The app says it's already running, but no window opens

Open the URL printed in the terminal or log, or quit it: `pkill -f rgds-flasher`. A stale
`~/Library/Application Support/RGDSFlasher/running.json` is ignored automatically.
