[🇧🇷 Português](README.md) · 🇺🇸 English

# Pomar Image Capture

Import photos and videos from cameras, iPhone, phones and memory cards, and scan documents.

Part of **[Pomar OS](https://github.com/Pomar-OS/pomar-os)**, which brings the Mac way of working to any computer running Ubuntu 24.04, especially old Macs. Development happens in `pomar-os`; this repository is a copy synced on every release, for anyone who wants to study or reuse just this program. The interface is in Brazilian Portuguese (in Pomar OS this app is called **Captura de Imagem**).

![Image Capture](https://raw.githubusercontent.com/Pomar-OS/pomar-os/main/docs/imagens/captura-de-imagem.webp)

## What it does

- Cameras, iPhone, Android phones and memory cards show up in the sidebar when connected
- Photos and videos as icons (with a size slider) or as a list: name, date, size and dimensions
- “Import To:” Pictures, Photos, Desktop or another folder; Import and Import All, with progress
- A green check on what was already imported; nothing is copied twice
- “Delete after import” starts off and always asks for confirmation
- Scanner: overview, area selection, Color / Black & White / Text, resolution and Detect Separate Items
- Scans to JPEG, PNG, TIFF or PDF (several pages in one document)
- Ubuntu engines: GVFS (MTP, PTP, iPhone), gphoto2, libimobiledevice and SANE

## Shortcuts

| Shortcut | What it does |
|---|---|
| ⌘1 / ⌘2 | icons / list |
| ⌘+ / ⌘− | bigger / smaller thumbnails |
| Space | Quick Look |
| ⌘↩ / ⇧⌘↩ | import / import all |
| ⌘A | select all |
| ⌘R | look for devices |
| ⌘E | eject |
| ⌃⌘S | show / hide the sidebar |

## Use

The easiest way is to install the whole of Pomar OS: see the [install guide](https://github.com/Pomar-OS/pomar-os/blob/main/docs/INSTALL.en.md).

To study or run just this program on Ubuntu 24.04 with KDE Plasma 5, the code is in `src/` (with `src/comum/`, the library shared by the apps). Dependencies for each app are listed in step `75-macos.sh` of pomar-os.

The names shown on screen come from the brand package (`src/comum/marca.py`).

## Tests

The `teste_*.py` files run headless (`QT_QPA_PLATFORM=offscreen`) with fake data and services.

## License and authors

GPL-3.0. Created by **Alan Grossi** and **Claude** (Anthropic), 2026.

