---
title: Settings of the bookings API, and how to roll them back
service: parcels-api
version: 1
---

Some settings of the bookings API can be deployed without restarting it. It reads them again every two seconds.

## What can be set

| Setting | Meaning | Standard value |
|---|---|---|
| `address_lookup_timeout_seconds` | How many seconds the API waits for the address lookup | 3 |

Each deployment has a version number. The API logs `configuration_changed` once for each deployment, with the old and the new value of everything that changed.

## Rolling back

Ask the operations service to roll back the settings. The last deployment is removed and the standard values apply again. This undoes every setting in that deployment, also those that were right. It needs approval, and asking twice is safe. Restarting the API does not undo a deployment.

## Checking that it worked

The API logs `configuration_changed` again within a few seconds. Then check the share of requests that fail over the next two minutes.
