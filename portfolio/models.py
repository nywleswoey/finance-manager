"""SQLAlchemy 2.0 models — the schema Alembic migrates (`migrations/`).

Money/qty use Numeric for exactness. Enum-like fields are String (broker formats vary);
constrained in app code, not DB enums, to stay flexible as new statement types appear.
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# JSONB on Postgres (indexable, native), plain JSON on SQLite so the model builds under the
# in-memory test DB (tests/test_spending.py et al.).
JSON_B = JSON().with_variant(JSONB, "postgresql")

QTY = Numeric(20, 8)
MONEY = Numeric(20, 4)
RATE = Numeric(20, 8)


class Base(DeclarativeBase):
    pass


# ---------------- reference ----------------
class Account(Base):
    __tablename__ = "account"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True)        # Tiger Prime, CDP, CPF, SRS, Moomoo, FSM
    broker: Mapped[str | None] = mapped_column(String(64))
    funding_bucket: Mapped[str] = mapped_column(String(8))           # cash | cpf | srs
    base_currency: Mapped[str] = mapped_column(String(3), default="SGD")
    opened: Mapped[dt.date | None] = mapped_column(Date)   # stored, no reader
    closed: Mapped[dt.date | None] = mapped_column(Date)   # stored, no reader
    __table_args__ = (CheckConstraint("funding_bucket in ('cash','cpf','srs')"),)


class Security(Base):
    __tablename__ = "security"
    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_ticker: Mapped[str] = mapped_column(String(24), unique=True)
    name: Mapped[str] = mapped_column(String(128))
    market: Mapped[str | None] = mapped_column(String(4))            # US | HK | SG
    asset_type: Mapped[str] = mapped_column(String(16), default="stock")  # stock|fund|reit|etf|bond
    currency: Mapped[str | None] = mapped_column(String(3))
    isin: Mapped[str | None] = mapped_column(String(16))             # stored, no reader
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    aliases: Mapped[list[SecurityAlias]] = relationship(back_populates="security", cascade="all, delete-orphan")


class SecurityAlias(Base):
    __tablename__ = "security_alias"
    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id", ondelete="CASCADE"))
    alias: Mapped[str] = mapped_column(String(128))                  # code or name variant
    source: Mapped[str | None] = mapped_column(String(32))
    security: Mapped[Security] = relationship(back_populates="aliases")
    __table_args__ = (UniqueConstraint("alias", name="uq_alias"),)


class CorporateAction(Base):
    """The carry reads `from_ticker`, `to_ticker`, and `type` only.

    `date`, `security_id`, `ratio_num`, and `ratio_den` are written by `scripts/seed.py`
    and not read. The S51→5E2 20:1 is applied in `build/build_ledger.py`.
    """
    __tablename__ = "corporate_action"
    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[int | None] = mapped_column(ForeignKey("security.id"))  # informational
    date: Mapped[dt.date | None] = mapped_column(Date)                          # informational
    type: Mapped[str] = mapped_column(String(16))                    # rename|split|consolidation|merger|switch (performance.CARRY_TYPES) | distribution
    from_ticker: Mapped[str | None] = mapped_column(String(24))
    to_ticker: Mapped[str | None] = mapped_column(String(24))
    ratio_num: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # informational
    ratio_den: Mapped[Decimal | None] = mapped_column(Numeric(18, 6))  # informational
    notes: Mapped[str | None] = mapped_column(Text)


# ---------------- ledger ----------------
class ImportBatch(Base):
    __tablename__ = "import_batch"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(32))
    filename: Mapped[str] = mapped_column(String(256))
    file_hash: Mapped[str] = mapped_column(String(64))
    imported_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    rows_in: Mapped[int] = mapped_column(Integer, default=0)
    rows_new: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(16), default="ok")
    __table_args__ = (UniqueConstraint("file_hash", name="uq_batch_filehash"),)


class Txn(Base):
    __tablename__ = "txn"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"))
    security_id: Mapped[int | None] = mapped_column(ForeignKey("security.id"))
    trade_date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    settle_date: Mapped[dt.date | None] = mapped_column(Date)        # stored, no reader
    action: Mapped[str] = mapped_column(String(24))                  # broker's own spelling; performance.CASH_TRADE / ZERO_CASH are the vocabulary
    qty_signed: Mapped[Decimal] = mapped_column(QTY, default=0)
    price: Mapped[Decimal | None] = mapped_column(MONEY)
    gross_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    fees: Mapped[Decimal | None] = mapped_column(MONEY)
    currency: Mapped[str | None] = mapped_column(String(3))
    source_file: Mapped[str | None] = mapped_column(String(256))
    raw: Mapped[str | None] = mapped_column(Text)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    dedup_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("dedup_hash", name="uq_txn_dedup"),)


class Dividend(Base):
    __tablename__ = "dividend"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"))
    security_id: Mapped[int | None] = mapped_column(ForeignKey("security.id"))
    ex_date: Mapped[dt.date | None] = mapped_column(Date)
    pay_date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    kind: Mapped[str] = mapped_column(String(8), default="cash")     # cash | scrip
    amount_per_unit: Mapped[Decimal | None] = mapped_column(RATE)
    units: Mapped[Decimal | None] = mapped_column(QTY)
    gross: Mapped[Decimal | None] = mapped_column(MONEY)
    withholding_tax: Mapped[Decimal | None] = mapped_column(MONEY)   # stored, no reader
    net: Mapped[Decimal | None] = mapped_column(MONEY)
    currency: Mapped[str | None] = mapped_column(String(3))
    source_file: Mapped[str | None] = mapped_column(String(256))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    dedup_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("dedup_hash", name="uq_div_dedup"),)


class DividendAnnouncement(Base):
    """An SGX-declared dividend (ex-date, rate, currency) for a currently-held security —
    the online-sourced half of the Dividends tab's `<year> expected` projection
    (portfolio.dividends.projected). Fetched by ingestion.dividend_announcements and cached
    here rather than hit per page load, matching ingestion.prices' pattern for `price`/
    `fx_rate`. Only unambiguous cash rates land here: a cash/scrip election is skipped, the
    same caution build/fetch_cpf_srs_dividends.py takes with the online SGX rate."""
    __tablename__ = "dividend_announcement"
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), primary_key=True)
    ex_date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    pay_date: Mapped[dt.date | None] = mapped_column(Date)
    amount_per_unit: Mapped[Decimal] = mapped_column(RATE)
    currency: Mapped[str] = mapped_column(String(3))
    source: Mapped[str] = mapped_column(String(16), default="sgx")
    fetched_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DividendAdjustment(Base):
    """A user-entered, per-security deduction subtracted from every matching distribution's
    per-unit rate before it counts toward trailing/forward yield (portfolio.dividends.yields) —
    for a recurring non-ordinary component (e.g. DBS's quarterly capital return) that nothing
    in the ingested data distinguishes from the ordinary rate: the statement rows and the SGX
    cache (portfolio.sgx) both store one summed `Rate:` per ex-date, so this can't be derived,
    only declared. Applies to a distribution whose ex_date (else pay_date) falls in
    [start_date, end_date] — end_date null means still in effect — so a later rate change
    doesn't retroactively rewrite history."""
    __tablename__ = "dividend_adjustment"
    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), index=True)
    amount_per_unit: Mapped[Decimal] = mapped_column(RATE)
    currency: Mapped[str] = mapped_column(String(3))
    start_date: Mapped[dt.date] = mapped_column(Date)
    end_date: Mapped[dt.date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(String(256))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class DividendFlagOverride(Base):
    """A per-payment split the user declared: `special_per_unit` is the special portion of the
    distribution's combined per-unit rate (SBS's 0.2442 = 0.0845 normal + 0.1597 special is the
    motivating case) - persisted so it survives a re-ingest and portfolio.dividends.yields()
    counts only the regular part (rate minus special_per_unit, net of any dividend_adjustment)
    toward trailing/forward DPS, listing the special part separately. `special_per_unit = 0` is
    the original "mark as regular" case (NVIDIA's 2026-10-01 rate hike, a real SEC-announced
    increase that OUTLIER_MULT would otherwise flag as possibly special) - a payment with ANY
    row here is never excluded as possibly special, see `yields()`. `source` records who declared the split
    ("user" today; reserved for an automated classifier later - a follow-up, not built here).
    Keyed the same way `_distributions()` groups a distribution: ex_date when it has one, else
    pay_date. Deleting the row clears the split entirely - the Dividends tab's split list reads
    this table, Unmark/Clear removes from it."""
    __tablename__ = "dividend_flag_override"
    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), index=True)
    ex_date: Mapped[dt.date | None] = mapped_column(Date)
    pay_date: Mapped[dt.date] = mapped_column(Date)
    special_per_unit: Mapped[Decimal] = mapped_column(RATE, nullable=False, server_default="0")
    source: Mapped[str] = mapped_column(String(16), nullable=False, server_default="user")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("security_id", "ex_date", "pay_date",
                                       name="uq_dividend_flag_override"),
                      CheckConstraint("special_per_unit >= 0",
                                      name="ck_dividend_flag_override_special_nonneg"),
                      CheckConstraint("source in ('user', 'automatic')",
                                      name="ck_dividend_flag_override_source"))


