# Third-party notices

Avid is free software under the GNU General Public License, version 3 or later
(`GPL-3.0-or-later`, see [LICENSE](LICENSE)). It includes, or is distributed with, the
works below. Each keeps its own license; all of them allow use in a GPLv3 program.

## Included in this repository

| Work | Where | License | Notice |
|---|---|---|---|
| [foliate-js](https://github.com/johnfactotum/foliate-js) by John Factotum | `avid/web/foliate-js/` | MIT | `avid/web/foliate-js/LICENSE` |
| [zip.js](https://github.com/gildas-lormeau/zip.js) by Gildas Lormeau (bundled in foliate-js) | `avid/web/foliate-js/vendor/zip.js` | BSD-3-Clause | `avid/web/foliate-js/vendor/LICENSE-zip.js.txt` |
| [fflate](https://github.com/101arrowz/fflate) by Arjun Barrett (bundled in foliate-js) | `avid/web/foliate-js/vendor/fflate.js` | MIT | `avid/web/foliate-js/vendor/LICENSE-fflate.txt` |
| [Inter](https://github.com/rsms/inter), The Inter Project Authors | `avid/assets/fonts/Inter-*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-Inter.txt` |
| Avid Serif, made from [Merriweather](https://github.com/EbenSorkin/Merriweather) by Sorkin Type Co. | `avid/assets/fonts/AvidSerif-*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-Merriweather.txt` |
| [Literata](https://github.com/googlefonts/literata), The Literata Project Authors | `avid/assets/fonts/Literata*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-Literata.txt` |
| [EB Garamond](https://github.com/octaviopardo/EBGaramond12), The EB Garamond Project Authors | `avid/assets/fonts/EBGaramond*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-EBGaramond.txt` |
| [Atkinson Hyperlegible](https://www.brailleinstitute.org/freefont/), Braille Institute of America | `avid/assets/fonts/AtkinsonHyperlegible-*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-AtkinsonHyperlegible.txt` |
| [OpenDyslexic](https://opendyslexic.org/) by Abbie Gonzalez | `avid/assets/fonts/OpenDyslexic-*` | SIL OFL 1.1 | `avid/assets/fonts/OFL-OpenDyslexic.txt` |

foliate-js is copied at a fixed commit with one small fix; `avid/web/foliate-js/VENDOR.md`
lists what was copied and changed.

**Avid Serif** is a Modified Version of Merriweather under the OFL: Avid cuts static
Regular, Bold and Italic weights from the Merriweather variable fonts
(`tools/make_font_instances.py`, sources in `tools/fonts-src/`), because Qt lists only a
variable font's default instance. "Merriweather" is a Reserved Font Name, so the cut
weights carry their own name. They keep Merriweather's copyright and trademark notices and
its license. Avid Serif is not Merriweather and is not endorsed by its authors.

## Used at run time

These are not in the repository. A source install gets them from PyPI; the Flatpak and the
AppImage include them.

| Package | License |
|---|---|
| [PySide6, Shiboken6](https://www.qt.io/qt-for-python) (Qt for Python) | LGPL-3.0-only (or GPL-2.0/3.0) |
| [Qt 6](https://www.qt.io/), including Qt Quick and Qt WebEngine | LGPL-3.0-only (or GPL-2.0/3.0); Qt WebEngine includes Chromium, under its own BSD-style and other licenses |
| [Pillow](https://python-pillow.org/) | MIT-CMU |
| [watchdog](https://github.com/gorakhargosh/watchdog) | Apache-2.0 |
| [httpx](https://www.python-httpx.org/), httpcore, idna | BSD-3-Clause |
| h11, anyio, sniffio | MIT |
| [certifi](https://github.com/certifi/python-certifi) | MPL-2.0 |
| [defusedxml](https://github.com/tiran/defusedxml) | PSF-2.0 |
| [keyring](https://github.com/jaraco/keyring), jaraco.classes, jaraco.functools, jaraco.context, more-itertools, jeepney | MIT |
| SecretStorage, pycparser | BSD-3-Clause |
| cryptography | Apache-2.0 OR BSD-3-Clause |
| cffi | MIT-0 |

Each package's own license file is installed with it (in its `*.dist-info/` folder).

### Qt and PySide6 (LGPL)

Avid uses Qt and PySide6 unmodified, as separate shared libraries and Python modules, so
you can replace them with your own builds:

- **From source:** install any compatible PySide6 into the environment Avid runs in.
- **Flatpak:** Qt comes from the KDE runtime (`org.kde.Platform` 6.11) and PySide6 with Qt
  WebEngine from the PySide6 BaseApp (`io.qt.PySide.BaseApp` 6.11), both built by Flathub
  from public manifests. The corresponding source is available from Flathub
  (<https://github.com/flathub/io.qt.PySide.BaseApp>, <https://invent.kde.org/packaging/flatpak-kde-runtime>)
  and from the Qt Project (<https://download.qt.io/official_releases/>,
  <https://code.qt.io/>).
- **AppImage:** contains the PyPI wheels of PySide6 6.12, whose source is at
  <https://download.qt.io/official_releases/QtForPython/>.

If you received Avid as a binary and want the source of any LGPL component in the exact
version shipped, open an issue on the Avid repository and it will be provided.
