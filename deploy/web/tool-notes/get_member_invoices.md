---
title: "Skool payments: one member's invoices in your AI chat"
description: "get_member_invoices lists a member's Skool invoices with status, amount, tax, attempts, refunds and disputes. Admin only, no card data, no e-mails."
h1: get_member_invoices, the payment history of one member
related: list_members, get_community_report, get_member_course_progress
---

## params
- community_slug: Your community, the name in the skool.com address.
- member_id: The membership id from a list_members record.
- invoice_id: Empty for the list of invoices, or one invoice id to get that invoice in full.
- limit: How many invoices per call.
- offset: How many to skip, for paging back further.
- product_type: Empty for everything, or membership or course.

## why
`get_member_invoices` answers money questions about one person. Did their payment go through? How often did Skool retry? Did they get a refund? Is there a dispute?

The situation is always the same: a member writes "I was charged twice" or "my access is gone but I paid", and you need facts before you answer. Without catknows that's a trip through the billing screens. With it you ask your AI and get the invoices newest first: number, dates, status (paid, open, uncollectible), amount, tax, currency, number of attempts, refunded, disputed.

Ask for one invoice by id and you get the deep view: automatic and manual attempts, the decline code and the fees. A decline code like "insufficient funds" is a very different conversation than "card expired", and now you know which one you're having.

## ask
- "Show me Example Lena's invoices in my community."
- "Did this member's last payment go through? If not, why?"
- "Has anyone refunded or disputed? Check the members whose payment failed."
- "Open the newest invoice of Tom and tell me the decline code."

## example
A made-up member with a failed renewal could look like this:

| Invoice | Date | Status | Amount | Attempts |
|---|---|---|---|---|
| EX-0003 | Dec 2 | open | 29.00 USD | 3 |
| EX-0002 | Nov 2 | paid | 29.00 USD | 1 |
| EX-0001 | Oct 2 | paid | 29.00 USD | 1 |

Asking for EX-0003 in full then adds the decline code and the fees. Invoice numbers, dates and amounts are examples. Amounts come in the currency's main unit, so 29.0 means 29 dollars.

## limits
- Admin only, and only for your own community.
- No card data and no e-mail addresses, ever. You see the money side, not the wallet.
- It needs the `member_id` from `list_members`, so your AI looks the person up first. To find everyone whose payment failed, it starts from the member list (`payment_failed`) and then opens invoices for those people.
- This is money data about real people. Use it to help them, don't paste it into a public post.

## faq
Q: Can I see which members have a failed payment?
A: Yes, in two steps. `list_members` marks them with `payment_failed`, then this tool shows each one's invoices and the decline code.
Q: Does catknows change anything about payments?
A: No. This tool only reads. Refunds and plan changes stay in Skool.
Q: Are amounts in cents?
A: No, in the currency's main unit. 7.0 means 7 dollars.
