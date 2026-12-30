# Bundled face: Inter Bold, `_inter_bold.ttf`

The link-preview cards (`_cards.py`) set the address, the kind label and the "Aus" of the wordmark in this
face, so that a card is the same picture on every machine that builds it. It is **not** the AusMT typeface
and must never be presented as one: the name on the pages is set in the family the site's own stylesheets
declare. The face is read by the build and by nothing else. No page names it, links it or loads it as a web
font.

## Provenance

| item | value |
| --- | --- |
| Project | Inter, https://github.com/rsms/inter |
| Release | v4.1, published 2024-11-16 (the latest stable release at the time of bundling) |
| Archive URL | https://github.com/rsms/inter/releases/download/v4.1/Inter-4.1.zip |
| Archive size | 33,707,794 bytes |
| Archive sha256 | `9883fdd4a49d4fb66bd8177ba6625ef9a64aa45899767dde3d36aa425756b11e` |
| Bundled file | `_inter_bold.ttf`, extracted from `extras/ttf/Inter-Bold.ttf` inside that archive |
| Bundled size | 420,428 bytes |
| Bundled sha256 | `288316099b1e0a47a4716d159098005eef7c0066921f34e3200393dbdb01947f` |
| Licence file | `_inter_bold_OFL.txt`, the archive's own `LICENSE.txt`, sha256 `262481e844521b326f5ecd053e59b98c8b2da78c8ee1bdbb6e8174305e54935a` |

Downloaded from the official upstream release only. No mirror, no package index, no system font: a macOS
or Windows system face is not ours to redistribute, and a mirrored copy has no verifiable provenance.

## Licence

Inter is licensed under the SIL Open Font License 1.1. The full text ships beside this note in
`_inter_bold_OFL.txt`. The OFL permits bundling and redistribution with the licence text included, which is
what these files do. The reserved-font-name clause is not engaged: only the file is renamed, and the bytes,
the font's own name among them, are unmodified.

## Replacing it

Re-download from the upstream release and record the new version, URL, size and sha256 values in the table
above. `engine/tests/test_og_cards.py` compares the table with the files beside it, so neither can change
without the other. The cards change with the face, so look at one of each kind before committing.
