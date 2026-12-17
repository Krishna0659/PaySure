# Accounting and provider evidence

```mermaid
flowchart TD
  A[Order request] --> B{Response known}
  B -->|No| C[Investigate by receipt]
  B -->|Yes| D[Await verified capture]
  C -->|Matched| D
  D --> E[Credit project once]
  E --> F{Dispute open}
  F -->|Yes| G[Freeze allocation]
  F -->|No| H[Authorized release or refund]
  H --> I[Internal entitlement]
  I --> J[Reserve for dispatch]
  J --> K[Provider evidence]
  K --> L[Bank credit still unverified]
```

Validate amounts with Decimal at the boundary and journal signed integer paise. Reject invalid precision, booleans, zero postings and unbalanced operations. Provider scope, event identity, payload hash and capture business identity serve different purposes. A new webhook ID must never earn another credit for the same capture. Reused operation keys require the same fingerprint. The provider reference uniqueness constraint is scoped by account.

```mermaid
flowchart TD
  A[Operation key and fingerprint] --> B[Debit source]
  A --> C[Credit destination]
  B --> D[Sum equals zero]
  C --> D
  D --> E[Check protected balances and project totals]
  E --> F[Commit immutable postings]
  F --> G[Corrections by compensating operation]
```

For every tracked invoice, captured paise must equal released plus refunded plus remaining project funds. Financial discrepancies invalidate the run. A processed transfer can finish internal accounting while bank delivery remains unverified. A reversal must agree with the total and never decrease previously recorded reversed paise. Missing, conflicting or throttled responses must retain the reservation for investigation. No second creation attempt.

Review the existing milestone 4–8 suites and the new scope, contradictory reversal, timeout and competing allocation cases. No official provider session was exercised. Actual duplicate delivery, late confirmation, rate limits, reversals, fee policy and partner settlement remain unverified.
