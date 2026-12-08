import pytest
from src.central.chat.drugs import normalize_drug, group_and_deduplicate_drugs


def test_normalize_drug_separates_name_and_dosage() -> None:
    """Verify normalize_drug separates drug name from dose, strips frequency words, and retains salts."""
    name, dose = normalize_drug("Aspirin 75mg")
    assert name == "Aspirin"
    assert dose == "75 mg"

    name2, dose2 = normalize_drug("Metoprolol Succinate 50mg OD")
    assert name2 == "Metoprolol Succinate"
    assert dose2 == "50 mg"

    name3, dose3 = normalize_drug("Sacubitril/Valsartan 24/26mg BD")
    assert name3 == "Sacubitril/Valsartan"
    assert "24/26" in dose3

    name4, dose4 = normalize_drug("Atorvastatin 40mg daily")
    assert name4 == "Atorvastatin"
    assert dose4 == "40 mg"

    name5, dose5 = normalize_drug("Aspirin")
    assert name5 == "Aspirin"
    assert dose5 == ""


def test_group_and_deduplicate_drugs_merges_variants() -> None:
    """Verify 'Aspirin' and 'Aspirin 75mg' become one entry and doses are deduplicated."""
    drugs = ["Aspirin", "Aspirin 75mg", "aspirin 75 mg OD", "Aspirin 75mg daily"]
    grouped = group_and_deduplicate_drugs(drugs)
    assert len(grouped) == 1
    assert "Aspirin" in grouped
    # Doses deduplicated to ["75 mg"]
    assert grouped["Aspirin"] == ["75 mg"]