class DividendFlagOverrideComponent(Base):
    """The captain's Normal/Special label for one cached SGX component of a split payment
    (portfolio.dividends.identify_components) - so `yields()` knows exactly WHICH components the
    split's `special_per_unit` already removed, not only their sum. Keyed by the component's own
    rate and currency rather than a foreign key to `dividend_announcement_component`, whose rows
    are wholesale-replaced on every re-ingest. A split with no rows here is a typed split (the
    Dividends tab's Split…/Edit, or one recorded before this table existed) - see
    `_net_distributions`. Deleted with its split."""
    __tablename__ = "dividend_flag_override_component"
    id: Mapped[int] = mapped_column(primary_key=True)
    override_id: Mapped[int] = mapped_column(
        ForeignKey("dividend_flag_override.id", ondelete="CASCADE"), index=True)
    amount_per_unit: Mapped[Decimal] = mapped_column(RATE)
    currency: Mapped[str] = mapped_column(String(3))
    label: Mapped[str] = mapped_column(String(16))
    __table_args__ = (UniqueConstraint("override_id", "amount_per_unit", "currency",
                                       name="uq_dividend_flag_override_component"),
                      CheckConstraint("label in ('normal', 'special')",
                                      name="ck_dividend_flag_override_component_label"))


class DividendAnnouncementComponent(Base):
    """One SGX-declared line-item rate for an announced distribution (ingestion.
    dividend_announcements) - e.g. SBS Transit's 2026-04-30 ex-date carries two rows here, SGD
    0.0866 and SGD 0.3199, that `dividend_announcement.amount_per_unit` sums to 0.4065.
    `DividendAnnouncement` stays the single summed-rate-per-ex-date row the forward projection
    reads; this table exists only so the Dividends tab's split-entry UI can offer the user the
    exact cached SGX component rates to pick from instead of typing one by hand
    (portfolio.dividends.split_components). Re-ingestion replaces a given (security_id, ex_date)
    pair's rows wholesale rather than merging, so a corrected SGX announcement can't leave a
    stale component behind."""
    __tablename__ = "dividend_announcement_component"
    id: Mapped[int] = mapped_column(primary_key=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), index=True)
    ex_date: Mapped[dt.date] = mapped_column(Date, index=True)
    amount_per_unit: Mapped[Decimal] = mapped_column(RATE)
    currency: Mapped[str] = mapped_column(String(3))
    __table_args__ = (UniqueConstraint("security_id", "ex_date", "amount_per_unit", "currency",
                                       name="uq_dividend_announcement_component"),)


