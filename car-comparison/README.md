# Plug-in hybrid comparison

**Live:** [keyboardmonkey.github.io/vibe-artifacts/car-comparison](https://keyboardmonkey.github.io/vibe-artifacts/car-comparison/)

One page that compares new BYD plug-in hybrids (Atto 2 DM-i and Seal U DM-i, five trims) with the used Mercedes E-Class plug-in saloons on sale in Germany: E 300 e (petrol) and E 300 de (diesel).

## What is on the page

1. **Shortlist:** six E-Class saloons next to the two BYDs, with seller rating, last service, service history, accidents, repairs, battery health, battery warranty, next service, tyres, owners, seller, warranty and upcoming costs.
2. **All 38 matching saloons:** filter by battery cover, fuel, seller rating, heated steering wheel, battery reading, warranty, accident status, last service, owners or private seller. Sort by price, distance, age or battery. Tap a car for its details.
3. **Message to the seller:** eleven questions in German, ready to copy.
4. **Comfort scores**, out of 5.
5. **Yearly cost:** set your distance, charging and no-claims class.
6. **Insurance by no-claims class.**
7. **Service intervals, full specification by trim, faults and recalls**, value after three years, and electric range.

## Buying checklist tab

Open it with the second tab or with `#checklist` at the end of the address. Pick the make (Mercedes E-Class, BMW X1 or X2, BYD or another), the engine and the seller type, and the list adapts.

1. **Questions for the seller**, essential and important kept apart, with German messages to copy.
2. **Online checks** by chassis number, with links, prices and what each source cannot show.
3. **Documents to check at the car.**

You can keep several cars side by side. Marks, notes and chassis numbers are stored in the browser only. Sources were looked up on 28 December 2026.

## How to use it

Open the page, or download `index.html` and open it in a browser. There is nothing to install.

## How the numbers were worked out

- Search on 26 December 2026: E 300 e and E 300 de saloons, estates left out, first registered from 2019 to 2023, up to 35,000 euros, up to 80,000 km, all of Germany, not listed as damaged.
- Sites: AutoScout24 (43 saloon ads), Mercedes-Benz used cars (10 saloons), Autohero (76 pages) and Kleinanzeigen (866 ads). Repeats of the same car were merged by distance and registration month. Cars wrongly tagged as plug-in hybrids were removed. Body shape was checked in the photos.
- Sellers rated below 4 out of 5 on AutoScout24 were left out. Kleinanzeigen private sellers had to be rated "OK" or "TOP" and active for at least two years. Where no rating was found, the page says so.
- What the ad says and what follows from the model are shown apart. "Ask the seller" means the ad is silent.
- Battery cover is 6 years or 100,000 km from first registration, down to 70% (ADAC data for the 2020 to 2023 saloon). For cars from 2019 and 2020 it has ended or ends in December 2026, and the page marks them.
- Insurance is an estimate for Vollkasko (fully comprehensive cover) in Berlin, scaled with HUK24's published no-claims rates.
- Comfort scores are a judgement built from ADAC grades and road tests.

## Known limits

- It is a snapshot. Ads disappear when a car sells, and prices change.
- mobile.de blocks automated visits, so its ads are missing. The page links to the same search there, untested. Facebook Marketplace is not searched, because Meta forbids automated collection.
- AutoScout24 asks automated visitors not to open single ad pages. For cars listed only there, accident status, last service and warranty length are not filled in.
- Costs are estimates for comparing cars. Get real insurance quotes before buying.

All ads sit in one array, `ads`, in `index.html`, with the field order in the comment above it. Running costs are in the array `cost`.

Sources are linked at the bottom of the page. Fonts load from Google Fonts. Your theme, settings and hidden trims are stored in the browser only.
