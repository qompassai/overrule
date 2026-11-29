---
id: INC-18
kind: incident
title: Chargeback spike — payment webhooks accepted without signature checks
date: 2025-11-15
source: INC-18 postmortem, Northstar incident review
component: billing
blocks: [T-52]
---

Forged payment webhooks marked invoices as paid, and instant refunds
were issued against them before reconciliation caught the mismatch.
Instant refunds stay disabled (T-52 blocked by this incident) until
webhook verification (ADR-023) is live everywhere.
