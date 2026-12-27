---
title: Setting aside a message that cannot be sent
service: notifier-worker
version: 1
---

Each message must be sent at least once. The worker moves a message to an in-flight list while sending it and removes it afterwards. If the worker stops part of the way through, it puts the message back at the front of the queue when it starts again.

This protects messages from being lost. It also means that a message the worker cannot handle is the first one it tries after every restart.

## Finding the message

A failed send is logged as `notification_failed`, with the `message_id` and the error. Compare several failures. One ID repeated is a problem with that message. Many different IDs point to something that affects all of them, such as the mail provider.

## Setting it aside

Move only the message with that ID out of the queue, and keep it so that it can be examined and sent later. Never empty the queue, because every other message in it belongs to a customer.

The operations service cannot do this yet. Ask the platform team.

## Checking that it worked

The worker stays up for several minutes and the queue shrinks. Then tell the bookings team what was wrong with the message.
