---
title: Notification capacity and busy periods
service: notifier-worker
version: 1
---

There is one notification worker. It sends about nine emails a second at most. Bookings usually arrive at about two a second, so there is normally plenty of room.

## When bookings arrive faster than emails are sent

The queue grows by the difference between the two rates. Emails still go out in order, but each one waits behind all the messages before it, so the delay keeps rising for as long as the busy period lasts.

## Estimating when the queue will clear

Once bookings slow down, divide the number waiting by nine minus the booking rate. With 3,000 waiting and two bookings a second, that is about seven minutes.

## Adding capacity

There is no approved way to add a second worker. Two workers have never been tested together. Tell the platform team how long the queue is and how fast it is growing, and tell customer support that emails are late but not lost.
