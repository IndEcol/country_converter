"""country_converter - Classification converter for countries."""

import argparse
import functools
import io
import logging
import os
import re
import sys
from collections import OrderedDict

import numpy as np
import pandas as pd

try:
    from pandas._libs.parsers import STR_NA_VALUES
except ImportError:  # pragma: no cover - private in pandas, the default NA values of pandas 3.1
    STR_NA_VALUES = {
        *("-1.#IND", "1.#QNAN", "1.#IND", "-1.#QNAN", "#N/A N/A", "#N/A", "N/A", "n/a", "NA", "<NA>"),
        *("#NA", "NULL", "null", "NaN", "-NaN", "nan", "-nan", "None", ""),
    }

from country_converter.version import __version__

COUNTRY_DATA_FILE = os.path.join(os.path.split(os.path.abspath(__file__))[0], "country_data.tsv")

# Default prefixes which exclude the rest of a name, e.g. "China excl. Hong Kong"
DEFAULT_EXCLUDE_PREFIX = ["(?i:excl[\\w.].*)", "(?i:without)", "(?i:w/o)"]

log = logging.getLogger(__name__)

# The non-ASCII characters which re.IGNORECASE matches with an ASCII letter
# (dotted capital I and dotless i, long s, Kelvin sign)
_ASCII_CASE_CHARS = frozenset("\u0130\u0131\u017f\u212a")

# The parsed default country data file, keyed by (modification time, size) of the file
_default_data_cache: dict[tuple[int, int], pd.DataFrame] = {}


@functools.lru_cache(maxsize=4096)
def _compile_regex(pattern):
    """Compile a country regex (case insensitive), cached across instances.

    A leading '.*' of the pattern, or of one of its top level alternatives
    ('a|.*b'), does not change which strings re.search finds, but makes the
    search scan the rest of the string from every position. It is therefore
    removed before compiling.
    """
    branches = _top_level_branches(pattern)
    for i, branch in enumerate(branches):
        if branch.startswith(".*") and not branch.startswith((".*?", ".*+")):
            branches[i] = branch[2:]
    return re.compile("|".join(branches), re.IGNORECASE)


def _top_level_branches(pattern):
    """Split a regex at the '|' outside of groups and character classes."""
    branches = []
    depth = 0
    start = 0
    i = 0
    while i < len(pattern):
        char = pattern[i]
        if char == "\\":
            i += 2
            continue
        if char == "[":
            # skip the character class, a ']' right after '[' or '[^' is a literal
            i += 1
            if i < len(pattern) and pattern[i] == "^":
                i += 1
            if i < len(pattern) and pattern[i] == "]":
                i += 1
            while i < len(pattern) and pattern[i] != "]":
                i += 2 if pattern[i] == "\\" else 1
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif char == "|" and depth == 0:
            branches.append(pattern[start:i])
            start = i + 1
        i += 1
    branches.append(pattern[start:])
    return branches


def _iso2_lookup_table(iso2_codes):
    """Build a dict lower case code -> row numbers for the ISO2 regexes.

    Returns None if a regex is not a plain code or an alternation of anchored
    codes (e.g. ^GB$|^UK$), then convert falls back to the regex search.
    """
    lookup = {}
    for row, entry in enumerate(iso2_codes):
        if not isinstance(entry, str) or entry == "":
            continue
        for part in entry.split("|"):
            anchored = part.startswith("^") and part.endswith("$")
            code = part[1:-1] if anchored else part
            if not (code.isascii() and code.isalnum()) or (not anchored and len(code) < 2):
                return None
            # a plain code is searched within the name, for a two letter name
            # only a two letter code can match, and then only if it is the same
            if anchored or len(code) == 2:
                rows = lookup.setdefault(code.lower(), [])
                if row not in rows:
                    rows.append(row)
    return lookup


