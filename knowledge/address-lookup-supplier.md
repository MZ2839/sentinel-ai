---
title: The address lookup, which another company runs
version: 1
---

We pay another company to tell us whether a suburb exists. The bookings API asks it once for each new booking and does not save the answers. Without an answer, the booking is refused and nothing is saved.

## What we can see

We cannot see inside this service. We have no logs or measurements from it. All we know is how long the API waited for each answer. An answer normally takes about a hundredth of a second.

The API does not wait for ever. When it stops waiting, it logs `address_lookup_timeout` with the number of seconds that it had waited.

## What we can do

Nobody here can repair or restart this service. Call the supplier's support line, which is open day and night, and tell them when it began. Then tell the customer support team, so that they can take bookings by phone.
