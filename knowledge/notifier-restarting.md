---
title: Restarting the notification worker
service: notifier-worker
version: 1
status: retired
---

Retired in favour of "Pausing and resuming the notification worker". It was written when the pause was kept in the worker's memory.

## When to restart

Restart the worker whenever booking emails stop. If someone has left it paused, a restart clears the pause and emails start again.