# ---------------- spending (cash-flow ledger) ----------------
class CashTxn(Base):
    """One bank/credit-card cash-flow line — the spending ledger (distinct from the
    securities `txn`). Outflows are spend candidates; `is_spend` is the filtered truth
    after exclusions (credit-card bill payments, brokerage/internal transfers, income).

    amount_sgd is SIGNED: negative = outflow (money leaving), positive = inflow.
    Double-counting is avoided by excluding DBS->credit-card bill payments — the card's
    own line items (HSBC/Trust statements) are the source of truth for that spend.
    """
    __tablename__ = "cash_txn"
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(8))                    # bank 'dbs', or portfolio.card_sources.CARD_SOURCES
    account_label: Mapped[str] = mapped_column(String(32))            # DBS | HSBC Live+ | Trust
    txn_date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    post_date: Mapped[dt.date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)             # cleaned, multi-line joined
    merchant: Mapped[str | None] = mapped_column(String(128))        # key used for categorization
    amount_sgd: Mapped[Decimal | None] = mapped_column(MONEY)        # signed: -outflow / +inflow
    fcy_amount: Mapped[Decimal | None] = mapped_column(MONEY)
    fcy_currency: Mapped[str | None] = mapped_column(String(3))
    direction: Mapped[str] = mapped_column(String(6))                # debit | credit
    is_spend: Mapped[bool] = mapped_column(Boolean, default=False)
    exclude_reason: Mapped[str | None] = mapped_column(String(24))   # cc_payment|brokerage_transfer|internal_transfer|income|refund|investment
    category: Mapped[str | None] = mapped_column(String(48))         # denormalized; owned by classification
    subcategory: Mapped[str | None] = mapped_column(String(48))
    # provenance (rule-based spend classification). unclassified = category IS NULL AND
    # classification_source IS NULL. classified_by_rule_id set iff source = 'rule'.
    classification_source: Mapped[str | None] = mapped_column(String(6))  # NULL | rule | manual
    classified_by_rule_id: Mapped[int | None] = mapped_column(ForeignKey("classification_rule.id"))
    classified_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    source_file: Mapped[str | None] = mapped_column(String(256))
    raw: Mapped[str | None] = mapped_column(Text)
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    dedup_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("dedup_hash", name="uq_cash_dedup"),)


