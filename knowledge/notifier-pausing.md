---
title: Pausing and resuming the notification worker
service: notifier-worker
version: 2
---

The worker can be told to leave the queue alone. This is done on purpose, for example while the mail provider does maintenance. Bookings continue and their messages wait in the queue.

## How to tell whether it is paused

The worker logs `consumption_paused` once when a pause begins and `consumption_resumed` once when it ends. In between it keeps running and keeps writing heartbeats, each with nothing sent.

The pause is stored in Redis and not in the worker. Restarting the worker does not end it.

## Before resuming

Find out who paused it and why. If the mail provider is still doing maintenance, sending will fail. Resuming needs approval.

## Resuming

Ask the operations service to resume the worker. It removes the pause and does nothing else. Asking twice is safe.

## Checking that it worked

The worker starts sending within a few seconds. The queue should shrink steadily at up to about nine messages a second. If it drops to zero at once, messages were lost and not sent.
