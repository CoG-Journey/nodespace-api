# Nodespace API

A REST API and test page for a graph of users, items ("nodes") and labeled connections between them. In active development.

## Stack
Python, Flask, Flask-SQLAlchemy, PostgreSQL (psycopg), plain HTML/JavaScript front end.

## What it does right now
- **Users:** create, list, rename and deactivate. Handles and emails must be unique.
- **Nodes:** create, list, view, edit and delete. Each node has a type and an optional source URL. Deleting a node archives it (soft delete) so it can be restored.
- **Connections:** link one node to another with a label, list a node's connections, and remove them.
- **Permissions:** only an admin or a node's creator can edit, delete or restore it. A user can be deactivated only by an admin or themselves. A connection can be removed only by an admin or the person who made it. There's no real login yet: each request names the acting user with `acting_user_id`.
- **Test page:** `/static/index.html` lists users and nodes and has forms to create users, nodes and connections.

All routes are under `/api/v1/`. The tables, with their constraints and CHECK rules, are in `schema.sql`.

## Run it
```bash
python3 -m venv venv
source venv/bin/activate
pip install Flask Flask-SQLAlchemy "psycopg[binary]"
createdb nodespace_api
psql -d nodespace_api -f schema.sql
export DATABASE_URL='postgresql+psycopg:///nodespace_api'
python app.py
```
Then open http://localhost:8080/static/index.html

The database address comes from the `DATABASE_URL` environment variable, so no password is ever in the code.

---
© 2026 Gynell Journigan. All rights reserved. This code is shared for viewing only; no license is granted to copy, modify or distribute it.
