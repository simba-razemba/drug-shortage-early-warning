from src.recalls import product_key, text_keys, openfda_keys, digit_keys, name_part



def test_product_key_pads_both_parts():
    assert product_key("0409-4888-02") == "004094888"   # package NDC, 4-4-2
    assert product_key("0409-4888") == "004094888"      # product NDC, same product
    assert product_key("12345-678") == "123450678"      # 5-3
    assert product_key(None) is None
    assert product_key("abc-def") is None


def test_text_keys_finds_and_dedupes_ndcs():
    text = "Lidocaine Inj, NDC 0409-4888-02 and NDC 0409-4888-10, 10 vials"
    assert text_keys(text) == ["004094888"]
    assert text_keys(float("nan")) == []


def test_openfda_keys_handles_missing():
    assert openfda_keys(["0409-4888"]) == ["004094888"]
    assert openfda_keys(float("nan")) == []

def test_digit_keys_tries_all_splits():
    known = {"004094888"}
    assert digit_keys("NDC 0409488802", known) == ["004094888"]      # 10 digits, 4-4-2
    assert digit_keys("NDC: 00409488802", known) == ["004094888"]    # 11 digits
    assert digit_keys("no ndc here", known) == []


def test_name_part_takes_leading_drug_name():
    assert name_part("Lidocaine HCl Injection, USP, 1%, NDC 0409-4888-02") == "Lidocaine HCl Injection"
    assert name_part("Dextrose 5% Injection") == "Dextrose"
    assert name_part(None) == ""