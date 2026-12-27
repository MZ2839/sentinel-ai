---
title: How booking emails are sent
service: notifier-worker
version: 1
---

When a parcel is booked, the bookings API saves it and adds a message to a queue in Redis. The notification worker takes one message at a time and sends the email. The customer sees the booking succeed before the email is sent, so the two can fail separately.

## Normal behaviour

An email normally leaves within half a second of the booking. The queue is close to empty. The worker writes a `heartbeat` line every 15 seconds with the number of emails sent since the last one.

An occasional `mail_provider_retry` warning is normal. The worker tries again and the email is sent.

## What to measure

- Emails sent per second, compared with parcels booked per second
- The number of messages waiting, which the bookings API reports. It can still be read when the worker is down.
- Whether the worker can be reached
- The time from booking to email. This only covers emails that were sent, so it says nothing when none are.
