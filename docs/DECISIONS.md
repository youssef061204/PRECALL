# Decisions

Why PRECALL is built the way it is, including where it left its own plan.

| Decision | Reason |
|---|---|
| **The Watchlist uses a simple rule, not the trained model** | The model did not beat the best simple rule on 2013–2022 and lost clearly on 2023–2025. The plan said what to do in that case: publish the rule, drop the probabilities, and show the result. |
| **The rule was not changed to "growth" after 2023–2025 favoured it** | Those years were held back to check the choice, not to make it. Growth is frozen beside our list every week, so the live record can settle it. |
| **Cases belong to a model line, not to one model year** | The same fault runs across years. A 2017 Escape owner should see that 2018 and 2019 owners report it too. Other models are linked afterwards through shared bulletins. |
| **Grouping reads complaints in arrival order** | Any past day can be rebuilt exactly, with no knowledge of what came later. |
| **Vectors have the average complaint subtracted** | All complaints share a tone ("while driving, the contact stated"). Taking that away left the faults much further apart. |
| **Model weights are 8-bit but the arithmetic is not** | Rounding both, the usual recipe, made the same file give different vectors in Python and in the browser. |
| **Plain TypeScript on Astro, no React** | The interactive part is one form, one document and one canvas. |
| **Watched cars live in the browser** | The plan had a small server for alerts. Keeping the list on the device needs no server, no account and no personal data. A feed covers people who want to be told. |
| **Questions travel in the URL fragment** | Browsers never send the part after `#` to a server. |
| **The whole site is static files** | It costs nothing to run and cannot go down under load. |
