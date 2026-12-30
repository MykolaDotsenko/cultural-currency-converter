# Design System

## Design direction

The visual language is **Quiet Atlas Premium**: calm financial trust combined with high-end editorial travel photography.

The product should feel closer to a premium travel magazine and modern financial service than to an illustrated travel app.

## Premium visual principles

Prefer:

- quiet neutral surfaces and restrained country accents;
- strong typography and deliberate whitespace;
- one obvious primary action;
- realistic, editorial photography with natural light and believable local detail;
- consistent colour treatment across destinations;
- imagery with enough negative space to coexist with product UI;
- subtle depth, borders and materials rather than heavy effects.

Avoid:

- cartoon or flat country illustrations;
- decorative country SVG scenes;
- generic tourist-postcard imagery;
- oversaturated stock photography;
- staged handshake/credit-card stock clichés;
- stereotypical visual shorthand for a country;
- dense dashboards, excessive glass effects and visual noise.

## Country atmosphere

Country identity comes primarily from:

1. typography and country/currency naming;
2. subtle colour/surface atmosphere;
3. curated realistic photography when a suitable published asset exists.

The converter should remain elegant without an image. Missing media is preferable to weak media.

For country hero/teaser roles, production selection uses reviewed contemporary photography rather than illustration fallbacks.

## Country theme profiles

A country may define a restrained theme profile so source and destination can feel culturally distinct without becoming separate visual systems.

A theme profile may include:

- restrained accent/surface palette;
- atmosphere/mood words;
- approved editorial image cues and roles;
- one short optional cultural micro-line;
- material/architecture/transit/everyday-life cues;
- prohibited clichés or stereotypes;
- motion tone for state transitions.

Theme profiles must not prescribe flags, famous people, brands or decorative motifs as identity shortcuts. Real reviewed photography, typography and material atmosphere remain preferred.

### Country scene in the converter

The two halves of the converter input are the one place where a landmark is the point. Choosing a country or currency turns that half into the country: a full-bleed photograph of its best-known landmark, tinted with the country's own palette. This is an explicit product-owner decision (ADR-023), with fixed boundaries:

- real, freely licensed photographs only, with the landmark named and credited directly below the converter controls. The name stands on the image too, except on a phone, where the Culture button takes that place and only a street of another year keeps its words;
- country, currency and every control sit on an opaque plate, so contrast never depends on the photograph;
- no flags, costumes, souvenirs, country-specific fonts or generated imagery;
- halves sit side by side on every screen, phones included, so the home country is always on the left; on a phone the plates hold the choice and the sum, so the photographs stay in sight after a conversion too; a Culture button with a gold coin stands on each photograph from the first moment, on every screen, and opens the window of that country at the side (a sheet from below on a narrow screen), so the converter stays where it was (ADR-054); the photo fades in only when motion is allowed;
- a country without a photograph keeps the plain atmosphere treatment, never a placeholder;
- the scene is server-rendered, so it works without JavaScript, and it never supports a factual or financial claim.

The sum and its answer are the last line of the two plates, level with each other and in the same large figures. Only the sum has a line under it, because only the sum can be written. A long answer gets smaller figures and never leaves its plate.

The same photographs identify a place elsewhere: country cards in Explore, the country money guide, a saved trip and the returning-trip card. There the photo sits beside or above the facts, never behind them, and carries the landmark name and credit on itself. A city page shows only a photograph taken in that very city: the landmark, or a picture from the country gallery. Tokyo, for example, shows Shibuya and never borrows Mount Fuji. For all other imagery the editorial photography rules below still apply.

### Country index

With 31 countries the Explore directory is long, so it opens with a plain index: one row per region, every country a direct link to its guide. The region name jumps to its photo cards further down. It is ordinary HTML, works without JavaScript and names no country as better or cheaper. A card offers Convert and Compare next to the city whose prices were checked; the country itself keeps only its guide and Save.

On a phone the index becomes a row of tabs, one per region with its number of countries, and the page shows one region at a time. It opens the region with the most guides; "All" shows every card. The tabs are plain links to the regions, so they work without JavaScript, Back returns to the last region and a shared address opens the same one. The tabs stay on the screen after a tap. A computer shows one region at a time in the same way, but keeps the full index above it, so every country is still one click away; all 31 cards at once made the page nine screens long.

