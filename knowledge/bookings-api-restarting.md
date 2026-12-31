---
title: Restarting the bookings API
service: parcels-api
version: 1
---

The operations service can ask the API to stop. It finishes the requests that it has begun, stops, and is started again by itself. This takes about ten seconds, and nobody can book or track a parcel meanwhile. It needs approval.

## What a restart changes

- Every database connection is closed, and new ones are opened when they are needed.
- Requests that were waiting are answered with an error or are lost.

## What a restart does not change

- Parcels that were saved, and messages in the queue
- Settings that were deployed
- Anything outside the API, such as the address lookup or PostgreSQL

If the API reaches the same state again after a restart, tell the developers. A restart gains time and is not a repair of the program.

## Checking that it worked

Wait two minutes. Bookings should be going through, almost none should fail, and each should take well under a second.
