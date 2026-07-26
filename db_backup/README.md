# SHREE SAMARTH CONSULTANCY — Database Backup

Snapshot of the MongoDB database powering the CRM.

## Files

| File | Format | How to restore |
|------|--------|----------------|
| `shreesamarth_crm-YYYYMMDD-HHMMSS.archive.gz` | Native `mongodump` archive (gzip) | `mongorestore --uri="mongodb://<host>:27017" --archive=<file>.archive.gz --gzip` |
| `shreesamarth_crm-json-YYYYMMDD-HHMMSS.zip` | Per-collection JSON exports | Unzip, then `mongoimport --db=shreesamarth_crm --collection=<name> --file=<name>.json --jsonArray` |
| `json/*.json` | Same JSON exports, uncompressed | Same as above |
| `shreesamarth_crm.sql` / `.sql.gz` | **MySQL / MariaDB dump** (nested fields stored as JSON TEXT) | `mysql -u USER -p DBNAME < shreesamarth_crm.sql` (gunzip first if using .gz) |

## What's inside

- `users`, `role_templates`, `branches`, `company`
- `customers`, `agents`, `services`, `receipts`, `daily_status`
- `banks`, `bank_transactions`, `payment_types`
- `inquiries` (from public website contact form)
- `login_sessions`

## Notes

- The archive is **application data only** — code lives in `/app/backend` and `/app/frontend`.
- Passwords in `users.json` are **bcrypt hashes**, safe to store in a private repo.
- Re-generate any time with:
  ```
  mongodump --uri="mongodb://localhost:27017" --db=shreesamarth_crm --archive=<file>.archive.gz --gzip
  ```
