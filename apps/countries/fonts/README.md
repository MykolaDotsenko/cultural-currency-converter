# Fonts for pictures made on the server

`apps/countries/share_picture.py` draws the share pictures with these files. The website itself never loads them:
it uses the copies in `frontend/`.

| Files | Face | Licence |
|---|---|---|
| `newsreader-display-latin-*.woff2` | Newsreader Display, the same files as `frontend/src/fonts/` | SIL OFL 1.1, `Newsreader-OFL.txt` |
| `inter-*-wght-normal.woff2` | Inter 4, from `@fontsource-variable/inter` | SIL OFL 1.1, `Inter-LICENSE.txt` |

Letters covered: Latin, extended Latin, Cyrillic and Greek. Anything else is refused by
`can_draw()` instead of being drawn as empty boxes.
