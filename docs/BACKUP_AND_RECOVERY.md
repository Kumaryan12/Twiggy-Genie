# Backup and recovery

Back up production PostgreSQL before a migration and periodically according to an approved retention and recovery objective. Use the provider's encrypted private volume backup and a separate encrypted logical dump. PostgreSQL logical dumps require the same or a compatible newer pg_dump client. Document credentials separately, including the persistent approval key. Never transfer local customer records into production.

Use a trusted maintenance environment connected to the private network. Set PostgreSQL connection values securely through the environment or a protected passfile. Do not paste live credentials into command history.

```sh
umask 077
pg_dump --format=custom --no-owner --no-privileges --file=twiggy-backup.dump
pg_restore --list twiggy-backup.dump > twiggy-backup-manifest.txt
```

Move the dump to approved encryption and storage. Track timestamp, Alembic revision, database version, checksum and retention expiry. Keep encrypted receipts and approval keys separately protected. A logical dump includes sensitive history and must stay out of Git and CI artifacts.

For a restore rehearsal, create a new empty private database, set `PGDATABASE` to that database name and run

```sh
pg_restore --exit-on-error --single-transaction --no-owner --no-privileges \
  --dbname="$PGDATABASE" twiggy-backup.dump
```

Check migration revision, row counts, order receipts and fulfilment deadlines. Start a compatible API with the matching secrets but inference disabled. Verify read-only tracking and a fresh evaluation session before accepting writes. Treat externally lost approvals or expired tokens conservatively. Reconcile completed records before rebuilding baskets. Production restore or key rotation requires explicit authorization and a maintenance window. Never restore over the current database as a test.

Record the actual Railway service and build IDs, deployed commit, schema revision and last successful restore. A Railway rollback can restore historical variables along with the image. Check revision and approval-key compatibility before using it. Keep restored database copies private. [Railway backups](https://docs.railway.com/volumes/backups) · [Image retention and rollback](https://docs.railway.com/pricing/plans).
