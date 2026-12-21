# Local order lifecycle audit

2026-12-21T15:10:43+00:00 · 18/18 checks passed. Two evaluation accounts and two simulated orders created. One delivered, one cancelled.

Run `PYTHONPATH=backend backend/.venv/bin/python -m scripts.run_order_lifecycle_audit --restart` at 60× with the local worker enabled during Bengaluru service hours.

The Compose API stopped at PREPARING and remained stopped through the original deadline. PostgreSQL still showed PREPARING before startup. The worker reached DELIVERED before the next HTTP read. Stop through observed recovery took 17.488 seconds, including intentional downtime.

ID | Check | Observed | Result
---|---|---|---
L01 | Fresh accounts | Distinct evaluation sessions | PASS
L02 | Dynamic search | Open compatible dish | PASS
L03 | Cart addition | One priced line | PASS
L04 | Preview | Ordinary value | PASS
L05 | Place | PLACED receipt | PASS
L06 | Initial track | PLACED at 60x | PASS
L07 | Worker progression | ACCEPTED then PREPARING | PASS
L08 | Recovery after downtime | DELIVERED with zero remaining | PASS
L09 | Ordered timeline | All five unique events | PASS
L10 | Second placement | Distinct purchase | PASS
L11 | Cancel before cutoff | Cancelled from PLACED | PASS
L12 | Cancelled order after deadline | No resumed progress | PASS
L13 | Foreign tracking | 404 order_not_found | PASS
L14 | Foreign cancellation | 404 order_not_found | PASS
L15 | Placement replay | Historical PLACED response | PASS
L16 | PostgreSQL fulfilments | Two terminal rows without pending deadlines | PASS
L17 | PostgreSQL event counts | One placement per order | PASS
L18 | Purchase integrity | Both original receipts match history | PASS

Operation | n | Mean ms | Median ms | P95 ms
---|---:|---:|---:|---:
Tracking | 30 | 3.282065 | 2.164688 | 4.349041
First cancellation | 1 | 3.437417 | 3.437417 | 3.437417
Repeated cancellation | 10 | 2.695371 | 2.687625 | 3.004167

Sequential loopback HTTP includes Docker, authentication and database work. P95 uses nearest rank. First cancellation is a single observation. See [worker measurements](DELIVERY_SIMULATOR.md).
