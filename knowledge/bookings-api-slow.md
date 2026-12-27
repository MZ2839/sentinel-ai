---
title: Slow or failing requests to the bookings API
service: parcels-api
version: 1
---

Start with the response time and the share of requests that fail. Then find out whether every route is affected or only one.

## Database connections

The API shares five database connections between all requests. A request that finds none free waits for one. Long-running queries therefore slow down requests that have nothing to do with them.

## Requests that fail

A status of 500 or above is a fault in the API or in something it depends on. The traceback is in its log. A status from 400 to 499 is a problem with what was sent, and is usually the caller's mistake.
