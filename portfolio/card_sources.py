"""Credit-card statement sources, with no database import.

`ITEMISED_CARD` is the line-item statement; the other members are the card bill.
`dbs` is the bank account, not a card. One tuple so the recurring detector, the cash
classifier and the cash_txn comment cannot drift.

These names live in the kernel, not `portfolio.spending`: `build/classify_cash.py` reads
them, and build may import only the kernel. `portfolio.spending` opens the database.
"""
ITEMISED_CARD = "dbs-cc"
CARD_SOURCES = (ITEMISED_CARD, "hsbc", "trust")