# ---------------- spend classification (rule-based) ----------------
class SpendCategory(Base):
    """The fixed personal taxonomy of (category, subcategory) pairs — the single source of
    truth that drives the classify dropdown and validates rules + manual classifications.
    Seeded from portfolio.spend_categories. `cash_txn` keeps denormalized string columns
    (not FK'd here) so existing spend queries stay untouched."""
    __tablename__ = "spend_category"
    id: Mapped[int] = mapped_column(primary_key=True)
    category: Mapped[str] = mapped_column(String(48))
    subcategory: Mapped[str] = mapped_column(String(48))
    __table_args__ = (UniqueConstraint("category", "subcategory", name="uq_spend_category"),)


class ClassificationRule(Base):
    """A persistent spend-classification rule. Authored in natural language (`nl_text`),
    compiled once to deterministic ANDed predicates (`predicates` JSONB) targeting one
    `spend_category`. Highest `priority` wins a multi-match; `active` gates whether it fires
    on future imports. Applied by portfolio.classify.apply_rules."""
    __tablename__ = "classification_rule"
    id: Mapped[int] = mapped_column(primary_key=True)
    nl_text: Mapped[str] = mapped_column(Text)                        # human identity + provenance
    predicates: Mapped[dict] = mapped_column(JSON_B)                  # {"conditions": [...]}, ANDed
    category_id: Mapped[int] = mapped_column(ForeignKey("spend_category.id"))  # target pair
    priority: Mapped[int] = mapped_column(Integer, default=0)         # explicit order; highest wins
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class RecurringSpend(Base):
    """A user-defined recurring charge (subscription, rent, insurance, loan...). Matched
    against the cash_txn ledger by `merchant_match` (case-insensitive substring) to surface
    actual occurrences + timing (last seen, typical day-of-month, next due). Definitions are
    entered in-app; auto-detection suggests candidates but does NOT write rows here.
    """
    __tablename__ = "recurring_spend"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))                    # user label: "Netflix", "Rent"
    merchant_match: Mapped[str | None] = mapped_column(String(128))  # substring matched vs cash_txn.merchant
    category: Mapped[str | None] = mapped_column(String(48))
    cadence: Mapped[str] = mapped_column(String(12), default="monthly")  # weekly|monthly|quarterly|annual
    expected_amount: Mapped[Decimal | None] = mapped_column(MONEY)   # SGD, positive magnitude
    expected_day: Mapped[int | None] = mapped_column(Integer)        # day-of-month it usually lands
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RecurringDismissed(Base):
    """A detected-recurring merchant the user dismissed as a false positive. Auto-detection
    (portfolio.recurring.detect_candidates) skips any merchant listed here, so a rejected
    suggestion never resurfaces. Manual tracking is unaffected — a dismissed merchant can
    still be added by hand as a RecurringSpend.
    """
    __tablename__ = "recurring_dismissed"
    id: Mapped[int] = mapped_column(primary_key=True)
    merchant: Mapped[str] = mapped_column(String(128))               # exact detected merchant string
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    __table_args__ = (UniqueConstraint("merchant", name="uq_recurring_dismissed_merchant"),)


