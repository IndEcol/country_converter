"""Testing the country_converter functionality."""

import collections
import io
import logging
import os
import re
import sys
import warnings
from collections import OrderedDict

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal, assert_series_equal

import country_converter as coco
from country_converter.country_converter import _parse_arg

TESTPATH = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(TESTPATH, ".."))

logger = logging.getLogger(__name__)


# Additional test data
regex_test_files = [
    nn for nn in os.listdir(TESTPATH) if (nn[:10] == "test_regex") and (os.path.splitext(nn)[1] == ".txt")
]
non_matching_data = os.path.join(TESTPATH, "should_not_match.txt")
custom_data = os.path.join(TESTPATH, "custom_data_example.txt")


@pytest.fixture(scope="module", params=regex_test_files)
def get_regex_test_data(request):
    """Return regex based test data."""
    retval = collections.namedtuple("regex_test_data", ["data_name", "data"])
    return retval(
        request.param,
        pd.read_csv(os.path.join(TESTPATH, request.param), sep="\t", encoding="utf-8"),
    )


def test_name_short():
    """Test if there is a unique matching of name_short to regular expressions."""
    converter = coco.CountryConverter()
    not_found_id = "XXX"
    for row in converter.data.iterrows():
        name_test = row[1].name_short
        name_result = converter.convert(
            name_test,
            src="regex",
            to="name_short",
            not_found=not_found_id,
            enforce_list=False,
        )
        assert isinstance(name_result, str), "Name {} matched several regular expressions: {}".format(
            name_test, " ,".join(name_result)
        )
        assert name_result != not_found_id, f"Name {name_test} did not match any regular expression"
        assert name_result == name_test, f"Name {name_test} did match the wrong regular expression: {name_result}"


def test_name_official():
    """Test if there is a unique matching of name_official to regular expressions."""
    converter = coco.CountryConverter()
    not_found_id = "XXX"
    for row in converter.data.iterrows():
        name_test = row[1].name_official
        name_result = converter.convert(
            name_test,
            src="regex",
            to="name_official",
            not_found=not_found_id,
            enforce_list=False,
        )
        assert isinstance(name_result, str), "Name {} matched several regular expressions: {}".format(
            name_test, " ,".join(name_result)
        )
        assert name_result != not_found_id, f"Name {name_test} did not match any regular expression"
        assert name_result == name_test, f"Name {name_test} did match the wrong regular expression: {name_result}"


def test_alternative_names(get_regex_test_data):
    """Test alternative country names match correctly to their regular expressions."""
    converter = coco.CountryConverter(include_obsolete=True)
    not_found_id = "XXX"
    for row in get_regex_test_data.data.iterrows():
        name_test = row[1].name_test
        name_short = row[1].name_short
        name_result = converter.convert(
            name_test,
            src="regex",
            to="name_short",
            not_found=not_found_id,
            enforce_list=False,
        )
        assert isinstance(name_result, str), (
            f"File {get_regex_test_data.data_name} - row {row[0]}: Name {name_test} "
            f"matched several regular expressions: {', '.join(name_result)}"
        )

        if name_short != not_found_id:
            assert name_result != not_found_id, (
                f"File {get_regex_test_data.data_name} - row {row[0]}: "
                f"Name {name_test} did not match any regular expression"
            )

        assert name_result == name_short, (
            f"File {get_regex_test_data.data_name} - row {row[0]}: "
            f"Name {name_test} did match the wrong regular expression: {name_result}"
        )


def test_toISO2_conversion():
    """Test conversion to ISO2 country codes."""
    converter = coco.CountryConverter()
    assert "DE" == converter.convert("DEU", src="ISO3", to="ISO2")
    assert "GB" == converter.convert("GBR", src="ISO3", to="ISO2")
    assert "GB" == converter.convert("UK", src="ISO2", to="ISO2")
    assert "GB" == converter.convert("UK", to="ISO2")
    assert "GB" == converter.convert("GB", to="ISO2")
    assert "GR" == converter.convert("GR", to="ISO2")
    assert "GR" == converter.convert("EL", src="ISO2", to="ISO2")
    assert "GR" == converter.convert("EL", to="ISO2")
    assert "GB" == converter.convert("GBR", to="ISO2")
    assert "TR" == converter.convert("TR", src="ISO2", to="ISO2")
    assert "TR" == converter.convert("TUR", src="ISO3", to="ISO2")


def test_additional_country_file():
    """Test loading additional country data from file."""
    converter_basic = coco.CountryConverter()
    converter_extended = coco.CountryConverter(additional_data=custom_data)

    assert converter_basic.convert("Congo") == "COG"
    assert converter_extended.convert("Congo") == "COD"
    assert converter_extended.convert("wirtland", to="name_short") == "Wirtland"
    assert 250 == converter_extended.convert("Congo", to="FAOcode")


def test_additional_country_data():
    """Test loading additional country data from DataFrame."""
    add_data = pd.DataFrame.from_dict(
        {
            "name_short": ["xxx country"],
            "name_official": ["longer xxx country name"],
            "regex": ["xxx country"],
            "ISO3": ["XXX"],
            "ISO2": ["XX"],
        }
    )
    converter_extended = coco.CountryConverter(additional_data=add_data)
    assert "xxx country" == converter_extended.convert("XXX", src="ISO3", to="name_short")
    assert pd.isna(converter_extended.convert("XXX", src="ISO3", to="continent"))


def test_UNmember():
    """Test filtering to UN member countries only."""
    cc = coco.CountryConverter(only_UNmember=True)
    assert len(cc.data) == 193


def test_UNregion():
    """Test UN M49 sub-regions."""
    cc = coco.CountryConverter()
    assert cc.convert("Nauru", to="UNregion") == "Micronesia"
    assert cc.convert("Tuvalu", to="UNregion") == "Polynesia"
    assert cc.convert("Germany", to="UNregion") == "Western Europe"


def test_obsolete():
    """Test inclusion of obsolete countries."""
    cc = coco.CountryConverter()
    assert len(cc.data) == 250
    cc = coco.CountryConverter(include_obsolete=False)
    assert len(cc.data) == 250
    cc = coco.CountryConverter(include_obsolete=True)
    assert len(cc.data) == 256


def test_special_cases():
    """Some test for special cases which occurred during development.

    These are test for specific issues turned up.
    """
    converter = coco.CountryConverter().convert

    # issue 22 - namibia iso2 na interpreted as not a number
    assert converter("NA", to="ISO3") == "NAM"
    assert converter("NAM", to="ISO2") == "NA"


def test_code_lookup_case_insensitive():
    """Code lookups ignore case, including letters that re reads as ASCII."""
    cc = coco.CountryConverter()
    assert cc.convert(["deu", "DEU", "Deu"], src="ISO3", to="ISO2") == ["DE", "DE", "DE"]
    assert cc.convert("40", src="UNcode", to="ISO3") == "AUT"
    assert cc.convert("côte d'ivoire", src="name_short") == "CIV"
    # re matches these to ASCII letters, str.lower() doesn't
    assert cc.convert("\u017fwitzerland", src="name_short") == "CHE"
    assert cc.convert("T\u00fcrk\u0130ye", src="name_short") == "TUR"


STRING_COLUMNS = [
    "name_short",
    "name_official",
    "regex",
    "ISO2",
    "ISO3",
    "continent",
    "UNregion",
    "EXIO1",
    "EXIO2",
    "EXIO3",
    "WIOD",
]


def test_namibia_iso2_na():
    """ISO2 code of Namibia ("NA") must not be read as missing value (issue 22, 180)."""
    cc = coco.CountryConverter()

    namibia = cc.data[cc.data.name_short == "Namibia"]
    assert len(namibia) == 1
    assert namibia.ISO2.iloc[0] == "NA"
    assert all(isinstance(pattern.pattern, str) for pattern in cc.iso2_regexes)

    assert cc.convert("NA", src="ISO2", to="name_short") == "Namibia"
    assert cc.convert("NA", src="ISO2", to="ISO3") == "NAM"
    assert cc.convert("NA", src="ISO2", to="ISOnumeric") == 516
    assert cc.convert(["NA", "AT"], src="ISO2", to="ISO3") == ["NAM", "AUT"]
    assert cc.convert(["NAM", "Namibia", "516"], to="ISO2") == ["NA", "NA", "NA"]
    assert coco.convert("NA", to="name_short") == "Namibia"
    assert cc.pandas_convert(pd.Series(["NA", "AT", "NA"]), src="ISO2", to="ISO3").tolist() == [
        "NAM",
        "AUT",
        "NAM",
    ]


