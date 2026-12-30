# References

This is a lightweight pointer list for external evidence. Product conclusions belong in the canonical project documents, not repeated here.

Verify time-sensitive framework/provider details against current official documentation when making a change.

## Web/backend

- Django: https://docs.djangoproject.com/
- django-htmx: https://django-htmx.readthedocs.io/
- HTMX: https://htmx.org/docs/
- PostgreSQL: https://www.postgresql.org/docs/
- Python Decimal: https://docs.python.org/3/library/decimal.html

## Frontend

- Vite: https://vite.dev/guide/
- TypeScript: https://www.typescriptlang.org/docs/
- Tailwind CSS: https://tailwindcss.com/docs
- Playwright: https://playwright.dev/docs/intro
- axe-core: https://github.com/dequelabs/axe-core

## Search

- Titles in results: https://developers.google.com/search/docs/appearance/title-link
- Licence of a picture: https://developers.google.com/search/docs/appearance/structured-data/image-license-metadata
- Dates in a sitemap: https://developers.google.com/search/blog/2023/06/sitemaps-lastmod-ping

## Accessibility/UX

- WCAG 2.2: https://www.w3.org/TR/WCAG22/
- WAI-ARIA Authoring Practices: https://www.w3.org/WAI/ARIA/apg/
- GOV.UK Design System: https://design-system.service.gov.uk/

## Data/providers

- Frankfurter: https://frankfurter.dev/
- REST Countries: https://restcountries.com/
- ISO 4217 overview: https://www.iso.org/iso-4217-currency-codes.html
- Wikidata: https://www.wikidata.org/
- World Bank Indicators API: https://api.worldbank.org/v2/
- Eurostat dissemination statistics API: https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/
- Museum, taxi and hotel prices: the official page of each museum, tariff and statistics office, listed one by one in `apps/culture/data/visitor_prices.json`
- Public holidays, the open `holidays` package (MIT licence): https://github.com/vacanza/holidays
- Open Food Facts API: https://openfoodfacts.github.io/documentation/docs/Product-Opener/api/
- Open Food Facts reuse/licensing: https://openfoodfacts.github.io/openfoodfacts-server/api/tutorials/license-be-on-the-legal-side/
- Wikimedia Commons: https://commons.wikimedia.org/
- World Bank official exchange rate, yearly average, for "Rates through time" (CC BY 4.0): https://data.worldbank.org/indicator/PA.NUS.FCRF
- World Bank consumer price index, packaged: https://github.com/datasets/cpi
- World Bank GDP and population, packaged: https://github.com/datasets/gdp and https://github.com/datasets/population
- Federal Reserve H.10 rates, packaged: https://github.com/datasets/exchange-rates
- The Economist Big Mac index data, for the time machine and today's Big Mac prices: https://github.com/TheEconomist/big-mac-data
- Finnish Tax Administration, tax-exempt allowances in 2027 for business travel, for the upper mark of "Is it enough?": https://www.vero.fi/en/detailed-guidance/decisions/47405/tax-exempt-allowances-in-2027-for-business-travel/
- OECD average annual wages and usual weekly hours, for prices in working time: https://www.oecd.org/en/data/indicators/average-annual-wages.html, terms: https://www.oecd.org/en/about/terms-conditions.html
- Terms of the U.S. Bureau of Labor Statistics, public domain: https://www.bls.gov/opub/copyright-information.htm
- World Food Programme, food prices of Turkey, CC BY 3.0 IGO: https://data.humdata.org/dataset/wfp-food-prices-for-turkiye
- Opal fares, Transport for NSW, CC BY: https://opendata.transport.nsw.gov.au/dataset/opal-fares
- Everyday prices from statistical offices: each file and its address in `apps/culture/data/everyday_prices.json`, fares in `apps/culture/data/everyday_reviewed.json`
- Notes and coins of each currency: the page of each central bank or mint in `apps/culture/data/cash.json`
- Five days that changed money: the source of each day with its words in `apps/culture/turning_days.py`
- Outlines of countries, Natural Earth, public domain: https://www.naturalearthdata.com/, packaged with the borders of the United Nations: https://registry.npmjs.org/visionscarto-world-atlas
- Europeana: https://www.europeana.eu/

## AI

- Google Gemini API: https://ai.google.dev/gemini-api/docs

Treat model availability, quotas, pricing and names as time-sensitive and verify them before changing runtime configuration.

## Mobile candidates

When mobile implementation becomes active, check current official documentation rather than relying on old version notes:

- React Native: https://reactnative.dev/docs/getting-started
- Expo: https://docs.expo.dev/

## Research principle

Use official/provider documentation for technical contracts and primary/authoritative sources for factual cultural/economic claims where practical.

A reference being listed here does not mean it is automatically approved for runtime use.