# ---------------- options ----------------
class OptionTrade(Base):
    """One sold-option contract line (wheel strategy: cash-secured puts + covered calls).

    P&L is realized in the contract's native currency:
        realized = (premium_open - premium_close) * contracts * multiplier - fees_open - fees_close
    premium_open  = credit received per share when sold-to-open
    premium_close = debit paid per share to buy-to-close (0 when expired worthless / assigned)
    outcome       = expired | closed | assigned  (best-effort; assignment inferred elsewhere)
    """
    __tablename__ = "option_trade"
    id: Mapped[int] = mapped_column(primary_key=True)
    account_id: Mapped[int] = mapped_column(ForeignKey("account.id"))
    security_id: Mapped[int | None] = mapped_column(ForeignKey("security.id"))  # underlying, if matched
    underlying: Mapped[str] = mapped_column(String(24))                  # raw ticker from source (BABA, PLTR)
    market: Mapped[str | None] = mapped_column(String(4))                # US | HK
    option_type: Mapped[str] = mapped_column(String(4))                  # put | call
    # Nullable with a server default, as `a1f2c3d4e5f6` created them; readers treat NULL as
    # the default (`options.py`: `t.contracts or 0`, `t.multiplier or 100`).
    contracts: Mapped[Decimal | None] = mapped_column(QTY, default=0, server_default="0")
    strike: Mapped[Decimal | None] = mapped_column(MONEY)
    multiplier: Mapped[int | None] = mapped_column(Integer, default=100, server_default="100")
    open_date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    expiry_date: Mapped[dt.date | None] = mapped_column(Date)
    close_date: Mapped[dt.date | None] = mapped_column(Date)
    premium_open: Mapped[Decimal | None] = mapped_column(MONEY)          # per share, credit
    premium_close: Mapped[Decimal | None] = mapped_column(MONEY)         # per share, debit to close
    fees_open: Mapped[Decimal | None] = mapped_column(MONEY)
    fees_close: Mapped[Decimal | None] = mapped_column(MONEY)
    realized_pl: Mapped[Decimal | None] = mapped_column(MONEY)           # native currency
    currency: Mapped[str | None] = mapped_column(String(3))              # NULL -> options.option_currency()
    outcome: Mapped[str | None] = mapped_column(String(12))              # expired | closed | assigned
    source_file: Mapped[str | None] = mapped_column(String(256))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    dedup_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("dedup_hash", name="uq_opt_dedup"),)


# ---------------- CDP cost log ----------------
class CdpCostLot(Base):
    """CDP purchase/sale price log. CDP monthly statements carry share MOVEMENTS but omit
    unit price, so the cost record lives here (was a runtime CSV: data/cdp-stocks/
    transactions.csv). Distinct from `txn`: this table supplies COST only — units come from
    the CDP `txn` rows — so the two are never double-counted (see performance.compute).

    amount is SIGNED: negative = cash out (buy), positive = proceeds (sell).
    """
    __tablename__ = "cdp_cost_lot"
    id: Mapped[int] = mapped_column(primary_key=True)
    trade_date: Mapped[dt.date | None] = mapped_column(Date, index=True)
    code: Mapped[str] = mapped_column(String(24))                     # raw CDP code
    ticker: Mapped[str] = mapped_column(String(24))                  # canonical (alias-resolved)
    stock_name: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str | None] = mapped_column(String(24))           # ipo | open market | sell | ...
    qty: Mapped[Decimal] = mapped_column(QTY, default=0)
    unit_price: Mapped[Decimal | None] = mapped_column(MONEY)
    amount: Mapped[Decimal | None] = mapped_column(MONEY)            # signed: -buy / +sell
    currency: Mapped[str | None] = mapped_column(String(3))
    market: Mapped[str | None] = mapped_column(String(4))
    source_file: Mapped[str | None] = mapped_column(String(256))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("import_batch.id"))
    dedup_hash: Mapped[str] = mapped_column(String(64))
    __table_args__ = (UniqueConstraint("dedup_hash", name="uq_cdp_cost_dedup"),)


