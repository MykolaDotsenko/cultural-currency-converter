# Display face

Newsreader by Production Type, under the SIL Open Font License 1.1 (`OFL.txt`), from
`@fontsource-variable/newsreader` 5.3.1. Two changes were made to keep it small: the optical size is
fixed at 72 (the display cut) and the weight axis is limited to 400–600.

- `newsreader-display-latin-core.woff2` is preloaded on every page.
- `newsreader-display-latin-ext.woff2` loads only when a page shows letters outside Latin-1.

Newsreader has no Cyrillic, so those letters come from Source Serif 4 by Adobe, under the same
licence (`OFL-source-serif.txt`), from `@fontsource-variable/source-serif-4` 5.3.2, cut to the
Cyrillic letters and optical size 60. Its strokes are thinner than Newsreader's at the same weight, so
its weights 530–725 are named 400–600: letters, digits and commas of one heading look alike.

- `atlas-display-ukrainian.woff2` joins those letters with the digits, signs and basic Latin letters
  of Newsreader. It is preloaded on Ukrainian pages in place of the Latin file and loads elsewhere
  only when a page shows Cyrillic letters. The licence reserves the name "Source", so a changed file
  carries a name of our own.
