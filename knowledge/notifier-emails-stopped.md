---
title: Getting booking emails moving again
service: notifier-worker
version: 1
---

Customers expect an email soon after they book a parcel, and they call us when it does not arrive. The notification worker sends those emails. When it stops sending, bookings carry on as normal and the queue grows.

## Before you start

Check that new bookings are still going through. If they are, the bookings API is fine and only the notification worker needs attention.

## Restarting the worker

Restart the notification worker. It starts fresh, reconnects to the queue and carries on from where it stopped. No emails are lost, because the messages stay in the queue. This is quick and safe, so do it first and look into the reason later.

## Checking that it worked

Give the worker five minutes to catch up. If emails are still not arriving, restart it once more.
