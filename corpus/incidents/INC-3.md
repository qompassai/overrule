---
id: INC-3
kind: incident
title: Double-charge incident — payment retries without idempotency
date: 2025-02-11
source: INC-3 postmortem, Northstar incident review
component: billing
---

A gateway timeout during a deploy caused the billing service to retry 212
subscription charges. The payment provider treated each retry as a new
charge because retries carried no idempotency key. All duplicate charges
were refunded; the postmortem action was a hard rule for payment retries.
