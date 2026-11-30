# Digital payments and economic development in India

Can public PhonePe transactions help measure local economic activity and welfare? The starting point is Boyd, Bapna, Hersh and Pamuru’s 2018–2024 comparison of payments, state income and nighttime lights. Use the full public history for extensions.

- Compare payment counts, values and registered users with income per person and satellite nighttime lights.
- Test whether unusual rainfall coincides with changes in payments within the same place and season.
- Explore inward remittances and where Indian emigrants work. Check whether merchandise exports and formal business registrations track local payments.
- Pursue finer geographic and time coverage through PhonePe Pro if access becomes available. The AI and entrepreneurship study is deferred.

The reference decks belong in `reference_slides/`, public inputs in source-specific folders under `data/`, and reproducible merges and findings in `analysis/`. Keep the original study-period and restated [PhonePe Pulse releases](https://github.com/PhonePe/pulse) separate.

Open the [merging notebook](analysis/merging.ipynb) to select a PhonePe outcome and combine sources. The [monthly UPI tables](data/npci_upi/) cover PhonePe nationally and all apps by state or district. After cloning, run `git lfs install` and `git lfs pull` to retrieve the larger source files and district panel.
