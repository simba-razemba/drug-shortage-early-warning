from src.clean import norm_text, coarse_form, ndc11, unii_key, drug_group, moiety_name, drug_group_name, clean_company


def test_norm_text_expands_abbreviations():
    assert norm_text("Remifentanil HCl") == "remifentanil hydrochloride"
    assert norm_text("Naloxone HCl*") == "naloxone hydrochloride"


def test_coarse_form_groups_injectables():
    assert coarse_form("INJECTION, SOLUTION") == "injection"
    assert coarse_form("INJECTION, POWDER, LYOPHILIZED, FOR SOLUTION") == "injection"
    assert coarse_form("TABLET, FILM COATED") == "tablet"


def test_ndc11_pads_each_part():
    assert ndc11("0409-4888-02") == "00409488802"   # 4-4-2
    assert ndc11("12345-678-90") == "12345067890"   # 5-3-2
    assert ndc11("12345-6789-1") == "12345678901"   # 5-4-1
    assert ndc11("not an ndc") is None


def test_unii_key_is_order_independent():
    assert unii_key(["B", "A"]) == unii_key(["A", "B"]) == "A+B"
    assert unii_key("x1 ") == "X1"
    assert unii_key([]) is None


def test_drug_group():
    assert drug_group(["ABC123"], "INJECTION, SOLUTION") == "ABC123 | injection"
    assert drug_group(None, "TABLET") is None


def test_missing_values_are_handled():
    nan = float("nan")
    assert norm_text(nan) == ""
    assert norm_text(None) == ""
    assert coarse_form(nan) == "unknown"
    assert unii_key(nan) is None
    assert unii_key(None) is None
    assert ndc11(nan) is None
    assert drug_group(nan, "TABLET") is None

def test_moiety_name_merges_salt_forms():
    assert moiety_name("Clindamycin Phosphate Injection") == "clindamycin"
    assert moiety_name("Clindamycin Palmitate Hydrochloride Injection") == "clindamycin"
    assert moiety_name("Remifentanil HCl") == "remifentanil"


def test_moiety_name_keeps_combinations():
    assert moiety_name("Lopinavir and Ritonavir Oral Solution") == "lopinavir ritonavir"
    assert moiety_name("Amphetamine Aspartate Monohydrate, Amphetamine Sulfate, "
                       "Dextroamphetamine Saccharate, Dextroamphetamine Sulfate Tablet") == "amphetamine dextroamphetamine"


def test_moiety_name_keeps_salts_that_are_the_drug():
    assert moiety_name("Sodium Chloride 0.9% Injection") == "chloride sodium"
    assert moiety_name("Dextrose Monohydrate 5% Injection") == "dextrose"


def test_drug_group_name():
    assert drug_group_name("Clindamycin Phosphate Injection", "Injection") == "clindamycin | injection"


def test_clean_company_strips_legal_words():
    assert clean_company("Hospira, Inc.") == "hospira"
    assert clean_company("Teva Pharmaceuticals USA, Inc.") == "teva"
    assert clean_company("Fresenius Kabi USA, LLC") == "fresenius kabi"
    assert clean_company(None) is None

def test_clean_company_does_not_expand_drug_abbreviations():
    assert clean_company("Dr. Reddy's Laboratories Limited") == "dr reddys"
    assert clean_company("Dr.Reddy'S Lab") == "dr reddys lab"