def agg_conc(
    original_countries,
    aggregates,
    missing_countries="missing",
    merge_multiple_string="_&_",
    log_missing_countries=None,
    log_merge_multiple_strings=None,
    coco=None,
    as_dataframe="sparse",
    original_countries_class=None,
):
    """Build an aggregation concordance dict, vec or matrix.

    Parameters
    ----------
    original_countries: list or str
        List of countries to aggregated, also accepts and valid column name of
        CountryConverter.data (e.g. name_short, WIOD, ...)

    aggregates: list of dict or str
        List of aggregation information. This can either be dict mapping the
        names of 'original_countries' to aggregates, or a valid column name of
        CountryConverter.data Aggregation happens in order given in this
        parameter.  Thus, country assigned to an aggregate are not re-assigned
        by the following aggregation information.

    missing_countries: str, boolean, None
        Entry to fill in for countries in 'original_countries' which do not
        appear in 'aggregates'.  str: Use the given name for all missing
        countries True: Use the name in original_countries for missing
        countries False: Skip these countries None: Use None for these
        countries

    merge_multiple_string: str or None, optional
        If multiple correspondence entries are given in one of the aggregates
        join them with the given string (default: '_&_'.  To skip these entries,
        pass None.

    log_missing_countries: function, optional
        This function is called with country is country is in
        'original_countries' but missing in all 'aggregates'.
        For example, pass
        lambda x: logging.error('Country {} missing'.format(x))
        to log errors for such countries.  Default: do nothing

    log_merge_multiple_strings: function, optional
        Function to call for logging multiple strings, see
        log_missing_countries Default: do nothing

    coco: instance of CountryConverter, optional
        CountryConverter instance used for the conversion.  Pass a custom one
        if additional data is needed in addition to the custom country
        converter file.  If None (default), the bare CountryConverter is used

    as_dataframe: boolean or st, optional
        If False, output as OrderedDict.  If True or str, output as pandas
        dataframe.  If str and 'full', output as a full matrix, otherwise only
        two columns with the original and aggregated names are returned.

    original_countries_class: str, optional
        Valid column name of CountryConverter.data.  This parameter is needed
        if a list of countries is passed to 'original_countries' and strings
        corresponding to data in CountryConverter.data are used subsequently.
        Can be omitted otherwise.

    Returns
    -------
    OrderedDict or DataFrame (defined by 'as_dataframe')

    """
    if coco is None:
        coco = CountryConverter()

    if type(original_countries) is str:
        original_countries_class = original_countries_class or original_countries
        original_countries = coco.data[original_countries].to_numpy()
    elif len(original_countries) == 0:
        original_countries_class = original_countries_class or "name_short"
    else:
        original_countries_class = original_countries_class or coco._get_input_format_from_name(original_countries[0])

    if type(aggregates) is not list:
        aggregates = [aggregates]

    correspond = OrderedDict.fromkeys(original_countries)
    for agg in aggregates:
        if type(agg) is str:
            agg = coco.get_correspondence_dict(original_countries_class, agg)
        for country in original_countries:
            if correspond.get(country) is None:
                try:
                    entry = agg[country]
                except KeyError:
                    entry = None

                if type(entry) is list:
                    if 1 < len(entry):
                        if merge_multiple_string:
                            entry = merge_multiple_string.join([str(e) for e in entry])
                        else:
                            entry = None
                        if log_merge_multiple_strings:
                            log_merge_multiple_strings(country)
                    else:
                        entry = entry[0]
                        if pd.isna(entry):
                            entry = None

                correspond[country] = entry

    for country in original_countries:
        if correspond.get(country) is None:
            if missing_countries is True:
                correspond[country] = country
            elif missing_countries is False:
                del correspond[country]
            else:
                correspond[country] = missing_countries
            if log_missing_countries:
                log_missing_countries(country)

    if as_dataframe and not correspond:
        return pd.DataFrame(columns=["original", "aggregated"])
    if as_dataframe:
        correspond = pd.DataFrame.from_dict(correspond, orient="index").reset_index()
        correspond.columns = ["original", "aggregated"]
        if (type(as_dataframe) is str) and (as_dataframe[0].lower() == "f"):
            _co_list = correspond.original
            correspond["val"] = 1
            correspond = correspond.set_index(["original", "aggregated"]).unstack().fillna(0)["val"]
            correspond = correspond.loc[_co_list]

    return correspond


def match(
    list_a,
    list_b,
    not_found="not_found",
    enforce_sublist=False,
    country_data=COUNTRY_DATA_FILE,
    additional_data=None,
):
    """Match the country names given in two lists into a dictionary.

    This function matches names given in list_a to the one provided in list_b
    using regular expressions defined in country_data.

    Parameters
    ----------
    list_a : list
        Names of countries to identify
    list_b : list
        Master list of names for countries

    not_found : str, optional
        Fill in value for not found entries. If None, keep the input value
        (default: 'not_found')

    enforce_sublist : boolean, optional
        If True, all entries in both list are list.
        If False(default), only multiple matches are list, rest are strings

    country_data : Pandas DataFrame or path to data file (optional)
        This is by default set to COUNTRY_DATA_FILE - the standard (tested)
        country list for coco.

    additional_data: (list of) Pandas DataFrames or data files (optional)
         Additional data to include for a specific analysis.
         This must be given in the same format as specified in the
         country_data file. (utf-8 encoded tab separated data, same
         column headers in all files)

    Returns
    -------
    dict:
        A dictionary with a key for every entry in list_a. The value
        correspond to the matching entry in list_b if found. If there is
        a 1:1 correspondence, the value is a str (if enforce_sublist is False),
        otherwise multiple entries as list.

    """
    if isinstance(list_a, str):
        list_a = [list_a]
    if isinstance(list_b, str):
        list_b = [list_b]
    if isinstance(list_a, tuple):
        list_a = list(list_a)
    if isinstance(list_b, tuple):
        list_b = list(list_b)

    coco = CountryConverter(country_data, additional_data)

    name_dict_a = {}
    match_dict_a = {}

    for name_a in list_a:
        name_dict_a[name_a] = []
        match_dict_a[name_a] = []

        for regex in coco.regexes:
            if regex.search(name_a):
                match_dict_a[name_a].append(regex)

        if len(match_dict_a[name_a]) == 0:
            log.warning(f"Could not identify {name_a} in list_a")
            _not_found_entry = name_a if not_found is None else not_found
            name_dict_a[name_a].append(_not_found_entry)
            if not enforce_sublist:
                name_dict_a[name_a] = name_dict_a[name_a][0]
            continue

        if len(match_dict_a[name_a]) > 1:
            log.warning(f"Multiple matches for name {name_a} in list_a")

        b_matches = 0
        for match_case in match_dict_a[name_a]:
            for name_b in list_b:
                if match_case.search(name_b):
                    b_matches += 1
                    name_dict_a[name_a].append(name_b)

        if b_matches == 0:
            log.warning(f"Could not find any correspondence for {name_a} in list_b")
            _not_found_entry = name_a if not_found is None else not_found
            name_dict_a[name_a].append(_not_found_entry)

        if b_matches > 1:
            log.warning(f"Multiple matches for name {name_a} in list_b")

        if not enforce_sublist and (len(name_dict_a[name_a]) == 1):
            name_dict_a[name_a] = name_dict_a[name_a][0]

    return name_dict_a


