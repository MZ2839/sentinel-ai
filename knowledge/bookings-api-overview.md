---
title: How the bookings API works
service: parcels-api
version: 1
---

The bookings API accepts new parcels and answers tracking requests. It saves parcels in PostgreSQL and adds one message to the notification queue for each booking.

## Normal behaviour

Most requests finish within a few hundredths of a second. Each one is logged as `request_finished` with its route, status and duration. Almost all of them succeed.

## If the queue cannot be reached

The parcel is saved first and the message is added second. If Redis fails between the two, the customer sees an error even though the parcel exists, and no email will ever be sent for it. Do not tell the customer to book again before checking.