def test_country_data_string_columns():
    """String columns are read verbatim, without any missing values."""
    for cc in (
        coco.CountryConverter(),
        coco.CountryConverter(include_obsolete=True),
    ):
        for col in STRING_COLUMNS:
            assert not cc.data[col].isna().any(), f"Missing value in string column {col}"
            assert all(isinstance(val, str) for val in cc.data[col]), f"Non string value in {col}"
    # empty cells in non-string columns are still missing values
    assert coco.CountryConverter().data.obsolete.isna().all()


def _na_token_data():
    """Additional country data with NA-like tokens in all kind of columns."""
    header = [*STRING_COLUMNS, "ISOnumeric", "UNmember", "OECD", "EU"]
    rows = [
        [
            "Natoken",
            "Natoken land",
            "natoken",
            "NA",
            "NAX",
            "N/A",
            "",
            "nan",
            "None",
            "NULL",
            "",
            "NA",
            "",
            "NA",
            "N/A",
        ],
        ["Emptyland", "Republic of Emptyland", "emptyland", "", "", "", "", "", "", "", "", "", "", "", ""],
        [
            "Fulland",
            "Republic of Fulland",
            "fulland",
            "FU",
            "FUL",
            "Europe",
            "Ocean",
            "a",
            "b",
            "c",
            "d",
            "1",
            "2",
            "OECD",
            "EU",
        ],
    ]
    return "\n".join("\t".join(row) for row in [header, *rows]) + "\n"


def _check_na_token_data(data):
    natoken = data[data.name_short == "Natoken"].iloc[0]
    empty = data[data.name_short == "Emptyland"].iloc[0]
    full = data[data.name_short == "Fulland"].iloc[0]

    # string columns: taken verbatim, empty cells are empty strings
    assert natoken.ISO2 == "NA"
    assert natoken.continent == "N/A"
    assert natoken.UNregion == ""
    assert natoken.EXIO1 == "nan"
    assert natoken.EXIO2 == "None"
    assert natoken.EXIO3 == "NULL"
    for col in STRING_COLUMNS[3:]:
        assert empty[col] == "", f"Empty string expected for {col}"

    # all other columns: default pandas NA values, including "NA"
    for col in ["ISOnumeric", "UNmember", "OECD", "EU"]:
        assert pd.isna(natoken[col]), f"NA token not read as missing in {col}"
        assert pd.isna(empty[col]), f"Empty cell not read as missing in {col}"
    assert data.ISOnumeric.dtype == "Int64"
    assert data.UNmember.dtype == "Int64"
    assert full.ISOnumeric == 1
    assert full.UNmember == 2
    assert full.OECD == "OECD"


def test_additional_data_na_tokens(tmp_path):
    """NA handling of additional data given as file path or file object."""
    content = _na_token_data()
    data_file = tmp_path / "na_tokens.tsv"
    data_file.write_text(content, encoding="utf-8")

    from_path = coco.CountryConverter(additional_data=str(data_file))
    _check_na_token_data(from_path.data)
    assert from_path.convert("NAX", src="ISO3", to="ISO2") == "NA"
    assert from_path.convert("Natoken", to="ISO2") == "NA"
    assert from_path.convert("FUL", src="ISO3", to="ISO2") == "FU"

    from_pathlib = coco.CountryConverter(additional_data=data_file)
    assert_frame_equal(from_path.data, from_pathlib.data)

    with open(data_file, encoding="utf-8") as text_handle:
        from_text_handle = coco.CountryConverter(additional_data=text_handle)
    assert_frame_equal(from_path.data, from_text_handle.data)

    with open(data_file, "rb") as binary_handle:
        from_binary_handle = coco.CountryConverter(additional_data=binary_handle)
    assert_frame_equal(from_path.data, from_binary_handle.data)

    from_buffer = coco.CountryConverter(additional_data=io.StringIO(content))
    assert_frame_equal(from_path.data, from_buffer.data)

    as_main_data = coco.CountryConverter(country_data=io.StringIO(content), include_obsolete=True)
    assert len(as_main_data.data) == 3
    _check_na_token_data(as_main_data.data)


def test_iterable_inputs():
    """Test the different possibilites to input lists.

    This guards agains issue #54
    """
    _inp_list = ["AT", "BE", "DE", "GB", "TW"]

    inputs = {
        "type_list": list(_inp_list),
        "type_tuple": tuple(_inp_list),
        "type_set": set(_inp_list),
        "type_series": pd.Series(_inp_list),
        "type_df_index": pd.Index(_inp_list),
    }

    _outputs = {tt: sorted(coco.convert(val)) for tt, val in inputs.items()}
    for tt, out in _outputs.items():
        assert out == ["AUT", "BEL", "DEU", "GBR", "TWN"], tt

    input_error = 23.8

    with pytest.raises(TypeError) as _e_sys:
        coco.convert(input_error)


def test_get_correspondance_dict_standard():
    """Test standard correspondence dictionary generation.

    Standard test case for get_correspondence_dict method
    """
    classA = "EXIO1"
    classB = "continent"
    cc = coco.CountryConverter()
    corr = cc.get_correspondence_dict(classA=classA, classB=classB)
    assert type(corr) is dict
    assert len(corr) == 44
    assert corr["DE"] == ["Europe"]
    assert corr["ZA"] == ["Africa"]
    assert corr["WW"] == [
        "Asia",
        "Europe",
        "Africa",
        "Oceania",
        "America",
        "Antarctica",
    ]


def test_get_correspondence_dict_numeric_replace():
    """Test correspondence dictionary with numeric value replacement.

    Numeric replacement test of get_correspondence_dict method
    """
    classA = "EXIO1"
    classB = "OECD"
    cc = coco.CountryConverter()
    corr_str = cc.get_correspondence_dict(classA=classA, classB=classB, replace_numeric=True)

    assert type(corr_str) is dict
    assert len(corr_str) == 44
    assert corr_str["JP"] == ["OECD"]
    assert corr_str["ZA"] == [None]
    assert None in corr_str["WW"]
    assert "OECD" in corr_str["WW"]
    assert len(corr_str["WW"]) == 2

    corr_num = cc.get_correspondence_dict(classA=classA, classB=classB, replace_numeric=False)

    assert type(corr_num) is dict
    assert len(corr_num) == 44
    assert corr_num["JP"] == [1964]
    assert pd.isna(corr_num["ZA"])
    assert 2010 in corr_num["WW"]
    assert 1961 in corr_num["WW"]
    assert len(corr_num["WW"]) == 6


def test_get_correspondence_dict_numeric_class_a():
    """Numeric classifications (membership years) work as classA.

    This failed for Int64 columns (UN, EURO) on all pandas versions and
    for float columns (OECD) with pandas >= 3.
    """
    cc = coco.CountryConverter()
    for classA, member in [("UN", "AUT"), ("EURO", "AUT"), ("OECD", "JPN")]:
        corr = cc.get_correspondence_dict(classA, "ISO3")
        assert list(corr) == [classA]
        assert member in corr[classA]
    assert "CHN" not in cc.get_correspondence_dict("OECD", "ISO3")["OECD"]
    assert sorted(cc.get_correspondence_dict("EURO", "ISO3")["EURO"]) == sorted(cc.EUROas("ISO3")["ISO3"])

    # numeric classB is unchanged
    assert cc.get_correspondence_dict("ISO3", "OECD")["JPN"] == ["OECD"]


def test_build_agg_conc_custom():
    """Test building aggregation concordance with custom data.

    Minimal test of the aggregation concordance building functionality
    """
    original_countries = ["c1", "c2", "c3", "c4"]
    aggregates = [{"c1": "r1", "c2": "r1", "c3": "r2"}]

    agg_dict_wmiss = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=None,
        missing_countries=True,
        log_missing_countries=(lambda x: logger.error(f"Country {x} missing")),
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert agg_dict_wmiss == OrderedDict([("c1", "r1"), ("c2", "r1"), ("c3", "r2"), ("c4", "c4")])

    agg_dict_replace = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=None,
        missing_countries="RoW",
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert agg_dict_replace == OrderedDict([("c1", "r1"), ("c2", "r1"), ("c3", "r2"), ("c4", "RoW")])

    agg_vec_womiss = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=None,
        missing_countries=False,
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe="sparse",
    )

    expected_vec = pd.DataFrame(
        data=[["c1", "r1"], ["c2", "r1"], ["c3", "r2"]],
        columns=["original", "aggregated"],
    )

    assert_frame_equal(agg_vec_womiss, expected_vec)

    agg_matrix_womiss = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=None,
        missing_countries=False,
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe="full",
    )

    expected_matrix = pd.DataFrame(
        data=[[1.0, 0.0], [1.0, 0.0], [0.0, 1.0]],
        columns=["r1", "r2"],
        index=["c1", "c2", "c3"],
    )
    expected_matrix.index.names = ["original"]
    expected_matrix.columns.names = ["aggregated"]

    assert_frame_equal(agg_matrix_womiss, expected_matrix)

    original_countries = ["c1", "c2", "c3", "c4"]
    aggregates = [{"c1": ["r1", "r2"], "c2": "r1", "c3": "r2"}]
    agg_matrix_double_region = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string="_&_",
        missing_countries=False,
        log_missing_countries=None,
        log_merge_multiple_strings=(lambda x: logger.warning(f"Country {x} belongs to multiple regions")),
        as_dataframe="full",
    )
    expected_matrix = pd.DataFrame(
        data=[[0.0, 1.0, 0.0], [1.0, 0.0, 0.0], [0.0, 0.0, 1.0]],
        columns=["r1", "r1_&_r2", "r2"],
        index=["c1", "c2", "c3"],
    )
    expected_matrix.index.names = ["original"]
    expected_matrix.columns.names = ["aggregated"]

    assert_frame_equal(agg_matrix_double_region, expected_matrix)


