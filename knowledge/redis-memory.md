---
title: Queue storage in Redis
service: parcels-redis
version: 1
---

Redis holds the notification queue in memory only. Nothing is written to disk.

## Never restart Redis to clear a problem

Restarting it deletes every waiting message, and those customers never get an email. The parcels themselves are safe, because they are in PostgreSQL.

## When memory runs out

Redis is limited to 64 MB and refuses new messages when it is full. It never removes old messages to make room. The bookings API then returns errors, although parcels are still being saved.