def convert(*args, **kargs):
    """Call CountryConverter.convert() - a simple wrapper.

    Uses the same parameters. This function has the same performance as
    CountryConverter.convert for one call; for multiple calls it is better to
    instantiate a common CountryConverter (this avoid loading the source data
    file multiple times).

    Note
    ----
    A lot of the functionality can also be done directly in Pandas DataFrames.
    For example:
    cc = CountryConverter()
    names = ['USA', 'SWZ', 'PRI']
    cc.data[cc.data['ISO3'].isin(names)][['ISO2', 'continent']]

    Parameters
    ----------
    names : str or list like
        Countries in 'src' classification to convert to 'to' classification

    src : str, optional
        Source classification

    to : str, optional
        Output classification (valid str for an index of the
        country data file), default: ISO3

    enforce_list : boolean, optional
        If True, enforces the output to be list (if only one name was passed)
        or to be a list of lists (if multiple names were passed).  If False
        (default), the output will be a string (if only one name was passed) or
        a list of str and/or lists (str if a one to one matching, list
        otherwise).

    not_found : str, optional
        Fill in value for not found entries. If None, keep the input value
        (default: 'not found')

    country_data : Pandas DataFrame or path to data file (optional)
        This is by default set to COUNTRY_DATA_FILE - the standard (tested)
        country list for coco.

    additional_data: (list of) Pandas DataFrames or data files (optional)
         Additional data to include for a specific analysis.
         This must be given in the same format as specified in the
         country_data_file. (utf-8 encoded tab separated data, same
         column headers as in the general country data file)

    Returns
    -------
    list or str, depending on enforce_list

    """
    init = {
        "country_data": COUNTRY_DATA_FILE,
        "additional_data": None,
        "only_UNmember": False,
        "include_obsolete": False,
    }
    init.update({kk: kargs.get(kk) for kk in init if kk in kargs})
    coco = CountryConverter(**init)
    kargs = {kk: ii for kk, ii in kargs.items() if kk not in init}
    return coco.convert(*args, **kargs)