def test_build_agg_conc_exio():
    """Test building aggregation concordance with EXIO countries.

    Some agg_conc test with a subset of exio countries
    """
    original_countries = ["TW", "XX", "AT", "US", "WA"]
    aggregates = ["EU", "OECD", "continent"]

    agg_dict_replace = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=False,
        missing_countries="RoW",
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert agg_dict_replace == OrderedDict([("TW", "Asia"), ("XX", "RoW"), ("AT", "EU"), ("US", "OECD"), ("WA", "RoW")])

    agg_dict_skip = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=False,
        missing_countries=False,
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert agg_dict_skip == OrderedDict([("TW", "Asia"), ("AT", "EU"), ("US", "OECD")])

    agg_matrix_skip = coco.agg_conc(
        original_countries,
        aggregates,
        merge_multiple_string=False,
        missing_countries=False,
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe="full",
    )

    assert agg_matrix_skip.index.tolist() == ["TW", "AT", "US"]

    aggregates_oecd_first = ["OECD", "EU", {"WA": "RoW", "WF": "RoW"}]

    agg_dict_oecd_eu = coco.agg_conc(
        original_countries,
        aggregates_oecd_first,
        merge_multiple_string=False,
        missing_countries=True,
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert agg_dict_oecd_eu == OrderedDict([("TW", "TW"), ("XX", "XX"), ("AT", "OECD"), ("US", "OECD"), ("WA", "RoW")])

    aggregates = "EU"
    agg_dict_full_exio = coco.agg_conc(
        "EXIO2",
        aggregates,
        merge_multiple_string=False,
        missing_countries="RoW",
        log_missing_countries=None,
        log_merge_multiple_strings=None,
        as_dataframe=False,
    )

    assert len(agg_dict_full_exio) == 48
    assert agg_dict_full_exio["US"] == "RoW"
    assert agg_dict_full_exio["AT"] == "EU"


def test_match():
    """Test country name matching functionality."""
    match_these = ["norway", "united_states", "china", "taiwan"]
    master_list = [
        "USA",
        "The Swedish Kingdom",
        "Norway is a Kingdom too",
        "Peoples Republic of China",
        "Republic of China",
    ]
    matching_dict = coco.match(match_these, master_list)
    assert matching_dict["china"] == "Peoples Republic of China"
    assert matching_dict["taiwan"] == "Republic of China"
    assert matching_dict["norway"] == "Norway is a Kingdom too"
    match_string_from = "united states"
    match_string_to_correct = "USA"
    matching_dict = coco.match(match_string_from, match_string_to_correct)
    assert matching_dict["united states"] == "USA"
    match_from = ("united states",)
    match_false = ("abc",)
    matching_dict = coco.match(match_from, match_false)
    assert matching_dict["united states"] == "not_found"
    matching_dict = coco.match(match_false, match_false)
    assert matching_dict["abc"] == "not_found"


def test_regex_warnings(caplog):
    """Test regex pattern warnings are logged correctly."""
    # for rec in caplog.records:
    coco.convert("abc", src="regex")
    assert "not found in regex" in caplog.text
    caplog.clear()
    # empty names are visible in the message (#178)
    coco.convert("", src="regex")
    assert "country_converter: '' not found in regex" in caplog.text


def test_multiple_match_warning_once(caplog):
    """The multiple match warning is logged once per name."""
    cc = coco.CountryConverter()
    with caplog.at_level(logging.WARNING, logger="country_converter"):
        assert cc.convert("Austria Germany", to="ISO3") == ["AUT", "DEU"]
    msgs = [r.getMessage() for r in caplog.records]
    assert msgs.count("country_converter: more than one regular expression match for 'Austria Germany'") == 1


def test_cli_output(capsys):
    """Test command line interface output formatting."""
    inp_list = ["a", "b"]
    exp_string = "a-b"
    inp_df1col = pd.DataFrame(data=inp_list, columns=["names"], index=["co1", "co2"])
    inp_df2col = inp_df1col.T
    coco.cli_output(inp_list, sep="-")
    out, _ = capsys.readouterr()
    assert exp_string in out

    coco.cli_output(inp_df1col, sep="-")
    out, _ = capsys.readouterr()
    assert exp_string in out

    coco.cli_output(inp_df2col, sep="-")
    out, _ = capsys.readouterr()
    assert exp_string in out


def test_wrapper_convert():
    """Test wrapper convert function."""
    assert "US" == coco.convert("usa", src="regex", to="ISO2")
    assert "AT" == coco.convert("40", to="ISO2")


def test_convert_wrong_classification():
    """Test error handling for invalid classification."""
    with pytest.raises(KeyError) as _:
        coco.convert("usa", src="abc")


def test_EU_output():
    """Test EU country group outputs."""
    cc = coco.CountryConverter()
    EU28 = cc.EU28as("ISO2")
    assert len(EU28) == 28
    assert cc.convert("Croatia", to="ISO2") in EU28.ISO2.tolist()
    EU27 = cc.EU27as("ISO2")
    assert len(EU27) == 27
    assert cc.convert("Croatia", to="ISO2") in EU27.ISO2.tolist()
    assert cc.convert("UK", src="regex", to="ISO2") not in EU27.ISO2.tolist()
    EU27_2007 = cc.EU27_2007as("ISO2")
    assert len(EU27_2007) == 27
    assert cc.convert("Croatia", to="ISO2") not in EU27_2007.ISO2.tolist()
    assert cc.convert("GB", src="regex", to="ISO2") in EU27_2007.ISO2.tolist()


def test_EURO_output():
    """Test euro area membership (year of euro adoption)."""
    cc = coco.CountryConverter()
    assert cc.convert("Croatia", to="EURO") == 2023
    assert cc.convert("Bulgaria", to="EURO") == 2026
    assert len(cc.EUROas("ISO3")) == 21
    assert np.isnan(cc.convert("Romania", to="EURO"))


def test_Schengen_output():
    """Test Schengen area membership (29 countries since 2025)."""
    cc = coco.CountryConverter()
    schengen = cc.Schengenas("ISO3").ISO3.tolist()
    assert len(schengen) == 29
    for member in ["HRV", "BGR", "ROU", "CHE", "ISL"]:
        assert member in schengen
    # Danish territories outside the Schengen area, Cyprus not yet a member
    for non_member in ["FRO", "GRL", "CYP", "IRL"]:
        assert non_member not in schengen


def test_coe_conversion():
    """Test Council of Europe membership conversion for non-EU members."""
    cc = coco.CountryConverter()
    coe_members = ["United Kingdom", "Norway", "Georgia", "Armenia"]
    assert cc.convert(coe_members, to="CoE") == ["CoE"] * len(coe_members)


def test_EXIO_output():
    """Test EXIO classification outputs."""
    cc = coco.CountryConverter()
    exio1 = cc.EXIO1.EXIO1.unique()
    exio2 = cc.EXIO2.EXIO2.unique()
    exio3 = cc.EXIO3.EXIO3.unique()
    assert len(exio1) == 44
    assert len(exio2) == 48
    assert len(exio3) == 49
    assert "WW" in exio1
    assert "WA" in exio2
    assert "WA" in exio3


def test_WIOD_output():
    """Test WIOD classification outputs."""
    cc = coco.CountryConverter()
    ws = cc.WIOD.WIOD.unique()
    assert len(ws) == 41
    assert "RoW" in ws
    assert "NLD" in ws


def test_Eora_output():
    """Test Eora classification outputs."""
    cc = coco.CountryConverter()
    es = cc.Eora.Eora.unique()
    assert "AUT" in es
    assert "AFG" in es


def test_MESSAGE_output():
    """Test MESSAGE classification outputs."""
    cc = coco.CountryConverter()
    ms = cc.MESSAGE.MESSAGE.unique()
    assert len(ms) == 11
    assert "PAO" in ms
    assert "SAS" in ms


def test_properties():
    """Test country group properties."""
    cc = coco.CountryConverter()
    for group in ["EU28", "EU27", "OECD", "UN"]:
        pd.testing.assert_frame_equal(getattr(cc, group), getattr(cc, group + "as")(to="name_short"))
    assert len(cc.EU28) == 28
    # the shortcuts are listed for tab completion
    assert {"EU28", "EU28as", "ISO3", "ISO3as"} <= set(dir(cc))
    with pytest.raises(AttributeError):
        cc.not_a_classification  # noqa: B018
    with pytest.raises(AttributeError):
        cc.not_a_classificationas  # noqa: B018


def test_parser():
    """Test command line argument parser."""
    sys.argv = ["AT", "US"]
    args = _parse_arg(coco.CountryConverter().valid_class)
    assert args.src == None  # noqa
    assert args.to == None  # noqa

    sys.argv = ["EXIO1"]
    args = _parse_arg(coco.CountryConverter().valid_class)
    assert args.src == None  # noqa
    assert args.to == None  # noqa


def test_full_cli(capsys):
    """Test complete command line interface functionality."""
    _sysargv = sys.argv.copy()

    # help
    sys.argv = ["coco"]
    with pytest.raises(SystemExit) as e_sys:
        coco.main()
    out, _ = capsys.readouterr()
    assert "usage" in out
    assert "names" in out
    assert '(default: "name_short")' in " ".join(out.split())
    assert out.endswith("\n") and not out.endswith("\n\n")
    assert e_sys.type is SystemExit

    # country conversion
    sys.argv = ["coco", "AT"]
    with pytest.raises(SystemExit) as e_sys:
        coco.main()
    out, _ = capsys.readouterr()
    assert "Austria" in out
    assert e_sys.type is SystemExit

    # classification
    sys.argv = ["coco", "EXIO1"]
    with pytest.raises(SystemExit) as e_sys:
        coco.main()
    out, _ = capsys.readouterr()
    assert "AT" in out
    assert "WW" in out
    assert e_sys.type is SystemExit

    # numeric classifications
    for classification in ["UN", "OECD"]:
        sys.argv = ["coco", classification, "-t", "ISO3"]
        with pytest.raises(SystemExit) as e_sys:
            coco.main()
        out, _ = capsys.readouterr()
        assert "AUT" in out
        assert e_sys.type is SystemExit
    assert "CHN" not in out
    sys.argv = _sysargv


def test_missing_value_in_integer_column():
    """Missing values in integer columns give nan (raised TypeError with pandas < 3)."""
    cc = coco.CountryConverter()
    for name, to in [("Kosovo", "UNcode"), ("XK", "UNcode"), ("AQ", "EURO"), ("China", "OECD")]:
        res = cc.convert(name, to=to)
        assert isinstance(res, float)
        assert np.isnan(res)
    res = cc.convert(["Kosovo", "Austria"], to="UNcode")
    assert np.isnan(res[0])
    assert res[1] == 40

    # other values which can not be converted to int still raise
    add_data = pd.DataFrame(
        {"name_short": ["Xland"], "name_official": ["Xland"], "regex": ["xland"], "ISO2": ["XL"], "ISO3": ["XLD"]}
    )
    add_data["listcol"] = [[1, 2]]
    with pytest.raises(TypeError):
        coco.CountryConverter(additional_data=add_data).convert("XLD", to="listcol")


def test_M49_alias():
    """M49 is an alias for the UN code, but does not hide a M49 column."""
    cc = coco.CountryConverter()
    assert cc.convert("Austria", to="M49") == cc.convert("Austria", to="UNcode") == 40
    assert cc.convert("Austria", to="m49") == 40
    assert cc.convert("40", src="M49", to="ISO3") == "AUT"

    add_data = pd.DataFrame.from_dict(
        {
            "name_short": ["Xland"],
            "name_official": ["Republic of Xland"],
            "regex": ["xland"],
            "ISO2": ["XL"],
            "ISO3": ["XLD"],
            "M49": ["own"],
        }
    )
    cc_add = coco.CountryConverter(additional_data=add_data)
    assert cc_add.convert("Xland", to="M49") == "own"


def test_ISO_number_codes():
    """Test ISO 3166 numeric."""
    cc = coco.CountryConverter()
    assert 32 == cc.convert("Argentina", to="ISOnumeric")
    assert 208 == cc.convert("Denmark", to="isocode")
    # based on https://www.worlddata.info/countrycodes.php
    # some claim it 383, but this is the telefone calling code
    assert 412 == cc.convert("Kosovo", to="ISOnumeric")


def test_fao_number_codes():
    """Test FAO numeric country codes."""
    cc = coco.CountryConverter()
    assert 21 == cc.convert("BRA", to="FAOcode")
    assert 223 == cc.convert("TUR", to="FAOcode")
    assert 67 == cc.convert("FIN", to="FAOcode")
    assert 117 == cc.convert("KOR", to="FAOcode")


def test_GBD_codes():
    """Test GBD numeric country codes."""
    cc = coco.CountryConverter()
    assert 35 == cc.convert("Georgia", to="GBDcode")
    assert 6 == cc.convert("China", to="GBDcode")
    assert 92 == cc.convert("Spain", to="GBDcode")


def test_non_matching():
    """Test that non-country names don't match."""
    with open(non_matching_data) as nmd:
        content = [line.strip() for line in nmd]
    non_countries = [nc for nc in content if not nc.startswith("#") and nc != ""]

    not_found_indicator = "nope"
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="not found")
        for reg_name in non_countries:
            assert not_found_indicator == coco.convert(reg_name, src="regex", to="ISO3", not_found=not_found_indicator)