The cards stand two in a row on a phone; there the first country takes the free space when a region would end in a gap. From a tablet up they stand three in a row and all have one size: a region of four is one full row on a computer, and the two regions with one and two countries come last and share a row. A card is a photograph, a name and, for each city, the name with its save mark and the two actions on the line below. The whole photograph opens the guide, saving is one round mark with its full name for screen readers, and photo credits are listed once under the directory. A phone card leaves Convert and Compare to the guide, where they are the first buttons, and shows one save mark: for the city with its own prices, or for the country when it has none.

Below the cards a phone lists each tool as a title and one short line. Collections start closed everywhere, so the page reads as a menu. The browser suite keeps the phone page under 7000 pixels.

### Place beside a form

Plan, Compare and Shopping show the chosen place while the form is still being filled in: a photograph with its landmark name and credit, and on Plan and Shopping the engraved plate with the currency. In Compare each half waits as an engraved plate until its place is chosen. The preview reads names and photographs only, never a rate. The four suggestions on Plan and Shopping share one picture file (`scripts/build_suggested_places.py`), so they cost one request.

### Pages about no place

Sign in, sign up, the notification page before its first message and the question page show one photograph of the day beside their form or text: `landmark_of_the_day`, the same one for everybody until midnight. On a phone the account pages keep it as a low strip above the form, and the reasons to sign up follow the form.

`/ask/` puts the field and the photograph on one card. A question about a place shows that place. With nothing asked yet, four example questions stand as cards with the photographs of their places; a phone then drops the photograph of the day, because the examples bring their own. The credits of the four are listed under them.

The notification page lists each message with the photograph of its trip and marks what is new in words, not only by colour. Below the messages it names the reminders that are on and up to three saved plans that have none yet.

A password field has a "Show" button inside it. It appears only with scripts, and the password is hidden again before the form is sent. With enlarged text the button goes under the field.

### Price list

Country and city guides show everyday prices as one list, like a menu: the item on the left, the amount in the display face on the right. The place is the heading ("In Istanbul", "For the whole of Türkiye"), so a city price and a price for the whole country never share a list. Source, date, quality and confidence stand once below the list; when a list has several sources, each names the prices it covers. Empty decimals are dropped, real ones stay.

The same list carries every other short fact, so there are no price cards. On a conversion result the amount on the right becomes the answer ("About 104–209") and the price moves under the item. Official figures and public holidays use it with a quiet note under the name, and shopping uses it for prices other people noted, each with its own dated record.

### Country gallery

A country guide shows prices and how to pay first, because that is what people open it for. Four more photographs follow (ADR-029): one large, one wide and two small on a desktop, two columns on a tablet or phone, and one column on a phone with enlarged text. Each carries its topic, place name and linked credit as text below the picture, never on it. The frames keep their shape before a photograph arrives, and a photograph is requested only when its frame is on screen.

The bilateral workspace may show two different country atmospheres at once, but both sides must still feel like one **Quiet Atlas Premium** product.

The first curated country-theme release is now represented by explicit presentation profiles for the 31 countries in the country-media index. Each profile owns a stable theme key, restrained palette, documented atmosphere, motion tone and editorial cues. Countries outside that curated set keep a deterministic generic Atlas atmosphere rather than receiving invented country-specific styling. Theme profiles are presentation-only: they never establish payment behaviour, cultural facts, prices or financial meaning.

## Photography art direction

Target a consistent editorial look:

- realistic contemporary scenes;
- natural or cinematic available light;
- restrained saturation;
- sophisticated warm-neutral grading;
- real streets, cafés, transit, markets, architecture and everyday payment moments;
- people may appear naturally, but avoid posed advertising imagery;
- composition should feel observed rather than staged;
- when managed media is cropped, use reviewed focal-point metadata so the important subject survives responsive aspect ratios.

A photo should communicate place or everyday value without becoming a tourism cliché.

## Currency stories