class CountryConverter:
    """Main class for converting countries.

    Attributes
    ----------
    data : Pandas DataFrame
        Raw data read from the country data file

    """

    @staticmethod
    def _separate_exclude_cases(name, exclude_prefix):
        """Split the excluded.

        Parameters
        ----------
        name : str
            Name of the country/region to convert.

        exclude_prefix : list of valid regex strings
            List of indicators which negate the subsequent country/region.
            These prefixes and everything following will not be converted.
            E.g. 'Asia excluding China' becomes 'Asia' and
            'China excluding Hong Kong' becomes 'China' prior to conversion


        Returns
        -------
        dict with
            'clean_name' : str
                as name without anything following exclude_prefix
            'excluded_countries' : list
                list of excluded countries

        """
        if not exclude_prefix:
            return {"clean_name": name, "excluded_countries": []}
        excluder = re.compile("|".join(exclude_prefix))
        split_entries = excluder.split(name)
        return {"clean_name": split_entries[0], "excluded_countries": split_entries[1:]}

    def __init__(
        self,
        country_data=COUNTRY_DATA_FILE,
        additional_data=None,
        only_UNmember=False,
        include_obsolete=False,
    ):
        """Init for the main class.

        Parameters
        ----------
        country_data : Pandas DataFrame or path to data file
            This is by default set to COUNTRY_DATA_FILE - the standard
            (tested) country list for coco.

        additional_data: (list of) Pandas DataFrames or data files
            Additional data to include for a specific analysis.
            This must be given in the same format as specified in the
            country_data file. (utf-8 encoded tab separated data, same
            column headers in all files)

        only_UNmember: boolean, optional
            If True, only load countries currently being UN members from
            the standard data file. If False (default) load the full list
            of countries. In this case, also countries currently not existing
            (USSR) or with overlapping territories are included.

        include_obsolete: boolean, optional
            If True, includes countries that have become obsolete. If
            False (default) only includes currently valid countries.

        """
        must_be_unique = ["name_short", "name_official", "regex"]

        must_be_string = (
            *must_be_unique,
            "ISO2",
            "ISO3",
            "continent",
            "UNregion",
            "EXIO1",
            "EXIO2",
            "EXIO3",
            "WIOD",
        )

        must_be_int = [
            "ISOnumeric",
            "UNcode",
            "FAOcode",
            "GBDcode",
            "EURO",
            "UN",
            "UNmember",
            "obsolete",
            "GEOnumeric",
            "BACI",
        ]

        def test_for_unique_names(df, data_name="passed dataframe", report_fun=log.error):
            for name_entry in must_be_unique:
                if df[name_entry].duplicated().any():
                    report_fun(f"Duplicated values in column {name_entry} of {data_name}")

        def data_loader(data):
            cache_key = None
            if isinstance(data, str) and os.path.abspath(data) == COUNTRY_DATA_FILE:
                stat = os.stat(COUNTRY_DATA_FILE)
                cache_key = (stat.st_mtime_ns, stat.st_size)
                if cache_key in _default_data_cache:
                    return _default_data_cache[cache_key].copy()
            if isinstance(data, pd.DataFrame):
                ret = data
                test_for_unique_names(data)
            else:
                data_name = data
                # The string columns are read verbatim (the ISO2 code of
                # Namibia is "NA", empty cells stay empty strings), all other
                # columns use the default pandas NA values. Since pandas 3.1
                # na_values also apply to the output of converters (GH 13302),
                # the NA values are therefore set per column, which requires
                # reading the header first.
                header_data = data
                if hasattr(data, "read"):
                    # separate buffers, pandas < 1.2 closes binary buffers after reading
                    content = data.read()
                    buffer = io.BytesIO if isinstance(content, bytes) else io.StringIO
                    header_data, data = buffer(content), buffer(content)
                columns = pd.read_csv(header_data, sep="\t", encoding="utf-8", nrows=0).columns
                ret = pd.read_csv(
                    data,
                    sep="\t",
                    encoding="utf-8",
                    converters=dict.fromkeys(must_be_string, str),
                    keep_default_na=False,
                    na_values={col: STR_NA_VALUES for col in columns if col not in must_be_string},
                )
                ret = ret.astype({col: "Int64" for col in ret.columns if col in must_be_int})
                test_for_unique_names(ret, data_name)
            if cache_key is not None:
                _default_data_cache.clear()
                _default_data_cache[cache_key] = ret.copy()
            return ret

        basic_df = data_loader(country_data)

        if only_UNmember:
            basic_df = basic_df.dropna(subset=["UNmember"])

        if not include_obsolete:
            basic_df = basic_df[basic_df.obsolete.isna()]

        if additional_data is None:
            additional_data = []
        if not isinstance(additional_data, list):
            additional_data = [additional_data]

        add_data = [data_loader(df) for df in additional_data]

        self.data = pd.concat([basic_df, *add_data], ignore_index=True, axis=0, sort=True)

        test_for_unique_names(self.data, data_name="merged data - keep last one", report_fun=log.warning)

        for name_entry in must_be_unique:
            self.data = self.data.drop_duplicates(subset=[name_entry], keep="last")

        self.data = self.data.reset_index(drop=True)
        self.regexes = [_compile_regex(entry) for entry in self.data.regex]
        # Empty ISO2 entries (e.g. obsolete countries without code) would match
        # every name, they are skipped (None)
        self.iso2_regexes = [
            _compile_regex(entry) if isinstance(entry, str) and entry != "" else None for entry in self.data.ISO2
        ]
        self._iso2_lookup = _iso2_lookup_table(self.data.ISO2)

    # Shortcuts to all classifications, e.g. cc.EU28 and cc.EU28as('ISO3'),
    # built on first access.
    def __getattr__(self, name):
        """Provide the classification shortcuts (cc.EU28, cc.EU28as)."""
        data = self.__dict__.get("data")
        if data is not None and not name.startswith("__"):
            if name in data.columns:
                value = data.loc[:, ["name_short", name]].dropna()
                self.__dict__[name] = value
                return value
            if name.endswith("as") and name[:-2] in data.columns:
                value = self._classification_as(data, name[:-2])
                self.__dict__[name] = value
                return value
        raise AttributeError(f"{type(self).__name__!r} object has no attribute {name!r}")

    def __dir__(self):
        """Include the classification shortcuts."""
        cols = [str(col) for col in self.__dict__.get("data", pd.DataFrame()).columns]
        return sorted({*super().__dir__(), *cols, *(col + "as" for col in cols)})

    @staticmethod
    def _classification_as(df, datacol):
        def fun_provided(to):
            ret = df.loc[:, [to, datacol]].dropna()
            if to in ["ISO2", "ISO3"]:
                ret.loc[:, to] = ret.loc[:, to].str.split("|").apply(lambda x: "".join(c for c in x[0] if c.isalnum()))
            return ret

        return fun_provided

    def convert(
        self,
        names,
        src=None,
        to="ISO3",
        enforce_list=False,
        not_found="not found",
        exclude_prefix=None,
    ):
        r"""Convert names from a list to another list.

        Note
        ----
        A lot of the functionality can also be done directly in Pandas
        DataFrames.
        For example:
        coco = CountryConverter()
        names = ['USA', 'SWZ', 'PRI']
        coco.data[coco.data['ISO3'].isin(names)][['ISO2', 'continent']]

        Parameters
        ----------
        names : str or list like
            Countries in 'src' classification to convert
            to 'to' classification

        src : str, optional
            Source classification. If None (default), each passed name is
            checked if it is a number (assuming ISOnumeric) or 2 (ISO2) or
            3 (ISO3) characters long; for longer names 'regex' is assumed.

        to : str, optional
            Output classification (valid index of the country_data file),
            default: ISO3

        enforce_list : boolean, optional
            If True, enforces the output to be list (if only one name was
            passed) or to be a list of lists (if multiple names were passed).
            If False (default), the output will be a string (if only one name
            was passed) or a list of str and/or lists (str if a one to one
            matching, list otherwise).

        not_found : str, optional
            Fill in value for none found entries. If None, keep the input value
            (default: 'not found')

        exclude_prefix : list of valid regex strings
            List of indicators which negate the subsequent country/region.
            These prefixes and everything following will not be converted.
            E.g. 'Asia excluding China' becomes 'Asia' and
            'China excluding Hong Kong' becomes 'China' prior to conversion
            Default: DEFAULT_EXCLUDE_PREFIX, i.e. 'excl...' (also 'excl.'),
            'without' and 'w/o', case insensitive)

        Returns
        -------
        list or str, depending on enforce_list

        A name in an aggregated classification (e.g. an EXIOBASE rest of
        the world region or a continent) matches all countries in it, and
        the result has one entry per country, including repeated values.
        Use get_correspondence_dict for the mapping between classifications.

        """
        if exclude_prefix is None:
            exclude_prefix = DEFAULT_EXCLUDE_PREFIX
        excluder = re.compile("|".join(exclude_prefix)) if exclude_prefix else None

        def _as_code(n):
            # float columns from CSV/pandas hold codes such as 2.0
            is_float = isinstance(n, (float, np.floating))
            return int(n) if is_float and float(n).is_integer() else n

        names = _as_code(names)
        if not isinstance(names, (str, int, np.integer)):
            try:
                names = list(names)
            except TypeError as e:
                raise TypeError("Input names must be coercible to list") from e
            names = [str(_as_code(n)) for n in names]
        else:
            names = [str(names)]

        outlist = names.copy()

        to = self._validate_input_para(to)
        to_iso = to.lower() in ["iso2", "iso3"]

        # Look up the target column once. Indexing the DataFrame for every name took
        # most of the run time.
        to_column = self.data[to]
        if isinstance(to_column, pd.DataFrame):
            # duplicated column name, use the first one
            to_column = to_column.iloc[:, 0]
        to_values = to_column.to_numpy()
        # per call caches: rows matching a (name, source), output value of a row,
        # and the lookup tables of the source columns
        matched_rows = {}
        out_values = {}
        match_cols = {}

        # Only check src when there are names, so an empty list still returns [].
        if src is not None and names:
            src = self._validate_input_para(src)

        for ind_names, current_name in enumerate(names):
            spec_name = excluder.split(current_name)[0] if excluder else current_name

            src_format = self._get_input_format_from_name(spec_name) if src is None else src

            key = (spec_name, src_format)
            if key not in matched_rows:
                matched_rows[key] = self._matching_rows(spec_name, src_format, match_cols)
            rows = matched_rows[key]

            if len(rows) > 1 and src_format.lower() in ["regex", "iso2"]:
                log.warning(f"country_converter: more than one regular expression match for {spec_name!r}")

            if len(rows) == 0:
                log.warning(f"country_converter: {spec_name!r} not found in {src_format}")
                _fillin = spec_name if not_found is None else not_found
                outlist[ind_names] = [_fillin] if enforce_list else _fillin
            else:
                outlist[ind_names] = []
                for row in rows:
                    if row not in out_values:
                        out_values[row] = self._output_value(to_values[row], to_iso)
                    outlist[ind_names].append(out_values[row])

                if len(outlist[ind_names]) == 1 and enforce_list is False:
                    outlist[ind_names] = outlist[ind_names][0]

        if (len(outlist) == 1) and not enforce_list:
            return outlist[0]
        else:
            return outlist

    def _matching_rows(self, spec_name, src_format, match_cols):
        """Return the row numbers of the data matching spec_name in src_format."""
        if src_format.lower() == "iso2":
            if self._iso2_lookup is not None and len(spec_name) == 2 and spec_name.isascii() and spec_name.isalnum():
                return self._iso2_lookup.get(spec_name.lower(), [])
            return [row for row, ccregex in enumerate(self.iso2_regexes) if ccregex and ccregex.search(spec_name)]
        if src_format.lower() == "regex":
            return [row for row, ccregex in enumerate(self.regexes) if ccregex.search(spec_name)]

        if src_format not in match_cols:
            match_cols[src_format] = self._lookup_table(src_format)
        cleaned, index, plain = match_cols[src_format]
        if plain and spec_name.isascii():
            return index.get(spec_name.lower(), [])
        mask = cleaned.str.contains("^" + re.escape(spec_name) + "$", flags=re.IGNORECASE, na=False).to_numpy()
        return np.flatnonzero(mask).tolist()

    def _lookup_table(self, src_format):
        """Return the cleaned values, a dict value -> rows and if all values are plain.

        The table is kept for further calls as long as the column is unchanged
        (cc.data can be changed by the user).
        """
        column = self.data[src_format]
        cache = self.__dict__.setdefault("_lookup_cache", {})
        cached = cache.get(src_format)
        if cached is not None and cached[0] is self.data and cached[1].equals(column):
            return cached[2]

        cleaned = column.map(self._lookup_value)
        # For an ASCII name, comparing lower-cased strings finds the same values
        # as the case-insensitive regex, as long as no value has a newline ('$'
        # also matches before a final newline) or one of the few characters re
        # matches with an ASCII letter (_ASCII_CASE_CHARS). Other non-ASCII
        # characters (e.g. in Türkiye) match neither way.
        plain = not any(isinstance(v, str) and ("\n" in v or not _ASCII_CASE_CHARS.isdisjoint(v)) for v in cleaned)
        index = {}
        for row, value in enumerate(cleaned):
            if isinstance(value, str):
                index.setdefault(value.lower(), []).append(row)
        cache[src_format] = (self.data, column.copy(), (cleaned, index, plain))
        return cleaned, index, plain

    @staticmethod
    def _lookup_value(value):
        """Return a value of the data as compared with the names in convert.

        Missing values and empty strings are None, they match no name (before,
        "nan" or "<NA>" matched all countries without a value). The numbers of
        float columns (e.g. 1961.0) are compared without the decimals.
        """
        if (pd.api.types.is_scalar(value) and pd.isna(value)) or (isinstance(value, str) and value == ""):
            return None
        if isinstance(value, (float, np.floating)):
            return re.sub("\\..*", "", str(value))
        return str(value)

    @staticmethod
    def _output_value(etr, to_iso):
        """Convert a value of the data to the output of convert."""
        if to_iso:
            # remove regex characters from output
            etr = "".join(c for c in etr.split("|")[0] if c.isalnum()).upper()
        try:
            return int(etr)
        except ValueError:
            return etr
        except TypeError:
            # missing value in a nullable integer column (pd.NA
            # with pandas < 3), return nan as for float columns
            if not (pd.api.types.is_scalar(etr) and pd.isna(etr)):
                raise
            return np.float64("nan")

    def pandas_convert(
        self,
        series: pd.Series,
        src=None,
        to="ISO3",
        enforce_list=False,
        not_found="not found",
        exclude_prefix=None,
    ):
        r"""Convert names from a Pandas Series to another Pandas Series.

        Using this method is faster than using the convert method when dealing with
        long Pandas Series. Depending on the size of the series, the performance increase
        can be very significant. The longer the series, the more significant the
        improvement. Note that if the series contains mostly unique values, more
        memory will be used, compared to the convert method.

        If `src` and `to` are the same string, the series is returned
        unchanged, without checking or normalising the values. To check or
        normalise codes, use src=None or the convert method.

        Parameters
        ----------
        series : pandas.Series
            Countries in 'src' classification to convert
            to 'to' classification.

        src : str, optional
            Source classification. If None (default), each passed name is
            checked if it is a number (assuming ISOnumeric) or 2 (ISO2) or
            3 (ISO3) characters long; for longer names 'regex' is assumed.

        to : str, optional
            Output classification (valid index of the country_data file),
            default: ISO3

        enforce_list : boolean, optional
            If True, enforces the output to be list (if only one name was
            passed) or to be a list of lists (if multiple names were passed).
            If False (default), the output will be a string (if only one name
            was passed) or a list of str and/or lists (str if a one to one
            matching, list otherwise).

        not_found : str, optional
            Fill in value for none found entries. If None, keep the input value
            (default: 'not found')

        exclude_prefix : list of valid regex strings
            List of indicators which negate the subsequent country/region.
            These prefixes and everything following will not be converted.
            E.g. 'Asia excluding China' becomes 'Asia' and
            'China excluding Hong Kong' becomes 'China' prior to conversion
            Default: DEFAULT_EXCLUDE_PREFIX, i.e. 'excl...' (also 'excl.'),
            'without' and 'w/o', case insensitive)

        Returns
        -------
        A Pandas Series containing list or str, depending on enforce_list

        """
        if not isinstance(series, pd.Series):
            raise TypeError("Input must be a Pandas Series")

        # if `src` and `to` are the same, return without changing anything.
        if src == to:
            return series

        # Get the unique values for mapping.
        s_unique = series.unique()

        converted = self.convert(
            names=s_unique,
            src=src,
            to=to,
            not_found=not_found,
            enforce_list=enforce_list,
            exclude_prefix=exclude_prefix,
        )
        # convert unpacks the result for a single name - wrap it again,
        # otherwise a multiple match (list) does not fit the index
        if len(s_unique) == 1 and not enforce_list:
            converted = [converted]

        # Create a correspondence dictionary
        mapping = pd.Series(converted, index=s_unique).to_dict()

        # every value of the series is in mapping, a missing value in the result
        # is a missing value in the target classification (as in convert).
        # Categorical.map unpacks a single-element list mapped from NaN to a scalar.
        to_map = series.astype("object") if enforce_list and isinstance(series.dtype, pd.CategoricalDtype) else series
        result = to_map.map(mapping)
        if not_found is not None:
            # pandas 2 does not map the missing values of nullable dtypes
            # (Int64, Float64), these are not found as with other dtypes
            unmapped = series.isna().to_numpy() & result.isna().to_numpy()
            if unmapped.any():
                result = result.astype("object")
                if enforce_list:
                    result = pd.Series(
                        [
                            [not_found] if is_unmapped else val
                            for val, is_unmapped in zip(result, unmapped, strict=True)
                        ],
                        index=result.index,
                        name=result.name,
                        dtype="object",
                    )
                else:
                    result = result.where(~unmapped, not_found)
        return result

    @property
    def valid_class(self):
        """Valid strings for the converter."""
        return list(self._column_names()[0])

    def _column_names(self):
        """Return the column names of the data and their lower case version.

        Listing the columns of the DataFrame took a large part of a single
        convert call. The lists are kept until the columns of cc.data change.
        """
        columns = self.data.columns
        cached = self.__dict__.get("_column_cache")
        if cached is None or cached[0] is not columns:
            names = list(columns)
            cached = (columns, names, [str(name).lower() for name in names])
            self.__dict__["_column_cache"] = cached
        return cached[1], cached[2]

    @property
    def valid_country_classifications(self):
        """All classifications available for countries without any aggregation."""
        return [
            cname
            for cname in self.data.columns
            if not (self.data[cname].replace("", np.nan).dropna().duplicated().any() or cname == "obsolete")
        ]

    def get_correspondence_dict(self, classA, classB, restrict=None, replace_numeric=True, replace_nan=None):
        """Return a correspondence between classification A and B as dict.

        Parameters
        ----------
        classA: str
            Valid classification (column name of data)

        classB: str
            Valid classification (column name of data).

        restrict: boolean vector of size cc.data, optional
            where cc is the name of the CountryConverter instance.  Used to
            restrict the data sheet if necessary.  E.g. to convert to countries
            which were OECD members before 1970 use
            cc.get_correspondence_dict('ISO3', 'OECD', restrict=cc.data.OECD <
            1970)

        replace_numeric: boolean, optional
            If True (default) replace numeric values with the column header.
            This can be used to get a correspondence to, for example, 'OECD'
            instead of to the OECD membership years. Set to False if the actual
            numbers are required (as for UNcode).

        replace_nan: value or string, optional
            String/Value to replace nan values in classA. If this string is
            given, the return dict will include a key based on 'replace_nan'.
            Otherwise (default), these entries are omitted.

        Returns
        -------
        dict with
            keys: based on classA
            items: list of corresponding entries in classB or None

        """
        data = self.data if restrict is None else self.data[restrict]
        # internal column names, classA and classB can be the same classification
        col_a, col_b = "classA", "classB"
        df_corr = pd.DataFrame({col_a: data[classA], col_b: data[classB]})

        def replace_with_name(col, name):
            # numeric (e.g. Int64) columns can not hold the column name
            values = df_corr[col].astype("object")
            values[~df_corr[col].isna()] = name
            values[df_corr[col].isna()] = None
            df_corr[col] = values

        if replace_nan:
            if df_corr[col_a].dtype.kind in "bifc":
                # numeric columns can not hold the string, the values of classA are kept
                df_corr[col_a] = df_corr[col_a].astype("object")
            df_corr[col_a] = df_corr[col_a].fillna(replace_nan)

        if replace_numeric:
            if df_corr[col_b].dtype.kind in "bifc":
                # the values of classA are kept (e.g. the UN codes for UNcode to OECD)
                df_corr[col_a] = df_corr[col_a].astype("object")
                replace_with_name(col_b, classB)
            elif df_corr[col_a].dtype.kind in "bifc":
                replace_with_name(col_a, classA)

        result = df_corr.groupby(col_a).agg(lambda x: list(x.unique())).to_dict()[col_b]

        return result

    def _validate_input_para(self, para, column_names=None):
        """Convert the input classification para to the correct df column name.

        Parameters
        ----------
        para : string
        column_names : list of strings

        Returns
        -------
        validated_para : string
            Converted to the case used in the country file
        """
        valid_class, lower_case_valid_class = self._column_names()

        alt_valid_names = {
            "name_short": ["short", "short_name", "name", "names"],
            "name_official": ["official", "long_name", "long"],
            "UNcode": ["un", "unnumeric"],
            "ISOnumeric": ["isocode", "unido"],
            "FAOcode": ["fao", "faonumeric"],
            "EXIO3": ["exio_hybrid_3", "exio_hybrid_3_cons"],
        }

        for item in alt_valid_names.items():
            if para.lower() in item[1]:
                para = item[0]

        # M49 is the UN code, unless there is a M49 column (e.g. in additional data)
        if para.lower() == "m49" and "m49" not in lower_case_valid_class:
            para = "UNcode"

        try:
            validated_para = valid_class[lower_case_valid_class.index(para.lower())]
        except ValueError as err:
            raise KeyError(f"{para} is not a valid country classification") from err

        return validated_para

    def _get_input_format_from_name(self, name):
        """Determine the input format based on the given country name.

        Parameters
        ----------
        name : string

        Returns
        -------
        string : valid input format
        """
        try:
            int(name)
            src_format = "ISOnumeric"
        except ValueError:
            if len(name) == 2:
                src_format = "ISO2"
            elif len(name) == 3:
                src_format = "ISO3"
            else:
                src_format = "regex"
        return src_format