def test_exio_three_letter():
    """Test EXIO three-letter country codes."""
    converter = coco.CountryConverter()
    assert "HRV" == converter.convert("Croatia", to="exio3_3l")
    assert "WWE" == converter.convert("Croatia", to="exio2_3l")
    assert "WWW" == converter.convert("Croatia", to="exio1_3l")
    assert "WWM" == converter.convert("Egypt", to="exio3_3l")
    assert "WWM" == converter.convert("Egypt", to="exio2_3l")
    assert "WWW" == converter.convert("Egypt", to="exio1_3l")

    assert len(converter.data.EXIO1_3L.squeeze().unique()) == len(converter.data.EXIO1.squeeze().unique())
    assert len(converter.data.EXIO2_3L.squeeze().unique()) == len(converter.data.EXIO2.squeeze().unique())

    for rr in converter.data.iterrows():
        if rr[1].EXIO3[0] == "W":
            assert rr[1].EXIO3_3L == "W" + rr[1].EXIO3, f"Mismatch: {rr}"
            assert rr[1].EXIO2_3L == "W" + rr[1].EXIO2, f"Mismatch: {rr}"
            assert rr[1].EXIO1_3L == "W" + rr[1].EXIO1, f"Mismatch: {rr}"

    for rr in converter.data.iterrows():
        assert converter.convert(rr[1].EXIO3_3L, src="EXIO3_3L", to="name_short") == converter.convert(
            rr[1].EXIO3, src="EXIO3", to="name_short"
        ), f"Mismatch in: {rr} "
        assert converter.convert(rr[1].EXIO2_3L, src="EXIO2_3L", to="name_short") == converter.convert(
            rr[1].EXIO2, src="EXIO2", to="name_short"
        ), f"Mismatch in: {rr} "
        assert converter.convert(rr[1].EXIO1_3L, src="EXIO1_3L", to="name_short") == converter.convert(
            rr[1].EXIO1, src="EXIO1", to="name_short"
        ), f"Mismatch in: {rr} "


def test_DAC_number_codes():
    """Test DAC numeric country codes."""
    cc = coco.CountryConverter()
    assert 1 == cc.convert("AUT", to="DACcode")
    assert 301 == cc.convert("CAN", to="DACcode")
    assert 347 == cc.convert("GTM", to="DACcode")
    assert 854 == cc.convert("VUT", to="DACcode")


def test_ccTLD():
    """Test country code top-level domains."""
    cc = coco.CountryConverter()
    assert "am" == cc.convert("Armenia", to="ccTLD")
    assert "er" == cc.convert("Eritrea", to="ccTLD")
    assert cc.convert("Zambia", to="ccTLD").upper() == cc.convert("Zambia", to="ISO2").upper()


