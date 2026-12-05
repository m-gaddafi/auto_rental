# Architecture Index

## Implementation Guide

This index is not the full contract. Do not implement from this file alone; follow the artifact paths below.

### Global artifacts

- `unit_graph.yaml` — all workers: locate their unit, public entry points, dependencies, and shared references.
- `wire_contracts.yaml` — workers touching REST/API behavior: filter rows by `unit`; preserve request, response, error, and authorization shapes.
- `shared_modules.yaml` — workers using common data/framework modules: filter `modules` by `used_by_units`; use only listed fields.
- `cross_unit_state.yaml` — workers touching cross-unit persisted state: filter flows where `writer.unit` or `reader.unit` matches the assigned unit.
- `project-structure.md`, `tech-stack.md`, and `data-model.md` — all workers: use as repository and schema context, not as implementation contracts.
- `units/<unit>/unit_decomposition.yaml` — design only: candidates are optional, not committed target boundaries.

There are no user-declared seams or requested migration cut points in this analysis; `seams.yaml` is omitted. No migration/rewrite scope was requested, so `migration_boundary.yaml` is omitted.

### Unit: `authentication`

- External trigger: login page and `/api/auth/login/`, `/logout/`, `/me/`, `/create-manager/`.
- Must read `units/authentication/behavior.yaml` for session side effects and authentication branches; `units/authentication/bindings.yaml` for route/config wiring; and `units/authentication/unit_decomposition.yaml` for optional split candidates.
- Global rows: `wire_contracts.yaml` where `unit: authentication`; `shared_modules.yaml` where `used_by_units` includes `authentication`; `cross_unit_state.yaml` where writer or reader is `authentication`.
- Before DONE report: artifact paths read, preserved session and error behavior, unresolved contracts, and verification evidence.

### Unit: `dashboard`

- External trigger: dashboard SPA tab and `GET /api/dashboard/`.
- Must read `units/dashboard/behavior.yaml`, `units/dashboard/bindings.yaml`, and `units/dashboard/unit_decomposition.yaml`.
- Global rows: wire contracts for `dashboard`; shared modules where `used_by_units` includes `dashboard`; cross-unit flows touching `dashboard`.
- Before DONE report: paths read, preserved metrics and role-specific rejection visibility, unresolved contracts, and verification evidence.

### Unit: `rent-ledger`

- External trigger: rent ledger SPA tab and `GET /api/units/rent-sheet/`.
- Must read `units/rent-ledger/behavior.yaml`, `units/rent-ledger/bindings.yaml`, and `units/rent-ledger/unit_decomposition.yaml`.
- Global rows: wire contracts for `rent-ledger`; shared modules where `used_by_units` includes `rent-ledger`; cross-unit flows touching `rent-ledger`.
- Before DONE report: paths read, preserved monthly calculations/cell states, unresolved contracts, and verification evidence.

### Unit: `master-log-history`

- External trigger: `GET /api/masterlog/`.
- Must read `units/master-log-history/behavior.yaml`, `units/master-log-history/bindings.yaml`, and `units/master-log-history/unit_decomposition.yaml`.
- Global rows: wire contracts for `master-log-history`; shared modules where `used_by_units` includes `master-log-history`; cross-unit flows touching `master-log-history`.
- Before DONE report: paths read, preserved filters/order/cap, unresolved contracts, and verification evidence.

### Unit: `properties-units`

- External trigger: properties/units SPA tab and `/api/properties/`, `/api/units/`.
- Must read `units/properties-units/behavior.yaml`, `units/properties-units/bindings.yaml`, and `units/properties-units/unit_decomposition.yaml`.
- Global rows: wire contracts for `properties-units`; shared modules where `used_by_units` includes `properties-units`; cross-unit flows touching `properties-units`.
- Before DONE report: paths read, preserved occupancy/status/CRUD behavior, unresolved contracts, and verification evidence.

### Unit: `receipt-import`

- External trigger: receipt import SPA tab and `/api/payments/parse/`, `/api/payments/import/`.
- Must read `units/receipt-import/behavior.yaml`, `units/receipt-import/bindings.yaml`, and `units/receipt-import/unit_decomposition.yaml`.
- Global rows: wire contracts for `receipt-import`; shared modules where `used_by_units` includes `receipt-import`; cross-unit flows touching `receipt-import`.
- Before DONE report: paths read, preserved parsing/deduplication behavior, unresolved contracts, and verification evidence.

### Unit: `payment-confirmation`

- External trigger: manager allocation SPA tab and `/api/confirmations/pending/`, `/api/confirmations/`.
- Must read `units/payment-confirmation/behavior.yaml`, `units/payment-confirmation/bindings.yaml`, and `units/payment-confirmation/unit_decomposition.yaml`.
- Global rows: wire contracts for `payment-confirmation`; shared modules where `used_by_units` includes `payment-confirmation`; cross-unit flows touching `payment-confirmation`.
- Before DONE report: paths read, preserved allocation-total validation and atomic writes, unresolved contracts, and verification evidence.

### Unit: `payment-verification`

- External trigger: verification SPA tab and `/api/confirmations/verifications/`, `/<id>/verify/`, `/<id>/reject/`.
- Must read `units/payment-verification/behavior.yaml`, `units/payment-verification/bindings.yaml`, and `units/payment-verification/unit_decomposition.yaml`.
- Global rows: wire contracts for `payment-verification`; shared modules where `used_by_units` includes `payment-verification`; cross-unit flows touching `payment-verification`.
- Before DONE report: paths read, preserved approval/rejection/ledger-sync transactions, unresolved contracts, and verification evidence.