def _parse_arg(valid_classifications):
    """Command line parser for coco.

    Parameters
    ----------
    valid_classifications: list
        Available classifications, used for checking input parameters.

    Returns
    -------
    args : ArgumentParser namespace
    """
    parser = argparse.ArgumentParser(
        description=(
            "The country converter (coco): a Python package for "
            "converting country names between "
            "different classification schemes. "
            f"Version: {__version__}"
        ),
        prog="coco",
        usage="%(prog)s names [--src SRC] [--to TO]",
    )

    parser.add_argument(
        "names",
        help=(
            "List of countries to convert "
            "(space separated, country names consisting of "
            "multiple words must be put in quotation marks). "
            "Possible classifications: "
            + ", ".join(valid_classifications)
            + '; NB: "long", "official" and "short" are '
            "provided "
            "as shortcuts for the names classifications.\n\n"
            "Most of the aggregated classifications (e.g. "
            '"EXIO1", "UN", "EU") can also be passed. This '
            "returns a list of countries included in the "
            "specific classification. When the parameter "
            '"to" is also specified, the correspondence '
            'of "src" to the given classification '
            "is returned."
        ),
        nargs="*",
    )
    parser.add_argument(
        "-s",
        "--src",
        "--source",
        "-f",
        "--from",
        help="Classification of the names given (default: inferred from names)",
    )
    parser.add_argument(
        "-t",
        "--to",
        help='Required classification of the passed names (default: "name_short")',
    )
    parser.add_argument(
        "-o",
        "--output_sep",
        "--sep",
        help=('Separator for output names (default: space), e.g. "," '),
    )
    parser.add_argument(
        "-i",
        "--include_obsolete",
        action="store_true",
        help=("Flag for including obsolete countries in the search"),
    )
    parser.add_argument(
        "-u",
        "--UNmember_only",
        action="store_true",
        help=("Flag for including only UN member states"),
    )
    parser.add_argument(
        "-n",
        "--not_found",
        default="not found",
        help=('Fill in value for none found entries. If "None" (string), keep the input value (default: not found)'),
    )
    parser.add_argument(
        "-a",
        "--additional_data",
        help=(
            "Data file with additional country data "
            "(same format as the original data file - "
            "utf-8 encoded tab separated data, same "
            "column headers as in the general country "
            "data file)"
        ),
    )

    args = parser.parse_args()
    if not args.names:
        parser.print_help()

    return args


