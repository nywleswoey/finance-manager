"""Seed reference data: accounts, securities, security_alias, corporate_action.

Sources:
  build/ledger.csv  -> canonical ticker -> market (authoritative market mapping)
  option legs       -> market for option underlyings never traded as stock
  symbols.csv       -> aliases (names + variant codes) per canonical
  curated below     -> display names, asset types, corporate actions (renames/splits)
Idempotent: upserts by natural key, safe to re-run.

Each security field takes the first source that has it (see main()):
  market     ledger -> option legs -> fallback_market (MARKET, then ticker shape)
  name       NAME -> symbols.csv's shortest clean name -> ledger raw name -> the ticker
  asset_type ASSET_TYPE -> "reit" if in REITS -> "stock"
"""
import csv
import os
import re
from collections import Counter, defaultdict

from sqlalchemy import func, select

from build._ledgercommon import MARKET_CCY, market_of
from build.parse_options import flex_option_legs
from portfolio.db import SessionLocal
from portfolio.models import Account, CorporateAction, Security, SecurityAlias

ROOT = os.path.dirname(os.path.dirname(__file__))

ACCOUNTS = [
    ("Tiger Prime", "Tiger Brokers", "cash"),
    ("Tiger Cash Boost", "Tiger Brokers", "cash"),
    ("Moomoo", "Moomoo Financial SG", "cash"),
    ("FSM", "iFast / FSMOne", "cash"),
    ("CDP", "SGX CDP", "cash"),
    ("CPF", "CPF Investment Scheme", "cpf"),
    ("SRS", "SRS", "srs"),
    # Cash-funded Endowus holdings. Not a broker account: CPF and SRS already have scheme
    # accounts, and this one exists so a USD-cash fund is not folded into CDP or Tiger.
    ("Endowus", "Endowus", "cash"),
]

# curated display names + asset types (rest inferred)
# AMZN's only ledger rows are gifted-stock-in transfers, so names_from_ledger() had nothing
# real to derive a name from -- curated here rather than left to the transfer-only heuristic
# (`make seed` backfills the already-seeded row).
# 00010 through RIVN were named only by the Vickers and Tiger-archive ledger rows.
# make seed rewrites security.name on every run. Without these, eight fall back to
# the bare code, and 01523, AMD and RIVN take a different name from a remaining row.
# They are display pins only. The alias loop below must not insert them: the
# database does not have those alias rows today, and the daily seed must not add any.
DISPLAY_ONLY = {
    "00010", "00101", "00468", "01038", "01523", "01883",
    "AMD", "BIDU", "HUYA", "PLTR", "RIVN",
}
NAME = {
    "SET": "Stoneweg European Reit", "5E2": "Seatrium", "S51": "Seatrium (old S51)",
    "0P0001OOJG": "Amundi Prime USA Fund", "AMZN": "Amazon.com, Inc.",
    "LU2420245917": "Amundi Index MSCI World Fund",
    "LU1823568750": "Fidelity Global Technology Fund",
    "XNAS": "Xtrackers NASDAQ 100 UCITS ETF",
    "00010": "Hang Lung Group", "00101": "Hang Lung Properties",
    "00468": "Greatview Aseptic Packaging", "01038": "Cheung Kong Infrastructure",
    "01523": "Plover Bay Tech", "01883": "CITIC Telecom",
    "AMD": "AMD", "BIDU": "Baidu", "HUYA": "Huya Inc",
    "PLTR": "Palantir", "RIVN": "Rivian",
}
ASSET_TYPE = {"0P0001OOJG": "fund", "0P00006FYT": "fund",
              "LU2420245917": "fund", "LU1823568750": "fund", "XNAS": "fund"}
# XNAS is a London UCITS ETF quoted in USD. MARKET_CCY has no LN, and a letters-only
# ticker would otherwise be called US and priced as a US stock.
CURRENCY = {"XNAS": "USD"}
# symbols.csv codes whose shape lies: all-digit, so fallback_market would call them HK. Consulted
# only when neither the ledger nor an option leg has the ticker.
MARKET = {"558": "SG", "3255": "MY"}
# CWBU is not a canonical ticker: `_ledgercommon.canon` rewrites it to SET, and
# symbols.csv records it as an alias of SET. Membership is tested against canonicals.
REITS = {"O5RU", "C38U", "UD1U", "N2IU", "CRPU", "SET", "BTOU", "S7OU", "P40U",
         "SV3U", "ADQU", "HMN", "9CI", "CMOU", "LIW", "H78", "CJLU"}

# ticker code changes / restructures
CORP_ACTIONS = [
    ("rename", "CWBU", "SET", None, None, "Cromwell European REIT -> Stoneweg European REIT (SGX counter changed)"),
    ("consolidation", "S51", "5E2", 1, 20, "Sembcorp Marine -> Seatrium 20:1 share consolidation"),
    ("split", "C31", "9CI", None, None, "CapitaLand restructuring 2021 -> CapitaLand Investment (9CI)"),
    ("distribution", "C31", "C38U", None, None, "CapitaLand restructuring 2021 -> CICT (C38U) in-specie distribution"),
    ("switch", "0P00006FYT", "0P0001OOJG", None, None, "CPF fund switch Apr-2023: LionGlobal Infinity US500 -> Amundi Prime USA (proceeds reinvested; cost carries)"),
]


def is_security(t):
    return bool(t) and " " not in t and len(t) <= 24 and "CALL" not in t and "PUT" not in t

def markets_from_ledger():
    m = {}
    p = os.path.join(ROOT, "build", "ledger.csv")
    for r in csv.DictReader(open(p)):
        if r["asset_type"] in ("stock", "fund") and is_security(r["ticker"]) and r["market"]:
            m[r["ticker"]] = r["market"]
    return m


