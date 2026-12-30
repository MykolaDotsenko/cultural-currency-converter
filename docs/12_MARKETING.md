# Marketing

What we say, to whom, and in what order. The name, slogan and competitors are in [Product](01_PRODUCT_SPEC.md#messaging-and-tagline-hierarchy).

## Position

**One sentence:** other converters tell you how much money you get; this one shows what you can really buy with it there, and what it was worth then.

**For** people who are going abroad or are curious about money, **Cultural Currency Converter** is a converter that shows what a sum means: what it buys there today and what it meant in another year. **Unlike** other converters and price guides, it crosses both borders and decades, and every figure names its source.

**Why believe it.** Say these, because each can be checked on a page:

| Claim | Where it shows |
| --- | --- |
| Every price has a date and a source | any city guide, `/prices/museum/` |
| We show a gap instead of a guess | a city without a coffee price has no coffee price |
| We rank only like with like | the note under the list on `/prices/big-mac/` |
| The past is counted from official yearly records | `/time-machine/JP/` |

## Who comes first

| Audience | Their question | The page that answers it |
| --- | --- | --- |
| A traveller a few weeks before a trip | Is my money enough? Do I need cash? | `/enough/`, `/where/cash/`, a city guide |
| A curious person, any day of the year | What was this worth when I was born? | `/time-machine/` |
| Somebody with two free minutes | Can I guess what money was worth? | `/riddle/` |
| Somebody and their parent, or a friend from another country | What did money look like when each of us was 18? | `/time-machine/life/` |
| Somebody at a table abroad | How much should I tip, and what is my share? | `/bill/` |
| Somebody looking for a present | A sheet that only one country and one year can make | `/time-machine/life/sheet/` |
| A person who likes maps | Where did our money go furthest, and when? | `/atlas/` |
| A family with a story | What did grandfather's first pay buy? | `/time-machine/family/` |
| Ukrainians abroad and at home | The same, in Ukrainian | every page under `/uk/` |

Travellers bring use; the curious bring links. Launch texts speak to the curious first, because their pages are made to be shared and work without a trip.

## Three messages

1. **There.** A number is not an answer. See what the sum buys in that city and how people pay.
2. **Then.** Take the same money to 1971, with a street of those years.
3. **Checked.** Every price has a date and a source. Where we have none, the page says so.

Do not promise the best rate, exact card fees, "real-time" prices, artificial intelligence or a number of users we have not counted. Do not compare ourselves by name in public until someone has used the other products.

## Search

Pages are written for a question that people type, one question per page. We have no figures on how often each is searched; Search Console will show them after launch.

| Intent | Pages |
| --- | --- |
| "100 EUR to JPY" | `/convert/eur/jpy/`: the sum and what it buys |
| "prices in Tokyo", "money in Japan" | city and country guides |
| "do I need cash in Germany" | `/where/cash/`, country guides |
| "Big Mac price by country", "museum ticket prices", "taxi price" | `/prices/` and a page for each thing |
| "value of yen by year", "what was 1000 yen worth in 1970" | `/time-machine/JP/`, one page for each of 28 countries |
| "historical exchange rate 1995" | `/historical-rates/`, `/rates/` |
| "how much to tip in Italy" | country guides, `/bill/` |
| "why is it called the yen" | `/currency/JPY/` |
| "first banknote in Europe", "old Finnish money" | `/pictures/` and the page of each picture |

What the code does already: one address per page in each language, a sitemap, `robots.txt`, a title of its own per page that fits a list of results, a description that starts with a fact, structured data for the site, the path to a page and the licence of each picture, and a picture with words for every shared link ([ADR-064](09_ADR_LOG.md)). A page states only what differs; `link_preview` in `apps/common/templatetags/public_pages.py` fills in the rest. `apps/common/tests/test_link_preview.py` keeps it so.

**The name alone will not be found at first.** "Cultural currency" is an established marketing term. Links should carry the full name, and growth should come from the questions above.

### Steps for the owner after launch

1. Open Google Search Console, add the address as a *URL prefix* and choose *HTML tag*. Copy only the code inside `content="…"`.
2. On Render, add it as `GOOGLE_SITE_VERIFICATION` and deploy. Then press *Verify*.
3. Submit `sitemap.xml`. Do the same in Bing Webmaster Tools with `BING_SITE_VERIFICATION`.
4. Look at the queries after four weeks and rewrite the titles that are shown but not opened.

The address `…onrender.com` works, but an own domain is worth buying before the first public post: links to the old address do not move by themselves. The free server sleeps, and a first visitor may wait for about a minute, so a launch needs the paid server.

## Launch order

1. **Friends, 10–20 people.** Ask what they think the site does after five seconds. Fix the first screen if they say only "a converter".
2. **Ukrainian communities abroad.** A smaller, warmer audience, and few similar tools speak the language.
3. **People who like history and data.** One finding with its source, such as "What 100 markkaa bought in 1963", and the link below it.
4. **Product Hunt and Hacker News**, once the site no longer sleeps and measurement is on.
5. **Guides and bloggers**, one page at a time: the city they write about.

Read the rules of a community before posting. Say that you made the product.

## Texts to use

**One line (EN):** Your money, there and then.

**One line (UK):** Ваші гроші там і тоді.

**Short description (EN):** Convert a sum and see what it buys in another country today, how people pay there, and what the same money meant in years back to 1960. Free, no account needed.

**Short description (UK):** Конвертер, який показує, що можна купити за ваші гроші в іншій країні, як там платять і чого ці гроші були варті в минулому, аж до 1960 року. Безкоштовно й без реєстрації.

**First post (EN):**

> A converter told me that 100 euros is a five-digit number of yen. I still did not know if that was a lot. So I made one that shows what a sum buys there, and then takes the same money to another year, with a photograph of a street from that time. Try the year you were born. Every price has a source, and where I have none the page says so. What would you want to know about money in a place you love?

**First post (UK):**

> Конвертер відповів: 100 євро це п'ятизначне число єн. Багато це чи мало, він не сказав. Тому з'явився інший: він показує, що за ці гроші можна купити на місці, а потім переносить їх в інший рік, із фотографією вулиці того часу. Спробуйте рік свого народження. Кожна ціна має джерело, а де його немає, так і написано. Що б ви хотіли знати про гроші в улюбленому місті?

## Bringing people back

What the product already gives a reason to return for: the riddle of the day, a saved trip with its rate then and now, tools that open with the last question, and recent countries on top of the list. A reminder by email needs a lasting database (T-07) and comes after launch.

## Earning money

Nothing is sold today. These are options for the owner, in the order we would try them. None may change a rate, a price, an order or a warning on any page ([guardrails](01_PRODUCT_SPEC.md#market-strategy-and-monetization-guardrails)).

1. **Partner links for things a traveller buys anyway**, such as a data plan, insurance or a hotel, in one marked place on a saved trip and never among prices. It needs a contract, the owner's account with the partner, a line on the privacy page, and enough visitors to matter.
2. **A printed birth-year sheet** as a present. The page exists; printing and delivery need a partner.
3. **A paid plan** for offline packs and many trips, once people return.

Start with none of them before a thousand visits a month: earlier numbers would teach nothing.

## What to measure

With [measurement](01_PRODUCT_SPEC.md#product-measurement) on: how many first conversions, answers about another year and shared pictures come for every 100 visits, and how many saved plans are opened again. We count actions, so we cannot say how many people return. Search Console shows what they searched for.