def cli_output(conv_names, sep):
    """Provide cli_output - helper function."""
    pd.options.display.max_rows = len(str(conv_names))
    if type(conv_names) is pd.DataFrame:
        if len(conv_names.columns) == 1:
            conv_names = conv_names.iloc[:, 0].tolist()
        elif len(conv_names.columns) == 2:
            for row in conv_names.iterrows():
                print(str(row[1].iloc[0]) + sep + str(row[1].iloc[1]))
            return
    print(sep.join([str(etr) for etr in conv_names] if isinstance(conv_names, list) else [str(conv_names)]))


def main():
    """Use for command line call."""
    args = _parse_arg(CountryConverter().valid_class)
    if not args.names:
        sys.exit()

    args.output_sep = args.output_sep or " "
    args.src = args.src or None
    args.not_found = args.not_found if args.not_found != "None" else None
    args.to = args.to if args.to else "name_short"

    coco = CountryConverter(
        additional_data=args.additional_data,
        include_obsolete=args.include_obsolete,
        only_UNmember=args.UNmember_only,
    )

    if len(args.names) == 1:
        name = args.names[0]

        if name in coco.data.columns:
            res = coco.get_correspondence_dict(name, coco._validate_input_para(args.to, coco.data.columns))
            for k, v in res.items():
                if len(res.keys()) > 1:
                    print(k + ": ", end="")
                print(args.output_sep.join([str(etr) for etr in v]))
            sys.exit()

    converted_names = coco.convert(
        names=args.names,
        src=args.src,
        to=args.to,
        enforce_list=False,
        not_found=args.not_found,
    )

    cli_output(converted_names, args.output_sep)
    sys.exit()
