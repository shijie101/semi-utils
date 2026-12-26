# Third-party notices

This file is a summary of third-party components; the full license texts stay authoritative. It is provided for attribution and convenience, not legal advice.

## Upstream project

- **Semi-Utils** (v1 / build 1521) — https://github.com/leslievan/semi-utils — Apache License 2.0, copyright leslievan and contributors.
- This is an unofficial GUI derivative. See [LICENSE](LICENSE) and [NOTICE](NOTICE). Original upstream files remain under their original license. The sample pictures and layout thumbnails derive from the upstream repository.

## ExifTool 12.60

- Program: `exiftool/exiftool.exe`, the Windows self-contained ExifTool 12.60 distribution from the upstream Semi-Utils v1 build 1521 package.
- Copyright 2003–2023 Phil Harvey. ExifTool is free software; you can redistribute it and/or modify it under the same terms as Perl itself (GNU General Public License v1.0 or the Perl Artistic License).
- Project: https://exiftool.org/ ; README and license texts: `licenses/exiftool/README-12.60.txt`, `licenses/exiftool/GPL-1.0-only.txt`, `licenses/exiftool/Artistic-1.0-Perl.txt`.

## Qt for Python (PySide6 / Shiboken)

- **PySide6-Essentials 6.12.1**, **shiboken6 6.12.1**; copyright The Qt Company Ltd. and contributors.
- SPDX license expression: LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only. This distribution relies on the **LGPL-3.0-only** option. The Qt libraries remain separate, dynamically loaded binaries under `_internal/PySide6` and `_internal/shiboken6` and can be replaced by a compatible build.
- LGPL-3.0 text: `licenses/gnu/LGPL-3.0-only.txt`; GPL-3.0 text: `licenses/gnu/GPL-3.0-only.txt`; package notices: `licenses/python/pyside6_essentials-6.12.1/` and `licenses/python/shiboken6-6.12.1/`.
- Corresponding source for Qt and Qt for Python: https://code.qt.io/cgit/pyside/pyside-setup.git and https://download.qt.io/ .

## Python runtime

- **Python 3.13.17** runtime and standard library, copyright Python Software Foundation; licensed under the PSF License Agreement Version 2. Full text: `licenses/python/Python-3.13.txt`. Project: https://www.python.org/ .

## Fonts

- `fonts/AlibabaPuHuiTi-2-45-Light.otf` and `fonts/AlibabaPuHuiTi-2-85-Bold.otf`: Alibaba PuHuiTi 2.0. Alibaba’s official font page (https://www.alibabafonts.com/) offers the font family for free commercial use. The upstream project did not ship a separate standalone font-license file; if redistributing or modifying the font itself, check the current official font terms.
- `fonts/Roboto-Regular.ttf`, `Roboto-Light.ttf`, `Roboto-Medium.ttf`, `Roboto-Bold.ttf`: Roboto, Apache License 2.0, https://fonts.google.com/specimen/Roboto . The upstream project did not ship a standalone Roboto license file; the Apache-2.0 text is in `LICENSE`.

## Logos and trademarks

- `logos/` and `gui_assets/logo.ico` contain brand marks for identification of camera manufacturers (e.g. Canon, Nikon, SONY, FUJIFILM, Apple) and the original project logo. These are trademarks of their respective owners; redistributing them does not imply endorsement or a trademark license.
- The logos and sample pictures are redistributed unmodified as part of the upstream repository, which is licensed under Apache-2.0. Brand rights are separate from that copyright license.

## Python packages in the Windows bundle

| Component | Version | License | License text under `licenses/python/` |
| --- | --- | --- | --- |
| PySide6-Essentials | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (this distribution selects LGPL-3.0-only) | `pyside6_essentials-6.12.1/` + `../gnu/` |
| shiboken6 | 6.12.1 | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (LGPL chosen) | `shiboken6-6.12.1/` + `../gnu/` |
| Pillow | 13.0.0 | MIT-CMU | `pillow-13.0.0/LICENSE` |
| NumPy | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | `numpy-2.5.5/LICENSE.txt` (+ bundled notices) |
| PyYAML | 6.0.5 | MIT | `pyyaml-6.0.5/LICENSE` |
| tqdm | 4.70.2 | MPL-2.0 AND MIT | `tqdm-4.70.2/LICENCE` |
| python-dateutil | 4.0.0 | BSD-3-Clause (includes Apache-2.0 portions) | `python_dateutil-4.0.0/LICENSE` |
| requests | 2.34.2 | Apache-2.0 | `requests-2.34.2/LICENSE` |
| urllib3 | 2.8.1 | MIT | `urllib3-2.8.1/LICENSE.txt` |
| idna | 3.22 | BSD-3-Clause | `idna-3.22/LICENSE.md` |
| certifi | 2026.11.20 | MPL-2.0 | `certifi-2026.11.20/LICENSE` |
| charset-normalizer | 3.5.3 | MIT | `charset_normalizer-3.5.3/LICENSE` |
| setuptools | 84.2.1 | MIT | `setuptools-84.2.1/LICENSE` |
| tomli | 2.5.0 | MIT | `tomli-2.5.0/LICENSE` |
| tzdata | 2026.6 | Apache-2.0 | `tzdata-2026.6/LICENSE` |

### Build-time tools

These tools are used to build the release; some license texts are included for completeness:

| Component | Version | License | License text under `licenses/python/` |
| --- | --- | --- | --- |
| PyInstaller | 6.22.3 | GPL-2.0-or-later with PyInstaller’s special exception | `pyinstaller-6.22.3/COPYING.txt` |
| pyinstaller-hooks-contrib | 2026.11 | Apache-2.0 OR GPL-2.0-only | `pyinstaller_hooks_contrib-2026.11/LICENSE` |
| altgraph | 0.17.5 | MIT | `altgraph-0.17.5/LICENSE` |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause | `packaging-26.4/LICENSE`, `LICENSE.APACHE`, `LICENSE.BSD` |
| pefile | 2024.8.26 | MIT | `pefile-2024.8.26/LICENSE` |
| pywin32-ctypes | 0.2.3 | BSD-3-Clause | `pywin32_ctypes-0.2.3/LICENSE.txt` |

All license files are also indexed by their original package names under `licenses/python/`.