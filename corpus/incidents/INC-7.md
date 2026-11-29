---
id: INC-7
kind: incident
title: Session fixation incident — pre-auth session ids honoured after login
date: 2025-06-02
source: INC-7 postmortem, Northstar incident review
component: auth
---

An attacker could fixate a victim's session id before login and ride the
authenticated session afterwards, because the session library in use
(AuthLib-A) did not rotate session ids at the authentication boundary and
the application had not enabled the rotation option. No customer data was
confirmed accessed. The incident forced a re-decision of the whole
session strategy (see ADR-014) rather than a point fix.
