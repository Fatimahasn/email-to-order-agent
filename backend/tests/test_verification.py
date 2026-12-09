from app.matching.verification import extract_numbers, missing_numbers


def test_extracts_size_numbers():
    assert extract_numbers("hex screw M8 x 50 zinc plated") == {"8", "50"}


def test_extracts_part_number_and_suffix():
    assert extract_numbers("ball bearing 6204-2RS") == {"6204", "2"}


def test_quantity_phrases_are_ignored():
    assert extract_numbers("200 pcs hex screw M8 x 50") == {"8", "50"}
    assert extract_numbers("3 boxes of ball bearing 6204-2RS") == {"6204", "2"}


def test_dimension_units_are_kept():
    assert extract_numbers("M8 x 50 mm") == {"8", "50"}


def test_decimals_are_normalised():
    assert extract_numbers("pipe 0.50") == extract_numbers("pipe 0.5")
    assert extract_numbers("50.0") == {"50"}


def test_text_without_numbers_has_none():
    assert extract_numbers("hex nut zinc plated") == set()


def test_missing_numbers_finds_wrong_part_number():
    assert missing_numbers("ball bearing 6205-2RS", "Ball bearing 6204-2RS") == {"6205"}


def test_missing_numbers_compares_whole_numbers_not_substrings():
    assert missing_numbers("screw M8 x 5", "Hex screw M8 x 50 mm, zinc plated") == {"5"}


def test_extra_numbers_in_product_are_fine():
    assert missing_numbers("hex screw M8", "Hex screw M8 x 40 mm, zinc plated") == set()