def test_continents():
    """Test continent classification."""
    cc = coco.CountryConverter()
    assert "Europe" == cc.convert("Austria", to="continent")
    assert "Europe" == cc.convert("Austria", to="continent_7")
    assert "America" == cc.convert("Canada", to="continent")
    assert "North America" == cc.convert("Canada", to="continent_7")
    assert "South America" == cc.convert("Brazil", to="continent_7")


def test_IOC():
    """Test International Olympic Committee country codes."""
    cc = coco.CountryConverter()
    assert "GER" == cc.convert("Germany", to="IOC")
    assert "GAM" == cc.convert("Gambia", to="IOC")
    assert cc.convert("Yemen", to="IOC") == cc.convert("Yemen", to="ISO3")


def test_Factiva():
    """Test Factiva (Dow Jones) region codes."""
    cc = coco.CountryConverter()
    assert "GFR" == cc.convert("Germany", to="Factiva")
    assert "BRAZ" == cc.convert("Brazil", to="Factiva")
    assert "JAP" == cc.convert("Japan", to="Factiva")
    assert "USA" == cc.convert("United States", to="Factiva")
    assert "SGSSI" == cc.convert("South Georgia", to="Factiva")
    assert "VI" == cc.convert("US Virgin Islands", to="Factiva")
    # no own Factiva code: left empty instead of using the code of the parent
    assert pd.isna(cc.convert("Åland Islands", to="Factiva"))
    assert pd.isna(cc.convert("United States Minor Outlying Islands", to="Factiva"))
    # not in the Dow Jones (MIT licensed) source files: left empty
    assert pd.isna(cc.convert("Kosovo", to="Factiva"))
    assert pd.isna(cc.convert("Antarctica", to="Factiva"))
    assert "CONGO" == cc.convert("Republic of the Congo", to="Factiva")
    assert "ZAIRE" == cc.convert("DR Congo", to="Factiva")
    # every code belongs to one country, so codes convert back unambiguously
    for include_obsolete in (False, True):
        codes = coco.CountryConverter(include_obsolete=include_obsolete).data.Factiva.dropna()
        assert codes.is_unique
    assert cc.convert(["FIN", "USA", "TANZA"], src="Factiva", to="ISO3") == ["FIN", "USA", "TZA"]


# no WHO region in the WHO Global Health Observatory (not listed there, or listed without a region)
WHOREGION_EMPTY = {
    "ALA", "ANT", "ATA", "ATF", "BA1", "BLM", "BVT", "CCK", "CHI", "CXR", "EAT", "EAZ", "ESH", "GGY", "HKG",
    "HMD", "IOT", "JEY", "MAC", "MAF", "NFK", "PCN", "SGS", "SJM", "SUN", "TWN", "UMI", "VAT", "XKX",
}  # fmt: skip


def test_WHOregion():
    """Test WHO regions (WHO Global Health Observatory)."""
    cc = coco.CountryConverter()
    assert cc.convert(["IND", "EGY", "NGA", "BRA", "JPN", "DEU"], to="WHOregion") == [
        "SEAR",
        "EMR",
        "AFR",
        "AMR",
        "WPR",
        "EUR",
    ]
    # Central Asia, Israel and Türkiye are in the European Region
    assert cc.convert(["KAZ", "KGZ", "TJK", "TKM", "UZB", "ISR", "TUR"], to="WHOregion") == ["EUR"] * 7
    # Indonesia has been in the Western Pacific Region since 2025 (WHA78.25)
    assert cc.convert("Indonesia", to="WHOregion") == "WPR"
    assert cc.convert(["Sudan", "South Sudan", "Somalia", "Morocco"], to="WHOregion") == ["EMR", "AFR", "EMR", "EMR"]
    assert pd.isna(cc.convert("Taiwan", to="WHOregion"))
    assert pd.isna(cc.convert("Kosovo", to="WHOregion"))

    data = coco.CountryConverter(include_obsolete=True).data.set_index("ISO3")
    assert set(data.WHOregion.dropna()) == {"AFR", "AMR", "EMR", "EUR", "SEAR", "WPR"}
    assert set(data.index[data.WHOregion.isna()]) == WHOREGION_EMPTY
    # the 194 Member States in WHO's reference country list (REF_COUNTRY, retrieved 2026-12-21):
    # the UN members except Liechtenstein, plus the Cook Islands and Niue
    members = set(data.index[data.UNmember.notna() & data.obsolete.isna()]) - {"LIE"} | {"COK", "NIU"}
    assert len(members) == 194
    assert data.loc[sorted(members), "WHOregion"].value_counts().to_dict() == {
        "EUR": 53,
        "AFR": 47,
        "AMR": 35,
        "WPR": 28,
        "EMR": 21,
        "SEAR": 10,
    }


def test_GWcode():
    """Test Gleditsch and Ward country codes."""
    cc = coco.CountryConverter()
    assert 305 == cc.convert("AUT", to="GWcode")
    assert 771 == cc.convert("BD", to="GWcode")
    assert 694 == cc.convert("Qatar", to="GWcode")
    # current states, not their predecessors (Czechoslovakia 315,
    # Republic of Vietnam 817, People's Republic of Yemen 680)
    assert 316 == cc.convert("Czechia", to="GWcode")
    assert 816 == cc.convert("Vietnam", to="GWcode")
    assert 678 == cc.convert("Yemen", to="GWcode")
    assert np.isnan(cc.convert("United States Minor Outlying Islands", to="GWcode"))


def test_pandas_convert():
    """Test pandas-optimized convert function equivalence.

    This will test that the behaviour of pandas_convert is equivalent
    to convert for Pandas Series
    """
    # Load the series
    test_series = pd.read_csv(f"{TESTPATH}/test_series_data.csv", header=0)

    # Create cc object
    cc = coco.CountryConverter()

    # Check type validation by passing the DataFrame
    with pytest.raises(TypeError):
        cc.pandas_convert(test_series, to="ISO3")

    # Convert version
    convert = pd.Series(cc.convert(test_series.data, to="ISO3"), index=test_series.index, name="data")

    # pandas_convert version
    pandas_convert = cc.pandas_convert(test_series.data, to="ISO3")

    assert_series_equal(convert, pandas_convert)


def test_pandas_convert_options():
    """Test pandas convert function with various options.

    This will test that the behaviour of pandas_convert is equivalent
    to convert for Pandas Series, using various options
    """
    # Load the series
    test_series = pd.read_csv(f"{TESTPATH}/test_series_data.csv", header=0)

    # Create cc object
    cc = coco.CountryConverter()

    # -- Test the not_found option --
    # Convert version
    convert_not_found = pd.Series(
        cc.convert(test_series.data, to="ISO2", not_found="empty"),
        index=test_series.index,
        name="data",
    )

    # pandas_convert version
    pandas_not_found = cc.pandas_convert(test_series.data, to="ISO2", not_found="empty")

    # Check that the Series are equal
    assert_series_equal(convert_not_found, pandas_not_found)

    # -- Test the enforce_list option --
    # Convert version
    convert_enforce_list = pd.Series(
        cc.convert(test_series.data, to="UNRegion", enforce_list=True),
        index=test_series.index,
        name="data",
    )

    # pandas_convert version
    pandas_enforce_list = cc.pandas_convert(test_series.data, to="UNRegion", enforce_list=True)

    # Check that the Series are equal
    assert_series_equal(convert_enforce_list, pandas_enforce_list)

    # -- Test the exclude_prefix option --

    # Convert version
    convert_exclude_prefix = pd.Series(
        cc.convert(test_series.data, to="name", exclude_prefix=["without", "excluding"]),
        index=test_series.index,
        name="data",
    )

    # pandas_convert version
    pandas_exclude_prefix = cc.pandas_convert(test_series.data, to="name", exclude_prefix=["without", "excluding"])

    # Check that the Series are equal
    assert_series_equal(convert_exclude_prefix, pandas_exclude_prefix)


def test_pandas_convert_single_unique_value():
    """A series with only one (multiple matching) unique value."""
    cc = coco.CountryConverter()
    res = cc.pandas_convert(pd.Series(["Austria Germany"] * 3), to="ISO3")
    assert res.tolist() == [["AUT", "DEU"]] * 3
    res = cc.pandas_convert(pd.Series(["Austria Germany"] * 2), to="ISO3", enforce_list=True)
    assert res.tolist() == [["AUT", "DEU"]] * 2
    assert cc.pandas_convert(pd.Series(["Austria"] * 2), to="ISO3").tolist() == ["AUT"] * 2
    assert cc.pandas_convert(pd.Series(["Austria"] * 2), to="ISO3", enforce_list=True).tolist() == [["AUT"]] * 2
    assert cc.pandas_convert(pd.Series(["xyz"] * 2), to="ISO3").tolist() == ["not found"] * 2
    assert cc.pandas_convert(pd.Series(["Austria"]), to="UNcode").tolist() == [40]