# ---------------- valuation ----------------
class Price(Base):
    __tablename__ = "price"
    security_id: Mapped[int] = mapped_column(ForeignKey("security.id"), primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    close: Mapped[Decimal] = mapped_column(MONEY)
    currency: Mapped[str | None] = mapped_column(String(3))
    source: Mapped[str | None] = mapped_column(String(32))


class FxRate(Base):
    __tablename__ = "fx_rate"
    date: Mapped[dt.date] = mapped_column(Date, primary_key=True)
    currency: Mapped[str] = mapped_column(String(3), primary_key=True)
    rate_to_sgd: Mapped[Decimal] = mapped_column(RATE)


# ---------------- net worth ----------------
class NwItem(Base):
    """Fixed catalogue of manual asset/liability line items. Tags drive the metrics.
    The live investment portfolio is NOT a row here — it enters via the snapshot's
    frozen portfolio_value_sgd."""
    __tablename__ = "nw_item"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)        # posb, tiger_hkd, cpf_oa, hdb, home_loan
    label: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(9))                      # asset | liability
    currency_default: Mapped[str] = mapped_column(String(3), default="SGD")
    is_liquid: Mapped[bool] = mapped_column(Boolean, default=False)
    is_housing: Mapped[bool] = mapped_column(Boolean, default=False)
    is_cpf: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    __table_args__ = (CheckConstraint("kind in ('asset','liability')", name="ck_nw_item_kind"),)


class NwSnapshot(Base):
    """One dated net-worth snapshot. Live portfolio value frozen at capture so history
    stays stable when prices move."""
    __tablename__ = "nw_snapshot"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, index=True)     # unique via uq_nw_snapshot_date
    note: Mapped[str | None] = mapped_column(String(256))
    portfolio_value_sgd: Mapped[Decimal] = mapped_column(MONEY, default=0)
    # The frozen portfolio's funding-bucket split, stamped at capture beside the total. NULL for
    # every snapshot taken before the columns existed and never backfilled — a bucket split can
    # only be recorded live, so inventing one for an old snapshot would be fabricated history.
    portfolio_cash_sgd: Mapped[Decimal | None] = mapped_column(MONEY)
    portfolio_cpf_sgd: Mapped[Decimal | None] = mapped_column(MONEY)
    portfolio_srs_sgd: Mapped[Decimal | None] = mapped_column(MONEY)
    created_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), server_default=func.now())

    values: Mapped[list[NwValue]] = relationship(back_populates="snapshot", cascade="all, delete-orphan")
    # A named constraint beside a plain index, as `b2c3d4e5f6a7` created them — not
    # `unique=True, index=True`, which builds one unique index and no constraint.
    __table_args__ = (UniqueConstraint("date", name="uq_nw_snapshot_date"),)


class NwValue(Base):
    """Per-snapshot value of one catalogue item. fx + sgd value frozen at capture."""
    __tablename__ = "nw_value"
    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_id: Mapped[int] = mapped_column(ForeignKey("nw_snapshot.id", ondelete="CASCADE"))
    item_id: Mapped[int] = mapped_column(ForeignKey("nw_item.id"))
    native_value: Mapped[Decimal] = mapped_column(MONEY, default=0)
    currency: Mapped[str] = mapped_column(String(3), default="SGD")
    rate_to_sgd: Mapped[Decimal] = mapped_column(RATE, default=1)
    value_sgd: Mapped[Decimal] = mapped_column(MONEY, default=0)
    # What the write path knew about where this figure came from: statement | carried |
    # default_zero, or NULL when the caller asserted nothing (the form and the API always do).
    # See portfolio.networth.VALUE_SOURCES. Nullable and never backfilled.
    source: Mapped[str | None] = mapped_column(String(12))

    snapshot: Mapped[NwSnapshot] = relationship(back_populates="values")
    item: Mapped[NwItem] = relationship()
    __table_args__ = (UniqueConstraint("snapshot_id", "item_id", name="uq_nw_value"),)
