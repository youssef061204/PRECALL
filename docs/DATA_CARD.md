# Data card

**Source.** Public files from the National Highway Traffic Safety Administration (NHTSA), at `static.nhtsa.gov/odi/ffdd/`: complaints, recalls, investigations and manufacturer communications, from 1995 on.

| | Rows |
|---|---|
| Owners' complaints about vehicles | 1,610,714 |
| Bulletins to dealers | 262,682 |
| Recalls | 26,585 |
| Investigations | 5,365 |

**Changes made.** Names, parts and dates are normalised. Phone numbers, emails, plates, full VINs, street addresses and titled names are removed from complaint text. This is pattern matching: it lowers the risk and does not prove that a text is anonymous. NHTSA's state and partial-VIN columns are read but never published. The owner's city and the dealer's contact details are not read at all.

**What to be careful about.**
- Complaints are unverified and written by owners. Popular cars have more of them.
- 1–6% of texts are near copies. They count once in forecasts.
- NHTSA rewrote many model and part names in 2021, so old records look tidier than they were.
- "Date added" equals "date received" in nearly every row, so the real publication delay is hidden. The daily job measures it from now on.

**Made by this project.** Test labels are in [`train/gold/`](../train/gold), made by an AI model working blind and not yet checked by a person.
