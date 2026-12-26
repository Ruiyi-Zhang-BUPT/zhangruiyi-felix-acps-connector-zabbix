# ADR 0002: Deny-by-default RBAC here, Zabbix RBAC remains authoritative there

- Status: accepted
- Date: 2026-12-27

## Context

Agents need useful read and incident response abilities. Broad API coverage and write access create risk. Zabbix already has its own user, role and host-group permission model.

## Decision

- Role names: `viewer` (read only), `responder` (read + incident acknowledgement), `operator` (responder + monitoring configuration writes, including maintenance and host maintenance fields), `administrator` (all, including governance and account APIs).
- The connector checks a permission atom before any provider call, and checks the pinned API method catalog for pass-through calls. Unknown methods are refused before any network request.
- The outbound Zabbix identity is configured separately. Connector RBAC can only narrow what that identity can do; it cannot increase it. A request allowed locally may still be denied by Zabbix.
- Inbound tokens are hashed (SHA-256) in configuration. In loopback mode the local principal is trusted only while the listener is bound to loopback; a non-loopback bind requires bearer authentication.

## Consequences

- Static role files are easy to audit. Fine-grained host-group scoping is delegated to Zabbix permissions for v1 and is documented as a boundary.
- Adding new API methods requires refreshing the pinned catalog and reviewing its classification.