A story page opens like a banknote: the engraved plate in the colours of the country, the title in the display face and the landmark beside it. The surprising fact leads in large display type. The year a currency began is set as a large bronze numeral, the only number on the page that is an ornament. Sources stand under each story in small type.

Under a result the same story is one closed line with its headline, and only what the reader has not seen yet opens below it.

## Historical imagery

Historical surfaces should prefer authentic archival photography, documents, currency objects or museum/heritage material with provenance. Story-chapter and timeline evidence are date-scoped and may show a concise human-readable temporal-match label such as exact-date, year-level or reviewed-period match.

Do not use a photorealistic reconstruction as if it were archival evidence. AI-generated media is not eligible for historical-evidence roles.

If an illustration or generated reconstruction is ever used for a non-factual supporting role, its status should be clear and it should not compete visually with authentic evidence.

Historical/editorial media should use progressive provenance rather than dense permanent metadata. The default caption may show attribution/licence and temporal scope; **Image provenance** may reveal creator, source/institution, rights statement, retrieval date, original media record, evidence class and temporal-match quality. Internal selector reason/fallback level remain implementation details and are not user-facing trust labels.

Explore may use reviewed `COUNTRY_TEASER` photography only on curated editorial cards where it strengthens place recognition without turning the page into a tourism gallery. Managed `SOCIAL_PREVIEW` media may populate OG/Twitter metadata downstream of canonical page data; it never creates a second content/calculation path.

## Image formats

Large editorial product imagery is managed raster media:

- JPEG for photographic masters where appropriate;
- WebP for optimized delivery/derivatives;
- PNG when lossless/alpha is genuinely useful.

SVG remains appropriate for interface icons and small vector UI marks. It is not the country/editorial photography format.

## Components

The current UI uses reusable Django templates/partials plus CSS and focused TypeScript.

Important component families include:

- amount/input fields;
- country/currency picker;
- swap action;
- conversion result/provenance;
- historical controls/chart;
- contextual content;
- managed media/image frame;
- saved/recent state;
- account surfaces.

Prefer simplifying an existing pattern before adding another component abstraction.

**One field.** Every text field, list and search box shares one height, border and arrow (`.qa-text-input, .qa-native-select, .qa-picker-search`). A page never restyles its own. The label above it is an ordinary short phrase in the ink of the page, never small capitals.

**Many places to choose from** are chips that wrap, with whole countries behind one line. A bar that compares places starts at zero, and the home place is an ink tick on the same scale.

**Buttons.** One filled button for the main step of a page (`.qa-primary-button`). Other steps are outlined (`.qa-secondary-button`). A step that only leads further is an underlined word (`.qa-saved-row__text-action`). Buttons in one row share one height (`.qa-saved-row__actions`), and in a page's hero there are at most two outlined ones.

A button has no glow or shadow. When the answer is already on the screen, no button is filled: the historical rate offers "Sources and sharing" as an outlined one.

**The rate card** has the same order in both modes: today or a past day, then countries or currencies, then the date, the two sides, the rate and one button.

**A chosen chip** is filled with the brand green, in every list of chips.

**A guide on a wide screen** keeps each heading beside its content. The heading stays in view while the reader scrolls.

### Words on a photograph

A photograph carries its place and its author at the bottom, white on a shade that runs the full width. The caption has no box of its own. Small photographs of a row name the place only; the authors stand together under the row, behind one line. No control covers a caption.

### Words on the page

Write what the visitor wants to know, not how the system works. "Date of the rate", not "observation date". "The newest rate", not "latest reference". "No longer in use", not "archived". An error says what happened and what to do next, and that the conversion is not lost when that is true.

## Information hierarchy

For conversion surfaces, visual emphasis generally follows:

1. task/amount/result;
2. selected source and destination;
3. trust/provenance/date;
4. practical interpretation;
5. exploration/save utilities;
6. photography.

Photography should elevate the experience without overpowering the financial task.

## Motion

Motion should clarify state change, not decorate routine interaction.

Respect reduced-motion preferences and avoid animation that delays access to information.

