# Order not syncing to the ERP (NetSuite)

**Symptoms:** an activated order has no ERP ID after 30 minutes, or the ERP shows old values.

**Check first**
1. Order Status must be *Activated*. Draft orders do not sync.
2. The account needs a billing address and a billing contact. A missing one fails the integration silently.
3. Look at the integration error field on the order (or the middleware log) for the exact message.

**Root causes seen before**
- A field that did not carry from the quote to the order (payment terms, PO number).
- A nightly job overwriting a value the rep corrected by hand.

**Route to order management when** the order is activated, the account is complete, and the error points to the ERP side.
