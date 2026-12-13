# Desk & Drip

A small London cafe directory built with Python, Flask, server-rendered HTML, and SQLite. The starter listings come from the supplied `cafes.db`; the website lets visitors add cafes and remove a listing after a separate confirmation step.

## Run locally

Requires Python 3.9 or newer.

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000. The first run copies `data\cafes_seed.db` into `instance\cafes.db`; changes are saved in that runtime database and remain after restarting the app. The seed copy is kept unchanged. To reset the local listings, stop the app and remove only `instance\cafes.db`; it will be recreated from the seed on the next run.

## Security and deployment

The directory is an open prototype: any visitor can add or remove a cafe. Removal has a separate confirmation page, and form submissions require a session CSRF token. These safeguards do not provide user authentication or restrict who can make changes, so do not expose this version to the public internet without adding an appropriate access-control policy.

For a stable session-signing key outside local development, set `FLASK_SECRET_KEY` in the server environment. Keep it private and do not put it in templates or client-side code. `FLASK_DEBUG=1` enables Flask's development debugger and should only be used locally.

## Tests

```powershell
python -m unittest discover -s tests -v
```
