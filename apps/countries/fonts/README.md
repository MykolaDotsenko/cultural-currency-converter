# Fonts for pictures made on the server

`apps/countries/share_picture.py` draws the share pictures with these files. The website itself never loads them:
it uses the copies in `frontend/`.

| Files | Face | Licence |
|---|---|---|
| `newsreader-display-latin-*.woff2` | Newsreader Display, the same files as `frontend/src/fonts/` | SIL OFL 1.1, `Newsreader-OFL.txt` |
| `atlas-display-cyrillic.woff2` | the Cyrillic letters of Source Serif 4, drawn as in `frontend/src/fonts/` | SIL OFL 1.1, `SourceSerif-OFL.txt` |
| `inter-*-wght-normal.woff2` | Inter 4, from `@fontsource-variable/inter` | SIL OFL 1.1, `Inter-LICENSE.txt` |
| `noto-sans-tc-credits.woff2` | Noto Sans TC, six letters from `@fontsource-variable/noto-sans-tc` | SIL OFL 1.1, `NotoSansTC-OFL.txt` |

Letters covered: Latin, extended Latin, Cyrillic and Greek, and the six letters in the names of the
photographers of the Statue of Liberty and the Sapporo TV Tower. A test fails when a new photograph brings a name that no file
here can draw. Anything else is refused by
`can_draw()` instead of being drawn as empty boxes.
