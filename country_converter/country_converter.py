"""country_converter - Classification converter for countries."""

import argparse
import io
import logging
import os
import re
import sys
from collections import OrderedDict

import numpy as np
import pandas as pd
from pandas._libs.parsers import STR_NA_VALUES

from country_converter.version import __version__

COUNTRY_DATA_FILE = os.path.join(os.path.split(os.path.abspath(__file__))[0], "country_data.tsv")

log = logging.getLogger(__name__)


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
            _not_found_entry = name_a if not not_found else not_found
            name_dict_a[name_a].append(_not_found_entry)
            if not enforce_sublist:
                name_dict_a[name_a] = name_dict_a[name_a][0]
            continue

        if len(match_dict_a[name_a]) > 1:
            log.warning(f"Multiple matches for name {name_a} in list_a")

        for match_case in match_dict_a[name_a]:
            b_matches = 0
            for name_b in list_b:
                if match_case.search(name_b):
                    b_matches += 1
                    name_dict_a[name_a].append(name_b)

        if b_matches == 0:
            log.warning(f"Could not find any correspondence for {name_a} in list_b")
            _not_found_entry = name_a if not not_found else not_found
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
        self.regexes = [re.compile(entry, re.IGNORECASE) for entry in self.data.regex]
        self.iso2_regexes = [re.compile(entry, re.IGNORECASE) for entry in self.data.ISO2]

        # the following section adds shortcuts to all classifications to the
        # class.
        def fun_provider(df, datacol):
            def fun_provided(to):
                ret = df.loc[:, [to, datacol]].dropna()
                if to in ["ISO2", "ISO3"]:
                    ret.loc[:, to] = (
                        ret.loc[:, to].str.split("|").apply(lambda x: "".join(c for c in x[0] if c.isalnum()))
                    )
                return ret

            return fun_provided

        for col in self.data.columns:
            self.__setattr__(col, self.data.loc[:, ["name_short", col]].dropna())
            self.__setattr__(col + "as", fun_provider(self.data, col))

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
            Default: ['excl\\w.*', 'without', 'w/o'])

        Returns
        -------
        list or str, depending on enforce_list

        A name in an aggregated classification (e.g. an EXIOBASE rest of
        the world region or a continent) matches all countries in it, and
        the result has one entry per country, including repeated values.
        Use get_correspondence_dict for the mapping between classifications.

        """
        if exclude_prefix is None:
            exclude_prefix = ["excl\\w.*", "without", "w/o"]

        if not isinstance(names, (str, int)):
            try:
                names = list(names)
            except TypeError as e:
                raise TypeError("Input names must be coercible to list") from e
            names = [str(n) for n in names]
        else:
            names = [str(names)]

        outlist = names.copy()

        to = [self._validate_input_para(to, self.data.columns.tolist())]

        exclude_split = {name: self._separate_exclude_cases(name, exclude_prefix) for name in names}

        # Look up the target column once. Indexing the DataFrame for every name took
        # most of the run time.
        to_values = self.data[to].to_numpy()
        match_cols = {}

        # Only check src when there are names, so an empty list still returns [].
        if src is not None and names:
            src = self._validate_input_para(src, self.data.columns.tolist())

        for ind_names, current_name in enumerate(names):
            spec_name = exclude_split[current_name]["clean_name"]

            src_format = self._get_input_format_from_name(spec_name) if src is None else src

            if src_format.lower() in ["regex", "iso2"]:
                result_list = []
                if src_format.lower() == "iso2":
                    regexes = self.iso2_regexes
                elif src_format.lower() == "regex":
                    regexes = self.regexes
                for ind_regex, ccregex in enumerate(regexes):
                    if ccregex.search(spec_name):
                        result_list.append(to_values[ind_regex][0])
                if len(result_list) > 1:
                    log.warning(f"country_converter: more than one regular expression match for {spec_name!r}")

            else:
                if src_format not in match_cols:
                    cleaned = self.data[src_format].astype(str).str.replace("\\..*", "", regex=True)
                    # Comparing lower-cased strings matches the old regex only for plain
                    # ASCII without newlines. With IGNORECASE, re also reads the long s
                    # (U+017F) as "s" and the dotted capital I (U+0130) as "i", and
                    # str.lower() doesn't, so other text keeps the regex.
                    plain = cleaned.map(lambda v: not isinstance(v, str) or (v.isascii() and "\n" not in v)).all()
                    match_cols[src_format] = (cleaned, cleaned.str.lower().to_numpy(), plain)
                cleaned, lowered, plain = match_cols[src_format]
                if plain and spec_name.isascii():
                    mask = lowered == spec_name.lower()
                else:
                    mask = cleaned.str.contains(
                        "^" + re.escape(spec_name) + "$", flags=re.IGNORECASE, na=False
                    ).to_numpy()
                result_list = [etr[0] for etr in to_values[mask]]

            if len(result_list) == 0:
                log.warning(f"country_converter: {spec_name!r} not found in {src_format}")
                _fillin = not_found or spec_name
                outlist[ind_names] = [_fillin] if enforce_list else _fillin
            else:
                outlist[ind_names] = []
                for etr in result_list:
                    if to[0].lower() in ["iso2", "iso3"]:
                        # remove regex characters from output
                        etr = "".join(c for c in etr.split("|")[0] if c.isalnum()).upper()

                    try:
                        conv_etr = int(etr)
                    except ValueError:
                        conv_etr = etr
                    except TypeError:
                        # missing value in a nullable integer column (pd.NA
                        # with pandas < 3), return nan as for float columns
                        if not (pd.api.types.is_scalar(etr) and pd.isna(etr)):
                            raise
                        conv_etr = np.float64("nan")
                    outlist[ind_names].append(conv_etr)

                if len(outlist[ind_names]) == 1 and enforce_list is False:
                    outlist[ind_names] = outlist[ind_names][0]

        if (len(outlist) == 1) and not enforce_list:
            return outlist[0]
        else:
            return outlist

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
            Default: ['excl\\w.*', 'without', 'w/o'])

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

        return series.map(mapping).fillna(series if not_found is None else not_found)

    @property
    def valid_class(self):
        """Valid strings for the converter."""
        return list(self.data.columns)

    @property
    def valid_country_classifications(self):
        """All classifications available for countries without any aggregation."""
        return [
            cname
            for cname in self.data.columns
            if not (self.data[cname].dropna().duplicated().any() or cname == "obsolete")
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
        if restrict is None:
            df_corr = self.data.loc[:, [classA, classB]].copy()
        else:
            df_corr = self.data[restrict].loc[:, [classA, classB]].copy()

        if replace_nan:
            df_corr.loc[:, classA] = df_corr.loc[:, classA].fillna(replace_nan)

        if replace_numeric:
            if df_corr[classB].dtype.kind in "bifc":
                df_corr = df_corr.astype("object")
                df_corr.loc[~df_corr[classB].isna(), classB] = classB
                df_corr.loc[df_corr[classB].isna(), classB] = None
            if df_corr[classA].dtype.kind in "bifc":
                # numeric (e.g. Int64) columns can not hold the column name
                df_corr[classA] = df_corr[classA].astype("object")
                df_corr.loc[~df_corr[classA].isna(), classA] = classA
                df_corr.loc[df_corr[classA].isna(), classA] = None

        result = df_corr.groupby(classA).agg(lambda x: list(x.unique())).to_dict()[classB]

        return result

    def _validate_input_para(self, para, column_names):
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
        lower_case_valid_class = [et.lower() for et in self.valid_class]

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
            validated_para = self.valid_class[lower_case_valid_class.index(para.lower())]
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
            res = coco.get_correspondence_dict(name, args.to)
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