def test_CC41_output():
    """Test CC41 classification outputs."""
    cc = coco.CountryConverter()
    cs = cc.CC41.CC41.unique()
    assert len(cs) == 41
    assert "Rest of World" in cs
    assert "Great Britain and N.I." in cs


def test_BACI():
    """Test BACI country codes (CEPII country_codes_V202601.csv)."""
    cc = coco.CountryConverter()

    some_names = [
        "United Rep. of Tanzania",
        "Cape Verde",
        "Burma",
        "Iran (Islamic Republic of)",
        "Korea, Republic of",
        "Dem. People's Rep. of Korea",
        "Armenia",
    ]

    baci_codes = cc.convert(names=some_names, to="baci")
    isonumeric_codes = cc.convert(names=some_names, to="ISOnumeric")
    assert baci_codes == isonumeric_codes

    # BACI uses the Comtrade codes, not ISO numeric, for these (#162)
    names = ["France", "India", "Norway", "Switzerland", "USA", "Taiwan"]
    assert cc.convert(names, to="BACI") == [251, 699, 579, 757, 842, 490]
    assert cc.convert(names, to="baci") == [251, 699, 579, 757, 842, 490]
    assert cc.convert([251, 699, 579, 757, 842, 490], src="BACI", to="ISO3") == [
        "FRA",
        "IND",
        "NOR",
        "CHE",
        "USA",
        "TWN",
    ]
    # territories reported within another country have no own BACI code
    assert pd.isna(cc.convert("Puerto Rico", to="BACI"))
    assert pd.isna(cc.convert("Monaco", to="BACI"))
    assert cc.convert(250, src="BACI", to="ISO3") == "not found"
    # every code belongs to one country, so codes convert back unambiguously
    for include_obsolete in (False, True):
        codes = coco.CountryConverter(include_obsolete=include_obsolete).data.BACI.dropna()
        assert codes.is_unique


# BACI codes which differ from ISO numeric (Comtrade codes, BACI V202601)
BACI_NOT_ISONUMERIC = {
    "FRA": 251,  # France incl. Monaco
    "IND": 699,
    "NOR": 579,  # Norway incl. Svalbard and Jan Mayen
    "CHE": 757,  # Switzerland incl. Liechtenstein
    "USA": 842,  # USA incl. Puerto Rico and US Virgin Islands
    "TWN": 490,  # Other Asia, nes
    "UMI": 849,  # US Misc. Pacific Isds
}
# no BACI code: reported within another country, or not in BACI at all
BACI_EMPTY = {
    "ALA", "ATA", "BVT", "BA1", "CHI", "EAT", "EAZ", "ESH", "FRO", "GGY", "GLP", "GUF", "HMD",
    "IMN", "JEY", "LIE", "MAF", "MCO", "MTQ", "PRI", "REU", "SGS", "SJM", "VAT", "VIR", "XKX",
}  # fmt: skip


def test_BACI_full_column():
    """Every BACI code is ISO numeric, a Comtrade code or empty (#162)."""
    cc = coco.CountryConverter(include_obsolete=True)
    data = cc.data.set_index("ISO3")
    assert str(data.BACI.dtype) == "Int64"
    assert set(BACI_NOT_ISONUMERIC) | BACI_EMPTY <= set(data.index)
    for iso3, row in data.iterrows():
        if iso3 in BACI_NOT_ISONUMERIC:
            assert row.BACI == BACI_NOT_ISONUMERIC[iso3], iso3
            assert row.BACI != row.ISOnumeric, iso3
        elif iso3 in BACI_EMPTY:
            assert pd.isna(row.BACI), iso3
        else:
            assert row.BACI == row.ISOnumeric, iso3
    # obsolete countries keep their historical BACI codes
    assert data.loc["ANT", "BACI"] == 530
    assert data.loc["SUN", "BACI"] == 810
    assert len(data.BACI.dropna()) == len(data) - len(BACI_EMPTY)


def test_BACI_conversions():
    """BACI as source and target in the different conversion methods."""
    cc = coco.CountryConverter()

    # alias and column name, any case
    for to in ("BACI", "baci", "Baci"):
        assert cc.convert(["FRA", "DEU"], to=to) == [251, 276]
        assert pd.isna(cc.convert("PRI", to=to))
    for src in ("BACI", "baci"):
        assert cc.convert([251, "842", 276], src=src, to="ISO3") == ["FRA", "USA", "DEU"]
        assert cc.convert(490, src=src, to="name_short") == "Taiwan"
    # the ISO numeric codes which differ are not BACI codes
    assert cc.convert([250, 840, 630], src="BACI", to="ISO3") == ["not found"] * 3
    # integers as for the other numeric classifications
    assert isinstance(cc.convert("France", to="BACI"), int)

    # pandas_convert gives the same as convert
    ser = pd.Series(["France", "USA", "Taiwan", "France", "Austria"])
    assert cc.pandas_convert(ser, to="BACI").tolist() == [251, 842, 490, 251, 40]
    back = cc.pandas_convert(pd.Series([251, 842, 490]), src="BACI", to="ISO3")
    assert back.tolist() == ["FRA", "USA", "TWN"]

    # correspondence and membership style access
    corr = cc.get_correspondence_dict("ISO3", "BACI", replace_numeric=False)
    assert corr["FRA"] == [251]
    assert corr["CHE"] == [757]
    assert pd.isna(corr["LIE"][0])
    assert cc.BACIas("ISO3").set_index("ISO3").loc["USA", "BACI"] == 842

    # territories reported within another country have no own code
    assert all(pd.isna(v) for v in cc.convert(["Puerto Rico", "Monaco", "Liechtenstein"], to="BACI"))


def test_BACI_cli(capsys):
    """The command line uses the BACI column for --to baci."""
    _sysargv = sys.argv.copy()
    try:
        sys.argv = ["coco", "France", "USA", "Taiwan", "-t", "baci"]
        with pytest.raises(SystemExit):
            coco.main()
        out, _ = capsys.readouterr()
        assert out.split() == ["251", "842", "490"]
    finally:
        sys.argv = _sysargv


def test_UNIDO():
    """Test UNIDO country codes."""
    cc = coco.CountryConverter()

    some_names = [
        "United Rep. of Tanzania",
        "Cape Verde",
        "Burma",
        "Iran (Islamic Republic of)",
        "Korea, Republic of",
        "Dem. People's Rep. of Korea",
        "Armenia",
    ]

    unido_codes = cc.convert(names=some_names, to="unido")
    isonumeric_codes = cc.convert(names=some_names, to="ISOnumeric")
    assert unido_codes == isonumeric_codes


def test_EXIOBASE_hybrid_3():
    """Test EXIOBASE hybrid version 3 codes."""
    cc = coco.CountryConverter()

    some_names = [
        "United Rep. of Tanzania",
        "Cape Verde",
        "Burma",
        "Iran (Islamic Republic of)",
        "Korea, Republic of",
        "Dem. People's Rep. of Korea",
        "Armenia",
    ]

    exio3_codes = cc.convert(names=some_names, to="EXIO3")
    exio3_hybrid_codes = cc.convert(names=some_names, to="exio_hybrid_3")
    exio3_hybrid_consequential_codes = cc.convert(names=some_names, to="exio_hybrid_3_cons")
    assert exio3_codes == exio3_hybrid_codes
    assert exio3_codes == exio3_hybrid_consequential_codes


def test_GEOnumeric():
    """Test GEO numeric country codes."""
    cc = coco.CountryConverter()
    geo_numeric = cc.GEOnumeric.GEOnumeric
    iso2 = cc.convert(names=geo_numeric, src="GEOnumeric", to="ISO2")
    assert ("not found" in (iso2)) is False
    # Eurostat Geonomenclature codes
    assert cc.convert(["FIN", "REU", "FRO", "CHE", "ZAF"], to="GEOnumeric") == [32, 372, 41, 39, 388]
    assert cc.convert("32", src="GEOnumeric", to="ISO3") == "FIN"


