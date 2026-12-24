# Fonts for pictures made on the server

`apps/countries/share_picture.py` draws the share pictures with these files. The website itself never loads them:
it uses the copies in `frontend/`.

| Files | Face | Licence |
|---|---|---|
| `newsreader-display-latin-*.woff2` | Newsreader Display, the same files as `frontend/src/fonts/` | SIL OFL 1.1, `Newsreader-OFL.txt` |
| `source-serif-display-cyrillic.woff2` | Source Serif 4, Cyrillic letters only, the same file as `frontend/src/fonts/` | SIL OFL 1.1, `SourceSerif-OFL.txt` |
| `inter-*-wght-normal.woff2` | Inter 4, from `@fontsource-variable/inter` | SIL OFL 1.1, `Inter-LICENSE.txt` |
| `noto-sans-tc-credits.woff2` | Noto Sans TC, four letters from `@fontsource-variable/noto-sans-tc` | SIL OFL 1.1, `NotoSansTC-OFL.txt` |

Letters covered: Latin, extended Latin, Cyrillic and Greek, and the four letters in the name of the
photographer of the Statue of Liberty. A test fails when a new photograph brings a name that no file
here can draw. Anything else is refused by
`can_draw()` instead of being drawn as empty boxes.
