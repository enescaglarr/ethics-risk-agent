from ethics_agent.engine import analyze, extract_amount


def test_amount_parsing():
    assert extract_amount("received a gift card worth ₺10931") == 10931
    assert extract_amount("2.500 tl değerinde şarap seti") == 2500
    assert extract_amount("12,500 TL") == 12500
    assert extract_amount("5 bin tl hediye") == 5000
    assert extract_amount("met on the 3rd floor") is None


def test_neutral():
    a = analyze("bugün hava nasıl")
    assert a.category == "Neutral" and a.risk_level == "Neutral"
    a = analyze("Wished happy new year to vendors via email.")
    assert a.category == "Neutral"


def test_low_gift():
    a = analyze("Received flowers after completing a contract.")
    assert a.category == "Gift" and a.risk_level == "Low"


def test_medium_gift_flag():
    a = analyze("Tedarikçiden 5.000 TL değerinde bir saat aldım.")
    assert a.category == "Gift" and a.risk_level == "Medium"
    assert any("3.000 TL" in f for f in a.flags)


def test_cash_equivalent_is_high():
    a = analyze("Tedarikçiden 500 TL değerinde hediye çeki aldım.")
    assert a.risk_level == "High" and any("Nakit benzeri" in f for f in a.flags)


def test_post_project_thank_you_is_low():
    a = analyze("Proje tamamlandıktan sonra tedarikçiden teşekkür amaçlı bir kutu çikolata aldım.")
    assert a.risk_level == "Low"


def test_friend_at_competitor_capped_medium():
    a = analyze("Eski üniversite arkadaşım rakip firmada çalışıyor, ara sıra kahve içiyoruz.")
    assert a.category == "Conflict" and a.risk_level == "Medium"


def test_declined_offer_flag():
    a = analyze("Hiçbir şey almadım ama tedarikçi ısrarla tatil teklif ediyor, reddettim.")
    assert a.risk_level == "Medium" and any("reddedilmiş" in f for f in a.flags)


def test_repeated_months_frequency():
    a = analyze("Tedarikçi yılbaşında 1.500 TL'lik hediye gönderdi; aynı firma mart ve haziranda da benzer hediyeler göndermişti.")
    assert any(f.criterion == "D" for f in a.findings)


def test_red_flag_amount():
    a = analyze("Received a gift valued at ₺21737 from supplier.")
    assert a.risk_level == "Red Flag"


def test_conflict_first_degree():
    a = analyze("Eşim ihaleye giren tedarikçi firmada müdür.")
    assert a.category == "Conflict" and a.risk_level == "Red Flag"
    assert any("1. derece" in f for f in a.flags)


def test_conflict_cousin():
    a = analyze("Kuzenim şirkete tedarikçi oldu.")
    assert a.category == "Conflict" and a.risk_level == "Medium"


def test_conflict_friend_low():
    a = analyze("My close friend works for one of our vendors.")
    assert a.category == "Conflict" and a.risk_level == "Medium"  # vendor = Medium source
