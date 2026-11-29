---
id: INC-9
kind: incident
title: Four-hour outage debugged blind — no correlation ids in logs
date: 2025-05-06
source: INC-9 postmortem, Northstar incident review
component: api-gateway
---

A gateway fault took four hours to diagnose because logs from the
gateway, billing and auth could not be correlated: each service logged
in its own format with no shared request identifier. The fault itself
was a one-line fix once found.
