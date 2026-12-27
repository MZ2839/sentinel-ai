---
title: Backing up and restoring the parcels database
service: parcels-db
version: 1
---

A full backup is taken at 2 am each day and kept for 30 days.

## Checking last night's backup

Look for the newest file in the backup store. It should be from today and about the same size as yesterday's.

## Restoring

Restore into a new, empty database and never over the live one. Compare the number of parcels with the live database before switching to it. Restoring needs approval from the platform team.
