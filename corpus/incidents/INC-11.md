---
id: INC-11
kind: incident
title: Stale pricing pages served for six hours
date: 2025-09-19
source: INC-11 postmortem, Northstar incident review
component: api-gateway
---

After a pricing change, the public pricing pages kept serving the old
prices for six hours. The pages were cached at the gateway with no
cache-busting on deploy, and the deploy pipeline set cache headers in the
application — where a later refactor had silently dropped them.
