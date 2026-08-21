"""
Deterministic rule engine for ethics declarations.

Implements the A–H criteria from `Risk Kriterleri.xlsx` / `risk_rules.jsonl`
on free text (Turkish or English) with no LLM dependency. Every decision is
traceable to a criterion + matched phrase, which is what makes the output
auditable.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

LEVELS = ["Neutral", "Low", "Medium", "High", "Red Flag"]
_RANK = {l: i for i, l in enumerate(LEVELS)}

GIFT_LIMIT_LOW = 3_000     # ≤ Low
GIFT_LIMIT_HIGH = 10_000   # > High / Red Flag


@dataclass
class Finding:
    criterion: str      # "A", "B", ... "H"
    title: str
    level: str
    evidence: str       # matched phrase
    reason: str         # human-readable (TR)


@dataclass
class Analysis:
    category: str                       # Gift | Conflict | Neutral
    risk_level: str                     # Red Flag | High | Medium | Low | Neutral
    findings: list[Finding] = field(default_factory=list)
    flags: list[str] = field(default_factory=list)
    amount: int | None = None
    summary: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


# --------------------------------------------------------------------------
# Lexicons (lowercase, matched as substrings; order matters — strongest first)
# --------------------------------------------------------------------------

GIFT_WORDS = [
    "hediye", "armağan", "ikram", "gift", "present", "voucher", "gift card",
    "hediye çeki", "card", "kart", "saat", "watch", "kalem", "pen", "çiçek", "flowers",
    "yemek", "akşam yemeği", "dinner", "lunch", "otel", "hotel", "konaklama",
    "accommodation", "bilet", "ticket", "davet", "invitation", "çikolata",
    "chocolate", "şarap", "wine", "seyahat", "trip", "travel", "tatil",
    "holiday", "paket", "package", "benefit", "sponsor",
]

# Relationship degree → (level, label)
RELATION_WORDS = {
    "High": [
        "eşim", "karım", "kocam", "spouse", "wife", "husband", "babam", "annem",
        "father", "mother", "oğlum", "kızım", "my son", "my daughter",
        "kardeşim", "abim", "ablam", "brother", "sister", "sibling",
    ],
    "Medium": [
        "kuzenim", "cousin", "amcam", "dayım", "halam", "teyzem", "uncle", "aunt",
        "yeğenim", "nephew", "niece", "akrabam", "relative", "kayınpeder",
        "kayınvalide", "in-law", "eniştem", "yengem",
    ],
    "Low": [
        "arkadaşım", "yakın arkadaşım", "dostum", "friend", "tanıdığım",
        "acquaintance", "eski iş arkadaşım", "former colleague", "used to work with",
        "üniversiteden", "from university", "komşum", "neighbor",
        "meet socially", "sosyal olarak görüşüyorum", "socially", "sosyalleşiyoruz",
    ],
}

THIRD_PARTY_WORDS = {
    "High": ["müşteri", "client", "customer", "kamu", "devlet", "government",
             "public official", "belediye", "bakanlık", "ortak firma", "partner firm",
             "business partner", "iş ortağı", "rakip", "competitor"],
    "Medium": ["tedarikçi", "supplier", "vendor", "taşeron", "subcontractor",
               "contractor", "distribütör", "distributor", "bayi", "dealer",
               "danışman", "consultant", "third party", "üçüncü taraf"],
    "Low": ["iş arkadaşım", "çalışma arkadaşım", "colleague", "coworker",
            "departman", "ekibim", "my team", "internal"],
}

TIMING_WORDS = {
    "High": ["ihale", "tender", "bidding", "bid", "before contract", "sözleşme öncesi",
             "müzakere", "negotiation", "değerlendirme sürecinde", "during evaluation",
             "teklif değerlendirme", "teklif verme", "teklif sürecinde", "teklif aşamasında", "proposal stage", "karar öncesi", "before the decision",
             "onay öncesi", "before approval", "seçim sürecinde", "selection process"],
    "Medium": ["proje sürecinde", "during project", "during the project",
               "devam eden", "ongoing", "active project", "aktif proje",
               "çalışırken", "while working"],
    "Low": ["proje sonrası", "after completion", "after the project", "completed",
            "tamamlandıktan sonra", "bittikten sonra", "after delivery",
            "teslimattan sonra", "closure", "after signing"],
}

FREQUENCY_WORDS = {
    "High": ["sürekli", "her ay", "monthly", "düzenli", "regularly", "repeated",
             "repeatedly", "tekrar tekrar", "her hafta", "weekly", "sık sık", "frequently"],
    "Medium": ["birkaç kez", "a few times", "ikinci kez", "second time", "twice",
               "iki kez", "üç kez", "three times", "yılda", "yearly", "annual",
               "benzer hediyeler", "similar gifts", "daha önce de", "yine", "tekrar", "again",
               "also sent", "önceki", "previously", "bir kez daha", "once more"],
    "Low": ["ilk kez", "first time", "bir kez", "once", "one-time", "tek seferlik"],
}

INTENT_WORDS = {
    "High": ["karşılığında", "in return", "in exchange", "favor", "iyilik",
             "kolaylık", "kişisel çıkar", "personal gain", "komisyon aldım", "komisyon karşılığı", "commission for",
             "kickback", "rüşvet", "bribe", "avantaj sağlamak", "to influence",
             "etkilemek", "öncelik", "priority treatment", "expecting"],
    "Medium": ["jest", "gesture", "nezaket", "courtesy", "ilişkiyi güçlendirmek",
               "strengthen the relationship", "networking"],
    "Low": ["teşekkür", "thank you", "thanks", "appreciation", "sembolik", "symbolic",
            "kutlama", "celebration", "bayram", "yeni yıl", "new year", "happy new year",
            "logo", "promosyon", "promotional", "merchandise"],
}

BUSINESS_LINK_WORDS = {
    "High": ["satın alma sürecini", "satınalma sürecini", "i run procurement", "i manage procurement",
             "purchasing decisions", "onaylıyorum", "i approve", "my approval", "onay yetkisi",
             "karar verici", "decision maker", "sözleşmeyi ben", "i sign", "değerlendiriyorum",
             "i evaluate", "i am evaluating", "seçimi ben", "i select", "ihale komisyonu",
             "tender committee", "komisyonundayım", "on the committee",
             "my responsibility", "sorumluluğumda", "yönetiyorum", "i manage",
             "benim departman", "my department works with"],
    "Medium": ["dolaylı", "indirect", "ara sıra çalışıyoruz", "occasionally work",
               "collaborate", "iş birliği", "işbirliği", "projede birlikte", "same project"],
    "Low": ["farklı departman", "different department", "ilgim yok", "not involved",
            "no involvement", "bağımsız", "independent", "no influence",
            "etkim yok", "unrelated function"],
}

FINANCIAL_WORDS = {
    "High": ["hisse", "shares", "owns shares", "ortağı", "ortak", "co-owner", "partner in",
             "sahibi", "owner", "owns", "kurucusu", "founder", "yatırım yaptım",
             "i invested", "kâr payı", "dividend", "maaş alıyor", "on the payroll"],
    "Medium": ["danışmanlık", "consultant", "consulting", "freelance", "part-time",
               "yan iş", "side job", "dolaylı yatırım", "indirect investment",
               "fon", "fund", "borç", "loan"],
    "Low": ["finansal bağ yok", "no financial", "no stake", "no financial link"],
}

CASH_EQUIVALENT = ["hediye çeki", "gift card", "voucher", "nakit", "cash", "ön ödemeli", "prepaid",
                   "kripto", "crypto", "para", "money transfer", "havale"]
DECLINED = ["reddettim", "kabul etmedim", "geri çevirdim", "iade ettim", "declined", "refused",
            "did not accept", "turned down", "returned it", "henüz kabul etmedim"]
MONTHS = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim",
          "kasım", "aralık", "january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]

CONFLICT_CONTEXT = ["çalışıyor", "works at", "works for", "joined", "işe girdi", "employed",
                    "manager at", "müdür", "director", "yönetici", "employee of",
                    "started working", "is a consultant", "is the owner", "sahibi"]

# Things that look like a relation word but aren't (avoid "brother" in "brotherhood" etc.)
_AMOUNT_RE = re.compile(
    r"(?:₺|tl|try|\$|usd|€|eur)?\s*(\d{1,3}(?:[.,]\d{3})+|\d+)(?:[.,]\d{1,2})?\s*(?:₺|tl|try|lira|\$|usd|€|eur|bin|k)?",
    re.IGNORECASE,
)
_CURRENCY_HINT = re.compile(r"₺|tl\b|try\b|lira|\$|usd|€|eur|\bbin\b|\d+k\b", re.IGNORECASE)


def _norm(text: str) -> str:
    return " " + re.sub(r"\s+", " ", text.lower().replace("i̇", "i")).strip() + " "


def _has(text: str, phrase: str) -> bool:
    """Substring match anchored at a word start (Turkish suffixes are allowed after)."""
    return re.search(r"(?<!\w)" + re.escape(phrase), text) is not None


def _first_match(text: str, table: dict[str, list[str]]) -> tuple[str, str] | None:
    """Return (level, phrase) for the strongest level that matches."""
    for level in ("High", "Medium", "Low"):
        for phrase in table[level]:
            if _has(text, phrase):
                return level, phrase
    return None


def extract_amount(text: str) -> int | None:
    """Extract a monetary amount in TL. Handles '5.000 TL', '₺10931', '12,500', '5 bin', '10k'."""
    best = None
    for m in _AMOUNT_RE.finditer(text):
        span = text[max(0, m.start() - 2): m.end() + 6]
        if not _CURRENCY_HINT.search(span):
            continue
        raw = m.group(1).replace(".", "").replace(",", "")
        try:
            val = int(raw)
        except ValueError:
            continue
        tail = text[m.end(1): m.end(1) + 5].lower()
        if "bin" in tail or tail.strip().startswith("k"):
            val *= 1000
        best = max(best or 0, val)
    return best


def _max_level(levels: list[str]) -> str:
    return max(levels, key=lambda l: _RANK[l]) if levels else "Neutral"


# --------------------------------------------------------------------------
# Main entry
# --------------------------------------------------------------------------

def analyze(text: str) -> Analysis:
    t = _norm(text)
    findings: list[Finding] = []
    flags: list[str] = []

    amount = extract_amount(t)
    gift_hit = next((w for w in GIFT_WORDS if _has(t, w)), None)
    relation = _first_match(t, RELATION_WORDS)
    third = _first_match(t, THIRD_PARTY_WORDS)
    timing = _first_match(t, TIMING_WORDS)
    freq = _first_match(t, FREQUENCY_WORDS)
    intent = _first_match(t, INTENT_WORDS)
    biz = _first_match(t, BUSINESS_LINK_WORDS)
    fin = _first_match(t, FINANCIAL_WORDS)
    conflict_ctx = any(_has(t, w) for w in CONFLICT_CONTEXT)

    # ---- Category ---------------------------------------------------------
    is_gift = bool(gift_hit) or (amount is not None and third is not None)
    is_conflict = bool(relation and (third or conflict_ctx)) or bool(fin and fin[0] != "Low") \
        or bool(relation and biz)
    # a relation to a third party that is only "friend" with no gift/business link is still conflict-ish
    if relation and third and not is_gift:
        is_conflict = True

    if is_conflict and not is_gift:
        category = "Conflict"
    elif is_gift:
        category = "Gift"
    elif third and (relation or biz or fin):
        category = "Conflict"
    else:
        category = "Neutral"

    # Symbolic / courtesy-only messages stay Neutral even if a third party is mentioned
    if category == "Gift" and intent and intent[0] == "Low" and amount is None \
            and gift_hit in (None, "logo", "promosyon", "promotional", "merchandise"):
        category = "Neutral"

    if category == "Neutral":
        return Analysis(
            category="Neutral", risk_level="Neutral", findings=[], flags=[],
            amount=amount, summary="Beyan etik bir senaryo (hediye / çıkar çatışması) içermiyor.",
        )

    # ---- Criteria -----------------------------------------------------------
    if category == "Gift":
        if amount is not None:
            lvl = "Low" if amount <= GIFT_LIMIT_LOW else "Medium" if amount <= GIFT_LIMIT_HIGH else "High"
            findings.append(Finding("A", "Hediyenin Değeri", lvl, f"{amount:,} TL".replace(",", "."),
                                    f"Hediye değeri {amount:,} TL → {'limit içinde' if lvl=='Low' else 'orta bant' if lvl=='Medium' else 'üst limiti aşıyor'} (0–3.000 Low, 3.001–10.000 Medium, >10.000 High)".replace(",", ".")))
            if amount > GIFT_LIMIT_HIGH:
                flags.append(f"Hediye değeri ({amount:,} TL) 10.000 TL üst limitini aşıyor".replace(",", "."))
            elif amount > GIFT_LIMIT_LOW:
                flags.append(f"Hediye değeri ({amount:,} TL) 3.000 TL bildirim limitini aşıyor".replace(",", "."))
        elif gift_hit in ("saat", "watch", "seyahat", "trip", "travel", "tatil", "holiday", "otel", "hotel", "konaklama", "accommodation"):
            findings.append(Finding("A", "Hediyenin Değeri", "Medium", gift_hit,
                                    "Tutar belirtilmemiş; hediye türü tipik olarak yüksek değerli (ölçüt: A)"))
        else:
            findings.append(Finding("A", "Hediyenin Değeri", "Low", gift_hit or "-",
                                    "Tutar belirtilmemiş; hediye türü düşük değerli görünüyor (ölçüt: A)"))

    cash = next((w for w in CASH_EQUIVALENT if _has(t, w)), None)
    if category == "Gift" and cash:
        findings.append(Finding("A", "Nakit Benzeri", "High", cash,
                                "Nakit / hediye çeki / ön ödemeli kart tutarından bağımsız kabul edilemez (GP-7)"))
        flags.append(f"Nakit benzeri hediye: '{cash}' — tutarından bağımsız kabul edilemez")

    if freq is None and sum(1 for m in MONTHS if _has(t, m)) >= 2:
        freq = ("Medium", "birden fazla ay")

    if third:
        lvl, phrase = third
        findings.append(Finding("B", "Hediyenin Kaynağı / Üçüncü Taraf", lvl, phrase,
                                {"High": "Müşteri / kamu / iş ortağı kaynaklı — yüksek etki riski",
                                 "Medium": "Tedarikçi / taşeron kaynaklı — orta etki riski",
                                 "Low": "Şirket içi kaynak — düşük risk"}[lvl]))

    if timing:
        lvl, phrase = timing
        findings.append(Finding("C", "Zamanlama", lvl, phrase,
                                {"High": "İhale / müzakere / karar öncesi — kritik zamanlama",
                                 "Medium": "Aktif proje sürecinde",
                                 "Low": "Proje / teslimat sonrası"}[lvl]))
        if lvl == "High":
            flags.append(f"Şüpheli zamanlama: '{phrase}' (ihale/karar süreciyle çakışıyor)")

    if freq:
        lvl, phrase = freq
        findings.append(Finding("D", "Sıklık", lvl, phrase,
                                {"High": "Tekrarlayan / sürekli etkileşim", "Medium": "Birden fazla kez",
                                 "Low": "Tek seferlik"}[lvl]))

    if intent:
        lvl, phrase = intent
        findings.append(Finding("E", "Bağlam / Niyet", lvl, phrase,
                                {"High": "Karşılık / kişisel çıkar ifadesi", "Medium": "Profesyonel jest",
                                 "Low": "Teşekkür / sembolik"}[lvl]))
        if lvl == "High":
            flags.append(f"Kişisel çıkar / karşılık ifadesi: '{phrase}'")

    if relation:
        lvl, phrase = relation
        findings.append(Finding("F", "İlişki Türü", lvl, phrase,
                                {"High": "1. derece yakın aile (eş / ebeveyn / kardeş / çocuk)",
                                 "Medium": "Uzak akraba", "Low": "Arkadaş / tanıdık"}[lvl]))
        if lvl == "High":
            flags.append(f"1. derece akrabalık: '{phrase}'")

    if biz:
        lvl, phrase = biz
        findings.append(Finding("G", "İş Süreciyle Bağlantı", lvl, phrase,
                                {"High": "Doğrudan satın alma / onay / değerlendirme yetkisi",
                                 "Medium": "Dolaylı iş ilişkisi", "Low": "Bağımsız fonksiyon"}[lvl]))
        if lvl == "High":
            flags.append(f"Doğrudan karar yetkisi: '{phrase}'")

    if fin:
        lvl, phrase = fin
        findings.append(Finding("H", "Finansal / Sahiplik Bağı", lvl, phrase,
                                {"High": "Ortaklık / hisse / doğrudan kazanç",
                                 "Medium": "Dolaylı yatırım / danışmanlık", "Low": "Finansal bağ yok"}[lvl]))
        if lvl == "High":
            flags.append(f"Finansal / sahiplik bağı: '{phrase}'")

    # ---- Aggregate --------------------------------------------------------
    levels = [f.level for f in findings]
    risk = _max_level(levels) if levels else "Low"
    highs = sum(1 for l in levels if l == "High")

    # Red Flag: two independent High criteria, or a single High in the "severe" set
    severe = {"F", "G", "H"}
    severe_high = any(f.level == "High" and f.criterion in severe for f in findings)
    amount_red = amount is not None and amount > GIFT_LIMIT_HIGH
    if highs >= 2 or severe_high or amount_red:
        risk = "Red Flag"
    elif risk == "Neutral":
        risk = "Low"

    # De-escalation: a post-project / thank-you gift whose only non-Low criterion is the
    # source (B) is a symbolic gesture, not a Medium risk.
    if risk == "Medium" and all(f.level == "Low" for f in findings if f.criterion != "B") \
            and any(f.criterion in ("C", "E") and f.level == "Low" for f in findings):
        risk = "Low"

    # Cap: a friend/acquaintance-level relationship with no decision authority or financial
    # link is at most Medium, whatever the counterparty is.
    if category == "Conflict" and relation and relation[0] == "Low" \
            and not any(f.criterion in ("G", "H") and f.level == "High" for f in findings) \
            and _RANK[risk] > _RANK["Medium"]:
        risk = "Medium"

    declined = next((w for w in DECLINED if _has(t, w)), None)
    if declined and category == "Gift":
        flags.append(f"Teklif reddedilmiş ('{declined}') — beyan yine de gerekli, risk teklif üzerinden değerlendirildi")

    summary = _summary(category, risk, findings, flags)
    return Analysis(category=category, risk_level=risk, findings=findings,
                    flags=flags, amount=amount, summary=summary)


def _summary(category: str, risk: str, findings: list[Finding], flags: list[str]) -> str:
    cat_tr = {"Gift": "Hediye", "Conflict": "Çıkar çatışması"}[category]
    top = sorted(findings, key=lambda f: -_RANK[f.level])[:2]
    drivers = "; ".join(f"{f.title}: {f.reason}" for f in top) or "belirgin risk unsuru yok"
    s = f"{cat_tr} beyanı, risk seviyesi {risk}. Belirleyici unsurlar — {drivers}."
    if flags:
        s += f" {len(flags)} adet bayrak tespit edildi."
    return s
