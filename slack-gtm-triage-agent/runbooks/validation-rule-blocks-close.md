# Validation rule blocks moving an opportunity to Closed Won

**Symptoms:** the rep sees an error on save when moving an opportunity to Closed Won.

**Common causes**
1. *Primary quote not synced:* the opportunity has no synced primary quote. Mark the approved quote as Primary.
2. *Missing required close fields:* Close Reason, Contract Start Date or Billing Contact is empty.
3. *Amount mismatch:* opportunity amount differs from the primary quote total, usually because a line was edited after sync. Re-sync the quote.

**Reply template**
> The error comes from a rule that checks {cause}. To fix it: {fix}. Then try Closed Won again.

**Create a case when** the rule blocks a deal that meets all the documented requirements. That means the rule itself is wrong.
