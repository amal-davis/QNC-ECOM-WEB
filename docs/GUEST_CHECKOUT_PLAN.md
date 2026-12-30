# Guest checkout: plan

Status: plan only, 30 December 2026. Nothing is built. QNC decides (PRD D4), after asking its lawyer.

## The question

Should a customer be able to order without creating an account?

Today they must log in or register first (PRD CHK-01). QNC's lawyer should say whether that is allowed: making people create an account they do not need for a purchase may count as a "dark pattern" (forced action), and QNC signs a yearly certificate that the site has none.

## Recommendation

Allow both, and decide **before S3 starts**. S3 creates the order tables, the payment page and the order emails. Built for guests from the start, this is a small addition. Added later, it changes a live orders table and the payment rules.

Customers would still be able to log in or create an account at checkout. An account would be offered, never required.

## What the customer sees

1. "Log in or create an account to check out" becomes "Continue as a guest", with "Log in" as the other choice.
2. The Contact step asks for an email as well as the mobile number. For a logged-in customer the email stays fixed, as now.
3. Address, delivery, billing, review and payment stay the same.
4. The confirmation page and email have a private link to the order. "Track your order" already works without an account.
5. After the order: "Create an account" as an offer, not a step.

Planner quotations still need an account, because designs are saved to one.

## What changes

Size: S is a small change in one place, M touches several files and their tests, L needs new rules and careful testing.

| Part | Change | Size |
|---|---|---|
| Checkout pages (`orders/views.py`, `templates/orders/`) | Drop the log in requirement, add the guest choice, and an editable email in the Contact step | M |
| Order model (`docs/DATA_MODEL.md` section 6) | `user` may be empty for store orders. `contact_email` and `contact_phone` come from checkout, not from the account. A planner order must still have a user | S before S3, M after |
| `create_order` (`docs/INTEGRATION.md` section 6) | `user` may be `None` when `source` is `"store"`. This changes the contract, so **Akhil must agree first**. His code must not expect a user on store orders when it receives `order_paid` | S, plus his review |
| Pay page (DATA_MODEL section 8, step 1) | It checks that the order belongs to the user. A guest is checked by the signed order link or the checkout session instead | M |
| Order page and documents | The signed link (30 days) already opens the order page. Receipts and invoices need the same check before a file is given (ORD-08), and a new link once the old one ends | M |
| Emails | Sent to the order's own email, with the signed link | S |
| Abuse limits | A limit on guest orders per IP address and per email, like the log in limits (ACC-06) | S |
| Joining a guest order to an account | Later, and only after the customer proves the email is theirs. Not in the first version | L |
| Tests and docs | Access to another person's order, payment, tracking and emails, for guests and for accounts | M |

No change: the cart (it already works without an account), prices, GST, delivery charges, Razorpay and the tracking page.

**Overall: medium before S3, large after launch.** The slow parts are the two decisions (QNC with its lawyer, and Akhil), not the code.

## Risks

| Risk | Effect | What we would do |
|---|---|---|
| Mistyped email | The order email, with name and address, goes to a stranger, and the customer gets nothing | Show the email again at the review step. Keep the mobile number required, so staff can call. Tracking also works with the phone |
| Orders joined to the wrong account | Registering does not check that an email is yours today. If old orders appeared automatically, anyone could register with another person's email and see them | Never join by email alone. Leave joining out of the first version |
| A shared or forwarded order link | Whoever has it sees the order | As now: signed, ends after 30 days, never indexed, phone partly hidden on the tracking page |
| Fake or repeated orders | Staff time, and stock questions | Unpaid orders are cancelled after 72 hours (CHK-10), no cash on delivery, and the limits above |
| Coupon limits per customer | A guest can use another email | If coupons are approved, count by email and phone, and accept that it is not exact |
| Personal details without an account | A guest has no profile page to see or delete their details | The privacy policy says how to ask. Staff find orders by email or phone (ACC-08 needs a guest version) |
| Contract change with Akhil | Planner errors on store orders with no user | Agree it before S3, with a test on both sides |

## If the answer is no

Keep CHK-01 and keep registering short, as it is now. Record the lawyer's answer with the dark patterns self-audit, because the certificate has to cover it.

## Decisions needed

1. **QNC's lawyer:** may checkout require an account?
2. **QNC:** guest checkout, yes or no? (PRD D4, before S3 starts)
3. **Akhil:** `user=None` for store orders in `create_order` and `order_paid`. Only if QNC says yes.
