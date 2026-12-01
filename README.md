# Digital payments and economic development in India

Can public PhonePe transactions help measure local economic activity and welfare? The starting point is Boyd, Bapna, Hersh and Pamuru’s 2018–2024 comparison of payments, state income and nighttime lights. Use the full public history for extensions.

- Compare payment counts, values and registered users with income per person and satellite nighttime lights.
- Test whether unusual rainfall coincides with changes in payments within the same place and season.
- Explore inward remittances and where Indian emigrants work. Check whether merchandise exports and formal business registrations track local payments.
- Pursue finer geographic and time coverage through PhonePe Pro if access becomes available. The AI and entrepreneurship study is deferred.

The reference decks belong in `reference_slides/`, public inputs in source-specific folders under `data/`, and reproducible merges and findings in `analysis/`. Keep the original study-period and restated [PhonePe Pulse releases](https://github.com/PhonePe/pulse) separate.

## Start with the merged data

Open the [district-quarter master CSV](analysis/results/merged_district_quarter_restated_count.csv.gz) for one observed reporting row per district and quarter. `results` is the published PhonePe transaction count wherever available. The [column guide](analysis/results/columns_district_quarter_restated_count.csv) gives source geography, timing and populated row counts. The [merging notebook](analysis/merging.ipynb) rebuilds the master and the [state-quarter panel](analysis/results/merged_state_quarter_restated_count.csv.gz).

The [feature-group notebook](analysis/feature_groups.ipynb) compares every subset of nine topics and builds a [reduced district-quarter dataset](analysis/results/feature_groups/district_quarter_pca.csv.gz) using PCA within each source.

## Sync data with Git LFS

Install the Git LFS client once on each computer. [GitHub installation instructions](https://docs.github.com/en/repositories/working-with-files/managing-large-files/installing-git-large-file-storage)

Create a new checkout with these commands.

```sh
git lfs install
git clone https://github.com/kavinravi/econ_research.git
cd econ_research
git lfs pull
```

For an existing clone on `main`, run `git pull --ff-only` followed by `git lfs pull`. Run `git lfs fsck` to check the downloaded objects. The merged CSVs open directly with `pandas.read_csv`.
