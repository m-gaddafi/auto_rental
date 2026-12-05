# Data Model

## Entity inventory

- `accounts.CustomUser`
  - table: `accounts_customuser`
  - fields: inherited `id`, `password`, `last_login`, `is_superuser`, unique `username`, `first_name`, `last_name`, `email`, `is_staff`, `is_active`, `date_joined`, `groups`, `user_permissions`, plus `role`
  - role default: `user`
- `apps.units.Property`
  - table: `apps_units_property`
  - fields: `id`, `name` unique, `is_active`
- `apps.units.Unit`
  - table: `apps_units_unit`
  - fields: `id`, nullable `property_id`, `unit_id` unique, `tenant_name`, `tenant_phone`, `monthly_rate`, `is_active`, `is_occupied`
  - save behavior: `is_active` is synchronized to `is_occupied`
- `apps.payments.RawPayment`
  - table: `apps_payments_rawpayment`
  - fields: `id`, `transaction_id` unique, nullable `payment_date` and `payment_time`, sender/recipient names, sender phone, amount, nullable balance, raw text, nullable `matched_unit_id`, status (`pending`, `confirmed`, `manual`, `manager_reviewed`), timestamps
- `apps.confirmations.Confirmation`
  - table: `apps_confirmations_confirmation`
  - fields: `id`, `payment_id`, nullable `selected_unit_id`, payment status (`full`, `partial`, `overpayment`, `unpaid`), payment month/year, confirmation tag/comment, rejection comment, confirmer/time, verification status (`pending`, `verified`, `rejected`), verifier/time
- `apps.confirmations.PaymentAllocation`
  - table: `apps_confirmations_paymentallocation`
  - fields: `id`, `confirmation_id`, nullable `unit_id`, amount, allocation tag (`full`, `part`, `bal`), payment month/year, comment
- `apps.masterlog.MasterLogEntry`
  - table: `apps_masterlog_masterlogentry`
  - fields: `id`, `payment_id`, nullable `unit_id`, tenant name, amount paid, status, payment status (`full`, `partial`, `overpayment`, `unpaid`), payment month/year, confirmation tag/comment, timestamps

## Relationships

- Property 1-to-many Unit
- Unit is referenced by many RawPayment rows through the optional `matched_unit_id` foreign key
- RawPayment 1-to-many Confirmation
- Confirmation 1-to-many PaymentAllocation
- Unit 1-to-many Confirmation selected units
- Unit 1-to-many PaymentAllocation
- RawPayment 1-to-many MasterLogEntry
- Unit 1-to-many MasterLogEntry

## Key entities

1. `Property` — property grouping for units.
2. `Unit` — rentable unit and tenant/rate state.
3. `RawPayment` — imported or manually entered payment source.
4. `Confirmation` — manager allocation approval pending verification.
5. `PaymentAllocation` — exact unit/month/amount split for a confirmation.
6. `MasterLogEntry` — verified canonical accounting row.

## Transaction boundaries

- Confirmation creation is atomic across Confirmation and PaymentAllocation creation.
- Verification and rejection are atomic across confirmation/payment status updates.
- Verification additionally invokes `sync_master_log` inside the transaction in `apps/confirmations/api.py:142`.