def markets_from_options():
    """Underlying -> market for every Tiger flex option underlying.

    Option underlyings that were never traded as stock (e.g. MSCI, GOOG, TLT, LNK) otherwise
    get no Security row, so their option_trade rows carry NULL security_id and drop out of any
    security-joined view. Seed them here so load_options can resolve security_id."""
    m = {}
    for lg in flex_option_legs():
        u = lg["underlying"]
        if u and is_security(u):
            m.setdefault(u, lg["market"] or "US")
    return m


def names_from_ledger():
    """derive HK/US display names from raw broker symbols (e.g. 'LINK REIT (00823)').

    A row's `raw` field is meant to carry the instrument's display name, but a source that
    has no real name for a transfer/gift row (nothing traded, so nothing to name) sometimes
    leaves the row's own action description there instead (e.g. 'Gifted Stock In'). Promoting
    that to a security's name is wrong for any ticker whose only ledger rows are transfers or
    gifts, so a
    candidate that just restates its row's action is never counted as a name.
    """
    seen = defaultdict(Counter)
    for r in csv.DictReader(open(os.path.join(ROOT, "build", "ledger.csv"))):
        if r["asset_type"] not in ("stock", "fund") or not is_security(r["ticker"]):
            continue
        raw = (r["raw"] or "").strip()
        m = re.match(r"(.+?)\s*\(([^)]+)\)\s*$", raw)
        nm = m.group(1) if (m and re.search(r"[A-Za-z]", m.group(1))) else raw
        nm = re.sub(r"\s+(HKD|USD|SGD|CNH)\s*$", "", nm).strip(" ,.")
        action = (r["action"] or "").strip().lower()
        if action and nm.strip().lower() == action:
            continue
        if re.search(r"[A-Za-z]", nm) and not re.fullmatch(r"\d{4}-\d\d", nm):
            seen[r["ticker"]][nm] += 1
    return {t: c.most_common(1)[0][0] for t, c in seen.items()}


def load_symbols():
    """canonical -> (set(aliases), shortest clean name)."""
    out = {}
    p = os.path.join(ROOT, "symbols.csv")
    for r in csv.DictReader(open(p)):
        c = r["canonical"]
        aliases = {a.strip() for a in r["names"].split(";") if a.strip() and "(label" not in a}
        aliases.add(r["alias_code"])
        d = out.setdefault(c, {"aliases": set(), "name": None})
        d["aliases"] |= aliases
        # a real name has a space or a lowercase letter (exclude bare codes like '1J5','O5RU')
        clean = [a for a in aliases if "Dividend" not in a and "NRO" not in a and "Lieu" not in a
                 and (" " in a or any(ch.islower() for ch in a))]
        if clean:
            cand = min(clean, key=len)
            if not d["name"] or len(cand) < len(d["name"]):
                d["name"] = cand
    return out


def fallback_market(c, syms):
    """Market for a ticker neither the ledger nor an option leg has seen.
    symbols.csv lists SGX/HK counters (plus the exceptions in MARKET), so its codes never fall
    to market_of's letters-are-US shape rule."""
    if c in MARKET:
        return MARKET[c]
    if c in syms:
        return "HK" if c.isdigit() else "SG"
    return market_of(c)


def upsert(session, model, by, **vals):
    obj = session.scalar(select(model).filter_by(**by))
    if obj:
        for k, v in vals.items():
            setattr(obj, k, v)
    else:
        obj = model(**by, **vals)
        session.add(obj)
    return obj


def main():
    s = SessionLocal()
    for name, broker, bucket in ACCOUNTS:
        upsert(s, Account, {"name": name}, broker=broker, funding_bucket=bucket, base_currency="SGD")

    mkt = markets_from_ledger()
    opt_mkt = markets_from_options()
    syms = load_symbols()
    raw_names = names_from_ledger()
    canon = set(syms) | set(mkt) | set(NAME) | set(opt_mkt)
    canon = {c for c in canon if is_security(c) and not c.startswith("SGXZ")}  # skip options + T-bills

    for c in sorted(canon):
        market = mkt.get(c) or opt_mkt.get(c) or fallback_market(c, syms)
        name = NAME.get(c) or (syms.get(c, {}).get("name")) or raw_names.get(c) or c
        atype = ASSET_TYPE.get(c) or ("reit" if c in REITS else "stock")
        sec = upsert(s, Security, {"canonical_ticker": c},
                     name=name, market=market, asset_type=atype,
                     currency=CURRENCY.get(c) or MARKET_CCY.get(market))
        s.flush()
        aliases = syms.get(c, {}).get("aliases", set()) | {c}
        if c not in DISPLAY_ONLY:
            aliases.add(NAME.get(c, ""))
        for a in {a for a in aliases if a}:
            if not s.scalar(select(SecurityAlias).filter_by(alias=a)):
                s.add(SecurityAlias(security_id=sec.id, alias=a, source="seed"))

    by_ticker = {x.canonical_ticker: x for x in s.scalars(select(Security))}
    for typ, frm, to, rn, rd, note in CORP_ACTIONS:
        sec = by_ticker.get(to) or by_ticker.get(frm)
        if not s.scalar(select(CorporateAction).filter_by(from_ticker=frm, to_ticker=to)):
            s.add(CorporateAction(security_id=sec.id if sec else None, type=typ,
                                  from_ticker=frm, to_ticker=to, ratio_num=rn, ratio_den=rd, notes=note))

    s.commit()
    for label, model in (("accounts", Account), ("securities", Security),
                         ("aliases", SecurityAlias), ("corporate_actions", CorporateAction)):
        print(f"{label}: {s.scalar(select(func.count()).select_from(model))}")
    s.close()


if __name__ == "__main__":
    main()