def test_fifa_ioc_mapping():
    """Test that FIFA codes match IOC codes except for known differences."""
    cc = coco.CountryConverter()

    # Known differences between IOC and FIFA codes
    ioc_to_fifa_differences = {
        "ANT": "ATG",  # Antigua and Barbuda
        "BAR": "BRB",  # Barbados
        "BRN": "BHR",  # Bahrain
        "BIZ": "BLZ",  # Belize
        "BUR": "BFA",  # Burkina Faso
        "IVB": "VGB",  # British Virgin Islands
        "CAF": "CTA",  # Central African Republic
        "ESA": "SLV",  # El Salvador
        "GEQ": "EQG",  # Equatorial Guinea
        "GBS": "GNB",  # Guinea-Bissau
        "INA": "IDN",  # Indonesia
        "IRI": "IRN",  # Iran
        "LAT": "LVA",  # Latvia
        "LBA": "LBY",  # Libya
        "MAW": "MWI",  # Malawi
        "MGL": "MNG",  # Mongolia
        "NGR": "NGA",  # Nigeria
        "SLO": "SVN",  # Slovenia
        "SUD": "SDN",  # Sudan
        "TTO": "TRI",  # Trinidad and Tobago
        "GBR": "ENG",  # UK uses England code in FIFA
        "ISV": "VIR",  # US Virgin Islands
    }

    # Additional FIFA entities without IOC codes
    fifa_only_codes = {"AIA", "CUW", "FRO", "GIB", "GUM", "MAC", "MSR", "NCL", "TCA"}

    # Get IOC and FIFA data using column accessors
    ioc_data = cc.IOC.set_index("name_short")["IOC"]
    fifa_data = cc.FIFA.set_index("name_short")["FIFA"]

    mismatches = []

    # Check countries that exist in both IOC and FIFA
    common_countries = ioc_data.index.intersection(fifa_data.index)

    for country in common_countries:
        ioc_code = ioc_data[country]
        fifa_code = fifa_data[country]

        # Check if this is a known difference
        if ioc_code in ioc_to_fifa_differences:
            expected_fifa = ioc_to_fifa_differences[ioc_code]
            if fifa_code != expected_fifa:
                mismatches.append(f"{country}: IOC={ioc_code}, FIFA={fifa_code}, expected FIFA={expected_fifa}")
        else:
            # Should match exactly
            if ioc_code != fifa_code:
                mismatches.append(f"{country}: IOC={ioc_code}, FIFA={fifa_code} (should match)")

    # Check FIFA-only codes exist in data
    fifa_codes_set = set(fifa_data.values)
    for fifa_only in fifa_only_codes:
        if fifa_only not in fifa_codes_set:
            mismatches.append(f"Missing FIFA-only code: {fifa_only}")

    # Report any mismatches
    if mismatches:
        error_msg = "FIFA-IOC mapping mismatches found:\n" + "\n".join(mismatches)
        pytest.fail(error_msg)

    # check Switzerland
    assert cc.convert("Switzerland", to="IOC") == "SUI", "Switzerland IOC code should be SUI"


def test_logging_accessibility(caplog):
    """Test that the logging module is accessible as documented."""
    # Test that logging module is accessible
    assert hasattr(coco, "logging"), "coco.logging should be accessible"

    # Test that we can get the logger as documented in README
    coco_logger = coco.logging.getLogger("country_converter")
    assert coco_logger is not None, "coco.logging.getLogger() should return a logger"

    # Test that it's the standard logging module
    assert coco.logging is logging, "coco.logging should be the standard logging module"

    # Test that we can configure logging level as documented
    original_level = coco_logger.level
    root_level = logging.getLogger().level
    try:
        coco_logger.setLevel(logging.ERROR)
        assert coco_logger.level == logging.ERROR, "Should be able to set logger level"
        caplog.clear()
        coco.convert("asdf")
        logging.getLogger("some_app").warning("app warning")
        msgs = [r.getMessage() for r in caplog.records]
        # silences coco only, not the root logger of the application
        assert "app warning" in msgs
        assert not any("not found" in m for m in msgs)
        assert logging.getLogger().level == root_level
    finally:
        coco_logger.setLevel(original_level)


def test_iso2_with_obsolete_countries():
    """Obsolete countries without ISO2 code do not match every name."""
    cc_obs = coco.CountryConverter(include_obsolete=True)
    assert cc_obs.convert("DE", src="ISO2", to="ISO3") == "DEU"
    assert cc_obs.convert("DE", to="ISO3") == "DEU"
    assert cc_obs.convert("XX", src="ISO2", to="ISO3") == "not found"
    assert cc_obs.convert(["UK", "gb", "EL", "GR", "B1"], to="ISO3") == ["GBR", "GBR", "GRC", "GRC", "BA1"]
    assert "ISO2" in cc_obs.valid_country_classifications
    # empty ISO2 codes are kept in the data
    assert cc_obs.convert("CHI", src="ISO3", to="ISO2") == ""


def test_iso2_lookup_falls_back_to_regex():
    """ISO2 entries other than codes are searched as regular expressions."""
    add = pd.DataFrame(
        {
            "name_short": ["Wirtland"],
            "name_official": ["Wirtland"],
            "regex": ["wirtland"],
            "ISO2": ["W"],
            "ISO3": ["WIR"],
        }
    )
    cc = coco.CountryConverter(additional_data=add)
    assert cc._iso2_lookup is None
    assert cc.convert("WI", src="ISO2", to="ISO3") == "WIR"
    assert cc.convert("DE", src="ISO2", to="ISO3") == "DEU"


def test_src_columns_with_dots():
    """Values with a dot are compared in full, numbers of float columns without decimals."""
    cc = coco.CountryConverter()
    assert cc.convert("St. Lucia", src="name_short", to="ISO3") == "LCA"
    assert cc.convert("Micronesia, Fed. Sts.", src="name_short", to="ISO3") == "FSM"
    assert cc.convert("St", src="name_short", to="ISO3") == "not found"
    assert cc.convert("Great Britain and N.I.", src="CC41", to="ISO3") == "GBR"
    assert cc.convert(["at", "DE"], src="ccTLD", to="ISO3") == ["AUT", "DEU"]
    # float column (GWcode) and nullable integer column (UNcode)
    assert cc.convert([2, "2"], src="GWcode", to="ISO3") == ["USA", "USA"]
    assert cc.convert(40, src="UNcode", to="ISO3") == "AUT"
    # NumPy floats in an object column
    cc.data["years"] = pd.Series([np.float32(1961.0)] * len(cc.data), dtype="object")
    assert len(cc.convert("1961", src="years", to="ISO3")) == len(cc.data)


def test_missing_values_are_not_matched():
    """Missing values in the data do not match "nan", "<NA>" or empty names."""
    cc = coco.CountryConverter(include_obsolete=True)
    for src in ["GWcode", "OECD", "UNcode", "EU", "BACI", "UNregion", "name_short"]:
        for name in ["nan", "NaN", "<NA>", ""]:
            assert cc.convert(name, src=src) == "not found", (src, name)
    assert cc.pandas_convert(pd.Series([40, pd.NA], dtype="Int64"), src="UNcode").tolist() == ["AUT", "not found"]
    assert cc.pandas_convert(pd.Series(["2", np.nan]), src="GWcode").tolist() == ["USA", "not found"]
    # values which look like missing values are still found
    assert cc.convert("na", src="ccTLD") == "NAM"
    assert cc.convert("NA", src="ISO2") == "NAM"
    assert len(cc.convert("1961", src="OECD")) == len(cc.data[cc.data.OECD == 1961])


def test_lookup_of_names_with_diacritics():
    """Name columns with diacritics use the lookup table and give the regex results."""
    cc = coco.CountryConverter()
    assert cc._lookup_table("name_short")[2]
    assert cc._lookup_table("name_official")[2]
    assert cc.convert(["aland islands", "Åland Islands", "TÜRKIYE", "Turkey", "turkiye"], src="name_short") == [
        "not found",
        "ALA",
        "TUR",
        "not found",
        "not found",
    ]
    assert cc.convert("ÅLAND ISLANDS", src="name_short", to="ISO2") == "AX"
    # with a character re matches with an ASCII letter (long s) the regex is used
    cc.data.loc[cc.data.ISO3 == "RUS", "name_short"] = "Ru\u017f\u017fia"
    assert not cc._lookup_table("name_short")[2]
    assert cc.convert(["russia", "RUSSIA", "Ru\u017f\u017fia"], src="name_short") == ["RUS", "RUS", "RUS"]
    # '$' of the regex also matches before a final newline
    cc.data.loc[cc.data.ISO3 == "AUT", "name_short"] = "Austria\n"
    assert cc.convert("austria", src="name_short") == "AUT"


