# Org chart viewer

A static website: no server code, no secrets. It reads precomputed files from `app/data`.

Build the data files (needs the CSV exported from Snowflake, see `dbt/analyses/export_for_app.sql`):

    python3 scripts/export_app_data.py raw/edges.csv app/data

Look at it on your own computer:

    cd app
    python3 -m http.server 8000
    # then open http://localhost:8000

Tests (need Node.js, optional): `node app/test_logic.js` and `node app/test_app_smoke.js`.