Historical Series is the reference implementation: chronology, Then & Now, summary facts and the data table are complete without animation. Its line chart may use one short 220 ms draw transition only when the operating system does not request reduced motion; `prefers-reduced-motion: reduce` disables that animation. Never use motion to imply causality, purchasing power, exchange timing or financial significance.

Signature motion may include:

- restrained country-atmosphere crossfades;
- source/destination swap transitions;
- monetary result transitions;
- contextual-card reveals;
- cultural/history surface reveals;
- short save/re-check feedback.

Motion should explain a state change, not decorate a static screen.

Shipped motion lives in `frontend/src/styles/motion.css` and `tradePlaces()` in `current-converter.ts`, all of it inside `prefers-reduced-motion: no-preference`:

- after a swap each country slides in a short way from the side it has just left, and the arrows turn once (420 ms);
- a new result settles into place, and the rows that explain it follow 60 ms apart (380 ms each);
- the country picker, the culture story and the answer to a guess arrive with the same settle;
- "copied" and "saved" messages use it too.
- in the converter a new mark is engraved and catches the light once, the marks turn with the chosen year, and a new photograph settles from slightly larger (ADR-051).

One gesture, a fade with a rise of about 10 px, serves all of them. Content is complete and focusable before it starts, and nothing moves on scroll, with one exception.

**The exception is `/how-it-works/`.** It is a page to watch, not to work on, so there the scroll drives the motion: the line between two photographs, the plates, the count from today to 1971 and the old photograph uncovering. It is CSS alone (`animation-timeline`), it never takes over the scroll, and text is never faded or moved. Browsers without support and people who asked for less motion get a still page with both photographs side by side. No other page may do this.

## Trip cover

The cover is an A4 sheet drawn by the server (`draw_cover_poster` in `apps/countries/share_picture.py`): the photograph above, the engraved plate below with place, title, dates and an optional amount. The photographer's credit is part of the picture. One page prints on one sheet.

## Shared comparison

A shared comparison (`draw_places_picture`) gives every place an equal column: its photograph, then a plate in its own ink with the name, the sum and two purchases. The question runs across the middle in the display face. The same line has one size on every plate, so no place looks like the winner. Three or four narrow plates stack a purchase over its count instead of shrinking it.

## Brand mark

A coin that is the letter C and a clock, standing on a shallow bridge. One hand points out through the opening of the letter, to another place; the other points up, to another time. That is the slogan in one sign: there and then. The ring uses the brand green, the hands and the bridge the metal accent.

The same mark serves the header, the browser tab, the installed app and the picture of a shared link. It is drawn in code (`templates/components/icons/brand_mark.html`), so it stays sharp and follows forced colours. `scripts/build_brand_images.py` makes the files from the same shape. In the header the mark is decorative; the link is named by the words. Do not stretch it, recolour it per country or use it as a pattern.

## Responsive design

Prefer flexible layout rules over fixed replicas.

Use the shared `--qa-space-*` scale for repeated structural spacing. Add a token when a spacing value is intentionally reused across product surfaces; keep one-off optical adjustments local and documented by context. Frontend quality checks reject references to undefined CSS custom properties.

Components should survive:

- narrow screens;
- large text and 200% zoom/reflow: words wrap or hyphenate and are never cut by a rounded or patterned box, which the browser suite checks on every surface;
- long country/currency names;
- different browser/font metrics;
- missing imagery.

## Accessibility visual baseline

Maintain:

- readable contrast;
- visible keyboard focus;
- non-colour state cues;
- sufficient interactive target area;
- text that wraps without hiding functionality;
- core layouts without horizontal scrolling at narrow reflow widths;
- meaningful alt text for informative photography.

## Evolving the design system

This is a visual direction, not a frozen mood board.

New patterns may replace existing ones when they improve comprehension, accessibility, consistency or perceived product quality. Keep the premium, trustworthy and culturally authentic character coherent across those changes.


## Premium composition rules

The premium pass intentionally reduces visible UI chrome.

Prefer:

- one strong surface over nested card stacks;
- typographic separation before borders;
- hairline dividers before boxed containers;
- restrained radii rather than pill-shaped controls;
- a large monetary result as a primary visual moment;
- source/destination as one bilateral instrument rather than two independent cards;
- contextual sections that read like an editorial spread rather than a dashboard.

### One scale

Sizes, weights, corners and shadows come from `tokens.css` (ADR-061). A page style sheet does not invent its own.

| What | Steps |
| --- | --- |
| Text | title, heading 2, heading 3, large body, body, small, caption |
| Figures | year, answer, figure |
| Weight | 400 for running text, 460 for the serif, 600 for what is strong |
| Corner | 10 px for fields, buttons and pictures; 18 px for cards; round for chips |
| Shadow | none, card, overlay |

A sum on a plate or a note may follow the width of that plate, and text in a chart keeps the units of its drawing. `npm run css:contracts` stops a value outside the scale.

Small capitals are left for the line above a title and for "From" and "To" on the notes.

The header, the content and the footer share one width, so their left edges stand on one line.

### A tool

1. The question as the page heading, and at most one short sentence.
2. One card (`.qa-tool-form`) with the fields and one button. Labels stand over boxed fields. What people rarely change is a closed field that says what it holds.
3. The answer, right below the card, with one large figure or word.
4. Why it is so, sources, other years and next steps.

At 390 px the fields begin within 420 px of the top. A picture may stand over the answer, never between the heading and the fields.

### Under a result

- One plate: the sum in one line, "Is it enough?" as the large answer, the rate with its date.
- Then what the money buys, and how to pay.
- Then closed lines (`.qa-planning-tool`). A line has a heading and one fact worth reading by itself, never "Read more".

### Below the converter

- One large door, the money atlas, and three questions in the words of a person: is my money enough, how much should I tip, what was money worth when I was born. Everything else is at the foot of the page.
- The block is there only while the page has no result.
- A new tool does not get a card here. It gets a place at the foot, in Explore or in a guide.

### Engraving

- Fine crossing lines, as on a banknote, are the one ornament of the site: on the notes of the wallet, on the map and on the birth-year sheet. The same code draws them (`apps/countries/engraving.py`, `world_map.py`).
- An engraved line carries a fact where it can: a year of prices on the sheet, the strength of a tone on the map. It is never a pattern behind text.
- Motion explains something: the map changes with the year, a bar falls as far as shares fell. Nothing moves to decorate, and nothing moves when a person asked for less motion.
- On the map gold means further and blue less far. The brighter the tone, the bigger the difference; the direction and the closeness of the lines say the same without colour.

### The foot of every page

- One field of ink (`--qa-plate`) across the whole width, dark in both themes. It brings its own token colours, so a component inside needs no rule for it.
- From top to bottom: the sign and the headline, four named groups of links, what the figures are and are not, the theme, the name with the year, and a way back to the top.
- The links lead to pages that the main menu cannot hold. Their list is `apps/common/templatetags/site_footer.py`; a new public page belongs there or in the menu.
- The open page is marked with `aria-current`. An address to write to appears only when `PRIVACY_CONTACT` is set.
- Two columns on a phone, one when the text is enlarged, four from 48rem. On a short page the field stays at the bottom of the window. It is not printed.
- No social icons, newsletter or logos of partners: we have none, and an empty promise costs trust.

Two faces share the work (ADR-028). An editorial serif, `--font-display`, sets page and section titles, place names and large sums. The platform-native sans stack sets navigation, labels, controls, evidence, small currency codes and body text. Do not set the serif below about 20px or use it for form controls other than the large amount.

Cyrillic letters come from Source Serif 4, matched to the weight of Newsreader (ADR-035); the share pictures use the same letters.

The serif is self-hosted and preloaded. Its fallback has matching metrics, so the page does not jump when the face arrives.

### Two themes

