# foliate-js (vendored)

- Source: https://github.com/johnfactotum/foliate-js
- Commit: 78914aef4466eb960965702401634c2cb348e9b1 (2026-05-01)
- License: MIT (LICENSE in this folder)
- Bundled by foliate-js: `vendor/zip.js` from zip.js (BSD-3-Clause, `vendor/LICENSE-zip.js.txt`)
  and `vendor/fflate.js` from fflate (MIT, `vendor/LICENSE-fflate.txt`).

Copied: the renderer and the EPUB, MOBI/AZW3, FB2 and CBZ readers (`view.js` and the
modules it imports) and `vendor/zip.js`, `vendor/fflate.js`. All unchanged except:

- `paginator.js`: `View.render()` and `View.expand()` return early when the frame's
  document has no root element or `<body>` yet. A resize or attribute change during a
  section load otherwise throws "Cannot destructure property 'style' of 'el' as it is
  null".
- `paginator.js`: `#turnPage()` unlocks even when a turn fails, and stays put when there is
  no section that way. Turning past either end of a scrolled book otherwise threw, and
  every later move was ignored.

Both are in `tools/patches/foliate-paginator.patch`, which the vendor script applies.

Left out: `pdf.js` and `vendor/pdfjs` (Avid does not read PDFs), `tts.js`,
`opds.js`, `dict.js`, `quote-image.js`, `ui/`, the demo `reader.html`/`reader.js`,
tests and build files.

To update, run `tools/vendor_foliate.sh <commit>` and review the diff.
