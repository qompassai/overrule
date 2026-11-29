---
id: INC-14
kind: incident
title: Blue-green cutover outage — bad config reached the whole fleet at once
date: 2025-10-12
source: INC-14 postmortem, Northstar incident review
component: web-app
---

A configuration error in a routine deploy passed health checks, and the
blue-green cutover moved 100% of traffic onto it in one step. The site
was down for forty minutes while the old environment was restored. The
postmortem conclusion was about blast radius, not the config error:
no single action should be able to break everything at once.