- Every colour token holds both themes in one place: `light-dark(day, night)` in `frontend/src/styles/tokens.css`. A component uses tokens and needs no rule of its own for the dark theme.
- The device decides. A person can choose Light or Dark in the footer; the choice is one word in a `theme` cookie, so the server sends the right page at once and nothing flashes. The switch also works without JavaScript.
- A country keeps its tone: on paper it is a tint, at night the same tone is lightened for lines and words and deepened for fields (`[data-country-theme]` in `shell.css`).
- Photographs, the engraved plate and words on them do not change. Something that must stay dark in both themes uses `--qa-plate`.
- Paper is always light, forced colours still win, and offline pages follow the device.
- A new colour written directly in a component is a mistake unless it lies on a photograph or a plate. Contrast is tested for both themes and for all 31 countries in `apps/common/tests/test_appearance.py`; the browser check repeats its contrast test in the dark theme on every page.

### Engraved marks

- Each currency has its own rosette of fine lines, drawn only from the letters of its ISO code. It borrows the craft of banknote engraving and never copies a real note, emblem or flag.
- The result sits on one dark plate in the ink of the destination country (`note_hex` in `apps/countries/theme_profiles.py`). Every text colour on it keeps at least 7:1.
- One plate per answer: one on a conversion result, and one for each place on Compare. The rosette may repeat as a faint watermark in a guide header, on a shared card and on the two plates of the converter. It is not a background pattern for other surfaces.
- Saved sums and names use the display serif, like the answers they came from. Section notes use everyday words: no storage terms, record counts or ownership labels.
- The rosette turns into place once when an answer arrives. It stays still under reduced motion and is hidden in forced colours.
- In the converter each of the two plates carries the rosette of its own money as a watermark, with the sum in the ink of its country and a band of that ink along the top (ADR-051). The mark comes again only when the money changes. Plates use `engraving_petals`, not `engraving`: it is about a tenth of the size.
- A plate with money alone (ADR-052) has the same band, ink and mark and no photograph. The ink is that of the country in the first two letters of the code, or one of six inks from an atlas (`currency_theme_key`).

The free-tier Gemini runtime explanation remains part of the product. Premium visual direction does not imply paid AI infrastructure.


## Product state grammar

Optional or incomplete product surfaces use one semantic state grammar rather than ad-hoc alert cards.

The supported presentation states are:

- **empty** — no reviewed evidence exists yet;
- **partial** — some independent results are valid while another part failed or is absent;
- **unavailable** — the optional subsystem cannot currently resolve;
- **stale** — stored evidence is still being shown with explicit stale semantics;
- **not applicable** — the surrounding workflow is complete without that subsystem.

Every state must be named in text, not colour alone. The state panel must explain what remains valid and must not imply that missing financial/context data was inferred. Financial stale state can stay in the dedicated provenance/status-badge system when a conversion result exists; the product-state panel is for surrounding optional surfaces, not a second FX freshness contract.

## Global navigation contract

Every full-page Quiet Atlas surface uses the same server-rendered primary navigation:
**Convert, Plan, Compare, Check, Explore, Saved**. The brand mark and wordmark link to
the canonical converter. Account sign-in/profile/sign-out actions remain independent
of the primary navigation. A page may add a genuinely contextual action (for example,
**Back to trip** from Camera), but it must not reproduce primary navigation links.

On compact screens the same links wrap into rows rather than a horizontally scrolling
menu. The active top-level route has a text-and-border indicator with
`aria-current="page"`; it is never indicated by colour alone. An inner page marks its
section with `aria-current="true"`. The account belongs to no section, so it marks none. All links work
without JavaScript.

## Mobile navigation and active-trip shortcuts

At narrow widths the same five primary destinations occupy one compact row,
with keyboard order independent from layout. At 320px the links may wrap their
text rather than overflow or hide destinations. The name of the product stays in the
header for everybody. For authenticated people the phone header keeps the language and
**Account**; **Sign out** is on the account page there. Account actions may occupy a
separate line when they cannot share the header safely. Each target remains at least 44px high.

Only an authenticated owner with a saved **active** date window, or a
**started-without-end** trip, sees the contextual mobile quick-action rail on
the clean converter home and saved budget-trip detail. The rail reuses canonical
Convert, Camera (only when enabled), saved Budget and Trip routes; it performs
no automatic FX query, scan, spend write or notification. No rail appears for
anonymous, upcoming, ended or unscheduled journeys. The desktop trip
continuity UI remains unchanged.