def test_lookup_follows_changed_data():
    """Changes of cc.data are used by the next conversion."""
    cc = coco.CountryConverter()
    assert cc.convert("Austria", to="ISO3") == "AUT"
    cc.data["NewClass"] = cc.data["ISO3"].str.lower()
    assert "NewClass" in cc.valid_class
    assert cc.convert("Austria", to="newclass") == "aut"
    cc.data = cc.data.rename(columns={"NewClass": "Other"})
    assert cc.convert("Austria", to="other") == "aut"
    with pytest.raises(KeyError):
        cc.convert("Austria", to="NewClass")
    cc.valid_class.append("not a column")
    assert "not a column" not in cc.valid_class
    assert cc.convert("DEU", src="ISO3", to="ISO2") == "DE"
    cc.data.loc[cc.data.ISO3 == "DEU", "ISO3"] = "XYZ"
    assert cc.convert(["DEU", "XYZ"], src="ISO3", to="ISO2") == ["not found", "DE"]
    # the default data is read once, each converter gets its own copy
    assert coco.CountryConverter().convert("DEU", src="ISO3", to="ISO2") == "DE"


def test_regexes_without_leading_dotstar():
    """Removing a leading '.*' from the regexes does not change the matches."""
    from country_converter.country_converter import _compile_regex, _top_level_branches

    cc = coco.CountryConverter(include_obsolete=True)
    names = [
        *cc.data.name_short,
        *cc.data.name_official,
        "",
        "x",
        "United Kingdom of\nGreat Britain",
        "Chinese Taipei",
        "Repubblica Italiana",
        "Korea, DPR",
        "Czech Rep.",
        "Tanzania:Zanzibar",
        "the old\nformosa",
    ]
    assert len(cc.data.regex) == len(cc.regexes)
    for pattern, compiled in zip(cc.data.regex, cc.regexes):  # noqa: B905
        original = re.compile(pattern, re.IGNORECASE)
        assert [bool(original.search(n)) for n in names] == [bool(compiled.search(n)) for n in names], pattern
        branches = _top_level_branches(compiled.pattern)
        assert not any(b.startswith(".*") and not b.startswith(".*?") for b in branches), pattern
    assert _compile_regex(".*?a").pattern == ".*?a"
    assert _compile_regex(".*(a|b)").pattern == "(a|b)"
    # only the alternatives at the top level, not in groups or character classes
    assert _compile_regex("a|.*b|.*?c").pattern == "a|b|.*?c"
    assert _compile_regex("x(a|.*b)").pattern == "x(a|.*b)"
    assert _compile_regex(r"[|]|\|.*a|[]|.*]|.*b").pattern == r"[|]|\|.*a|[]|.*]|b"


def test_pandas_convert_missing_target_values():
    """pandas_convert gives the same as convert for missing values in the target."""
    cc = coco.CountryConverter()
    names = ["China", "Germany", "Puerto Rico", "xyz"]
    for not_found in ["not found", None]:
        expected = cc.convert(names, to="OECD", not_found=not_found)
        result = cc.pandas_convert(pd.Series(names), to="OECD", not_found=not_found).tolist()
        assert [pd.isna(v) for v in result] == [pd.isna(v) for v in expected]
        assert [v for v in result if not pd.isna(v)] == [v for v in expected if not pd.isna(v)]
    assert pd.isna(cc.pandas_convert(pd.Series(["Puerto Rico"]), to="BACI")).all()


def test_pandas_convert_nullable_missing_input():
    """Missing values in a nullable Series are not found, as with other dtypes."""
    cc = coco.CountryConverter()
    for series in [
        pd.Series([40, pd.NA, 276], dtype="Int64"),
        pd.Series(["40", pd.NA, "276"], dtype="string"),
        pd.Series(["AUT", None, "DEU"], dtype="category"),
        pd.Series(["AUT", None, "DEU"], dtype="object"),
    ]:
        assert cc.pandas_convert(series, to="ISO3").tolist() == ["AUT", "not found", "DEU"]
        assert cc.pandas_convert(series, to="ISO3", not_found="").tolist() == ["AUT", "", "DEU"]
        assert cc.pandas_convert(series, to="ISO3", enforce_list=True).tolist() == [["AUT"], ["not found"], ["DEU"]]
        assert cc.pandas_convert(series, to="ISO3", not_found="", enforce_list=True).tolist() == [
            ["AUT"],
            [""],
            ["DEU"],
        ]
        assert cc.pandas_convert(series, to="OECD").tolist() == [1961, "not found", 1961]


def test_correspondence_dict_edge_cases():
    """get_correspondence_dict for the same classification and numeric classA with replace_nan."""
    cc = coco.CountryConverter()
    assert cc.get_correspondence_dict("ISO3", "ISO3")["AUT"] == ["AUT"]
    assert cc.get_correspondence_dict("APEC", "APEC") == {"APEC": ["APEC"]}
    oecd = cc.get_correspondence_dict("OECD", "ISO3", replace_nan="NonOECD")
    assert "CHN" in oecd["NonOECD"]
    assert "AUT" in oecd[1961]
    eu = cc.get_correspondence_dict("EU27", "ISO3", replace_nan="NonEU")
    assert "AUT" in eu["EU27"]
    assert "CHE" in eu["NonEU"]
    # numeric classA with numeric classB keeps the values of classA
    assert cc.get_correspondence_dict("UNcode", "OECD")[40] == ["OECD"]


def test_match_with_multiple_regex_matches():
    """A name matching several regexes is not reported as not found."""
    assert coco.match(["Austria Germany"], ["Austria"]) == {"Austria Germany": "Austria"}
    assert coco.match(["Austria Germany"], ["Austria", "Germany"]) == {"Austria Germany": ["Austria", "Germany"]}


def test_not_found_empty_string():
    """not_found is used unless it is None, also for '' or 0."""
    cc = coco.CountryConverter()
    assert cc.convert("xyz", not_found="") == ""
    assert cc.convert("xyz", not_found=0) == 0
    assert cc.convert("xyz", not_found=None) == "xyz"
    assert cc.pandas_convert(pd.Series(["xyz", "AT"]), not_found="").tolist() == ["", "AUT"]
    assert coco.match(["xyz"], ["Austria"], not_found="") == {"xyz": ""}


def test_exclude_prefix_variants():
    """'excl.' and upper case prefixes are excluded, an empty list excludes nothing."""
    cc = coco.CountryConverter()
    assert cc.convert("China excl. Hong Kong") == "CHN"
    assert cc.convert("China WITHOUT Hong Kong") == "CHN"
    assert cc.convert("China Excluding Hong Kong") == "CHN"
    assert cc.convert("China excluding Hong Kong") == "CHN"
    assert cc.convert("Austria", exclude_prefix=[]) == "AUT"
    # without excluding, the China regex does not match "China ... Hong Kong"
    assert cc.convert("China excluding Hong Kong", exclude_prefix=[]) == "HKG"


def test_numpy_integer_input():
    """NumPy integers are accepted as single names."""
    cc = coco.CountryConverter()
    assert cc.convert(np.int64(40)) == "AUT"
    assert cc.convert(np.int32(40), to="ISO2") == "AT"


def test_agg_conc_empty():
    """agg_conc with an empty list of countries."""
    assert coco.agg_conc([], ["EU"], as_dataframe=False) == OrderedDict()
    assert coco.agg_conc([], ["EU"]).empty


def test_cli_classification_with_alias(capsys):
    """The command line validates the target of a classification."""
    _sysargv = sys.argv.copy()
    try:
        sys.argv = ["coco", "EU27", "-t", "iso3"]
        with pytest.raises(SystemExit):
            coco.main()
        out, _ = capsys.readouterr()
        assert "AUT" in out.split()
    finally:
        sys.argv = _sysargv


def test_IEA_v2025():
    """Test the IEA v2025 classification."""
    cc = coco.CountryConverter()
    assert cc.convert(["Germany", "China", "Austria"], to="IEA_v2025") == ["GERMANY", "CHINA", "AUSTRIA"]
    assert cc.convert("GERMANY", src="IEA_v2025", to="ISO3") == "DEU"
    # the previous IEA classification is unchanged
    assert cc.convert("China", to="IEA") == "People's Republic of China"


def test_valid_country_classifications():
    """Classifications with one entry per country, aggregations are not included."""
    for include_obsolete in (False, True):
        valid = coco.CountryConverter(include_obsolete=include_obsolete).valid_country_classifications
        assert {"ISO2", "ISO3", "name_short", "UNcode", "BACI"} <= set(valid)
        assert not {"EU28", "continent", "OECD", "obsolete"} & set(valid)


def test_correspondence_dict_restrict():
    """get_correspondence_dict with a restricted data sheet."""
    cc = coco.CountryConverter()
    early = cc.get_correspondence_dict("ISO3", "OECD", restrict=cc.data.OECD < 1970)
    assert early["AUT"] == ["OECD"]
    assert "KOR" not in early


#### RUN PYTEST USING THE BELLOW CODE
# python -m pytest tests\test_functionality.py
# run the PYTEST BLACK test: python -m pytest -vv --black tests\test_functionality.py
###New Update
