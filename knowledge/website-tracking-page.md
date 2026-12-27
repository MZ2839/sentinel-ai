---
title: Tracking page shows no parcel
service: parcels-web
version: 1
---

The tracking page asks the bookings API for one parcel by its number.

## A number that is not found

Most often the number was typed wrongly. A tracking number is 36 characters long, including four hyphens. Copying it from the booking page avoids mistakes.

## A page that does not load

Try another parcel. If no parcel can be shown, check whether the bookings API can be reached. If only one fails, save its number and tell the website team.
