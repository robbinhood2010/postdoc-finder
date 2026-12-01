# Postdoc Finder

A phone-friendly page listing postdoc positions from LinkedIn's public job listings in the Gulf, Egypt and Europe,
matched to research in solar cells, hydrogen and energy materials, photonics and microwave, control and power
systems, and electronics.

- `index.html`: the page.
- `update_jobs.py`: fetches the postdocs (countries, search queries and research areas are at the top of the file).
- `job_finder.py`: reads LinkedIn's public job listings.
- `.github/workflows/update.yml`: runs the update every morning and publishes the page with GitHub Pages.

To update right away: **Actions** tab → **Update jobs** → **Run workflow**.
