# Changelog

## Unreleased

### Fixes

- "Southern Africa" and "Other Southern Africa" (region names, e.g. in the Energy Institute Statistical Review of World Energy) no longer match South Africa. "South Africa", "S. Africa", "Republic of South Africa" and "Southern African Customs Union" still do
- "Western Sub-Saharan Africa" (region name in the Global Burden of Disease data) no longer matches Western Sahara
- Pakistan is only matched as Bangladesh if "East" is next to it ("East Pakistan", "Pakistan, East"). The World Bank region "Middle East, North Africa, Afghanistan & Pakistan" gave Bangladesh, as did "East and West Pakistan" in UN Comtrade

## 1.4 - 20261212

### Classifications

- added IEA v2025 classification (#174)
- added Factiva (Dow Jones) region codes, taken from Dow Jones' MIT-licensed factiva-analytics-python repository (#175, by belisards)

### Performance

- `convert` indexes the country data once per call instead of once per name (#177, by Simon van Lierde)
- the default country data is read once per session, and classification shortcuts (e.g. `cc.EU28`, `cc.EU28as`) are built lazily on first access
- `ISO2`, `ISO3`, numeric, and text columns (including name columns with diacritics such as `name_short` and `name_official`) use dictionary lookups kept between calls while the data is unchanged; the target column is indexed as a Series and column names are cached while unchanged
- redundant leading `.*` prefixes are removed from country regexes (including top-level alternatives such as Taiwan and Italy) when compiling, eliminating quadratic backtracking on long strings
- combined speedups over 1.3.2 with identical results: `CountryConverter()` initialization ~11× faster, single `convert` calls ~20× faster, regex matching ~23× faster, and batch `ISO2`/`ISO3`/`name_short` conversions hundreds to over 1,000× faster

### Fixes

- the ISO 3166 short name "Congo (the)" now matches CG (fixes #166)
- fixed reading the country data with pandas 3.1, where the ISO2 code of Namibia ("NA") became a missing value (#179, fixes #180)
- logging module accessible as `coco.logging` (#171)
- fixed `get_correspondence_dict` (and the `coco UN`/`coco OECD` command line calls) for numeric classifications (UN, EURO, OECD with pandas 3) given as classA
- `convert` returns nan for missing values in integer classifications (e.g. Kosovo to UNcode, most countries to EURO) with pandas < 3, as it already did with pandas 3, instead of raising a TypeError
- `pandas_convert` failed with a ValueError for a series with a single unique value matching several countries
- the `M49` alias for UNcode was never recognised (a `M49` column in additional data still takes precedence)
- the warning about more than one regular expression match is logged once per name instead of once per remaining regex
- command line: the help text and README now state the actual default target (name_short); fixed typos in the help text; calling `coco` without arguments no longer prints an empty line after the help
- Bulgaria adopted the euro on 2026-01-01 (EURO: 2026)
- GWcode: Czechia 316, Vietnam 816 and Yemen 678 instead of the codes of the predecessor states (Czechoslovakia, Republic of Vietnam, Yemen People's Republic)
- FIFA: Equatorial Guinea EQG (was EDQ), Barbados BRB and Sudan SDN (were the IOC codes BAR and SUD)
- UNregion: Nauru is in Micronesia (was Polynesia), as in UN M49
- Schengen: added Croatia (member since 2023), Bulgaria and Romania (members since 2025), removed the Faroe Islands and Greenland (not part of the Schengen area)
- GEOnumeric: Finland 32 (was 31) and Réunion 372 (was 371), as in the Eurostat Geonomenclature (#165, by Albert Osei-Owusu)
- Scotland, Wales and Northern Ireland are matched as United Kingdom (#160, by Karko93, fixes #157); New South Wales, Prince of Wales Island and Nova Scotia do not match. Free text with another country and a place there named Scotland or Wales (e.g. "Wales, Alaska, United States") now gives two matches, as "New England, United States" already did
- BACI: own column with the BACI country codes (CEPII, version 202601) instead of an alias for ISOnumeric. BACI uses the Comtrade codes for France (251), India (699), Norway (579), Switzerland (757) and the USA (842), Taiwan is 490 (Other Asia, nes), US Minor Outlying Islands 849, and territories which BACI reports within another country (e.g. Puerto Rico, Monaco, Liechtenstein) are empty (fixes #162)
- United Kingdom: "gb"/"gbr" only matches when no letter is directly next to it (GB, GBR, GB_ENG, GB-SCT, en_GB, GBR2010), not within words such as Lyngby, Rugby or Gbarnga. Codes written together with other letters, e.g. UKGB, GBNI, GBLON or enGB, no longer match the United Kingdom (fixes #144)
- the warnings of `convert` start with "country_converter:" and quote the name, so an empty name shows as `country_converter: '' not found in regex` (fixes #178)
- README: the logging example silenced the root logger (and with that all warnings of the calling program); it now uses the `country_converter` logger (#178)
- with `include_obsolete=True`, the obsolete countries without ISO2 code (Channel Islands, Tanganjika, Zanzibar) matched every ISO2 code (e.g. "DE" gave ['CHI', 'DEU', 'EAT', 'EAZ']), and ISO2 was missing in `valid_country_classifications`
- `convert` with `src` set to a text classification cut the values at the first dot, so e.g. "St. Lucia" (name_short) or "Great Britain and N.I." (CC41) were not found and "St" matched six countries
- `pandas_convert` gives a missing value (as `convert`) instead of the `not_found` value for countries without an entry in the target classification (e.g. China to OECD, Puerto Rico to BACI). Missing values in the series still give the `not_found` value (also with `enforce_list=True`), including for nullable dtypes (Int64, Float64) and categorical series with `not_found=''` (which failed with a ValueError)
- `convert` with `src` set to a classification matched the countries without a value in it for the names "nan" (e.g. "nan" with src="OECD" gave all non-OECD countries) or "<NA>" (UNcode), and the empty name in UNregion; this also applied to missing values in `pandas_convert` with `src` set. Missing values and empty strings in the data now match no name
- `convert` with `src` set to a column with NumPy floats in an object column (e.g. added data) compares the numbers without decimals, as for float columns
- `get_correspondence_dict` failed for the same classification as classA and classB, and with `replace_nan` for a numeric classA with pandas 3
- `match` reported a name matching several regular expressions as not found in list_b
- `not_found` values '' or 0 were replaced by the input name; only None keeps the input name, as documented
- the default `exclude_prefix` also excludes after "excl." and is case insensitive ("China excl. Hong Kong" and "China WITHOUT Hong Kong" gave HKG); `exclude_prefix=[]` excluded everything
- `convert` accepts NumPy integers, `agg_conc` an empty list of countries, and the command line aliases for the target of a classification (`coco EU27 -t iso3`)

### Development

- set minimum python version to 3.10
- added CI tests for python 3.14 and 3.15
- require jupyterlab 4 for development (jupyterlab 3 does not install on newer Pythons)
- `poe fulltest` now fails on test and lint errors; fixed lint issues
- license given as SPDX expression (`GPL-3.0-only`) in `pyproject.toml`, as the license table is deprecated in setuptools; removed the obsolete `setup.py`
- the source distribution now includes the test data files and the changelog, so the test suite runs from the sdist
- documentation: fixed broken links (build badge, UN members, Eurostat glossary), typos, wrong defaults in docstrings, added EURO to the list of classifications, removed stale references in AGENTS.md and CONTRIBUTING.md, removed commented-out code
- CI: updated GitHub actions to Node 24 versions; the PyPI release workflow checks that the release tag matches the package version
- documentation: the regular expressions match country names anywhere in the string and are not meant for city names or free text (#144); `convert` from an aggregated classification gives one entry per country (#153, #168); `pandas_convert` returns the series unchanged if `src` and `to` are the same (#163)
- tests: fixed assertions which always passed (EU group sizes, classification shortcuts, iterable inputs, single regex matches); added tests for IEA_v2025, `valid_country_classifications` and `restrict`
- mypy runs without errors (`ignore_missing_imports`); environment.yml lists ruff and poethepoet instead of black and isort; the PyPI release workflow runs when a release is published (not when a draft is created)

## 1.3.2 - 20251022

### Classifications

- added Council of Europe classification
- added diacritics in naming (by Janosch Peters)

### Documentation

- we have a logo

## 1.3.1

### Classifications

- added FIFA country codes

### Development

- switch to uv based development environment
- switch to ruff for linting
- update pyproject.toml with new dependencies


## 1.3 - 20241115

### Classifications

- added BACI - BACI: International Trade Database at the Product-Level (by @mabudz)
- added UNIDO - UNIDO INDSTAT database (by @mabudz)
- added EXIOBASE hybrid 3 classification (by @mabudz)
- added EXIOBASE hybrid 3 consequential classification (by @mabudz)
- added GEOnumeric GEO numerical codes (also used in Prodcom) (by @mabudz)
- fixed some spellings

### Development

- set minimum python version to 3.9
- added CI tests for up to 3.13

## 1.2 - 20231212

### Classifications

- added IOC classification (by @Azrael3000)
- added 7 continents classification (by @marthhoi)
- assigned Heard Island and McDonald Islands to Antarctica 

## 1.1.1 - 20231110

### Development

- fix pypi uploader
- fix version numbering

## 1.1 - 20231110

### Development

- removed htmlcov
- fixed numerical position warning

### Classifications

- Added CC41 common classification (by @hazimhussein) 
- Correct spelling "Faeroe Islands" to "Faroe Islands" #145 (by @jpatokal)
- Added country code for Kosovo (by @jimmy927)
- Added Carribian Netherlands/Bonaire (by @jimmy927)
- Switched short name of Czech Republic to Czechia
- Added EL to the ISO2 codes for Greece 
- Allow Guiana/Guiyana in most cases when given British/Dutch/French prefix
- Allow Gabun/Gabon
- Allow Botsuana/Botswana
- Allow England for UK


## 1.0.0

### Classifications

- fix Myanmar UN region (#125) [by Alan Orth]
- add missing MESSAGE R11 regions [by Advait]
- added Croatia to the Euro list [by PeterMaxwell]


### Development

- droped 3.6 support, added tests for 3.10 and 3.11
- fixed github workflow
- change repository from github.com/konstantinstadler to github.com/IndEcol
- Add build-system requirements and isort configuration to pyproject.toml [by Mike Taves]


## 0.8.0


### Classifications

- added Costa Rica as new OECD member (2021), fix #118 
- added GWCodes, https://www.tandfonline.com/doi/abs/10.1080/03050629908434958
- added ccTLD (country top-level domains) via @plotski  
- updated EEA (remove UK, Switzerland)
- rename Turkey to Türkiye

### Bug fixes

- fix UN M.49 names 


### Development

- added pandas-convert (via @jim-rivera) for faster conversion of pandas series


## 0.7.7 - 20220805


### Bug fixes

- ISO2 did return the regex for GB|UK - fix #113


## 0.7.6 - 20220802

### Breaking

- additional data must specify ISO2 (necessary for regex matching in ISO2)


### Classifications

- added DACcode (pull request by @jm-rivera)

### Bug fixes

- N Korea matches North Korea - fix #95

### Development

- All rst files (readme, changelog, etc. format changed to markdown
- ISO2 column accepts regex - fix #92


## 0.7.5 - 20220802

### Classifications

-   Changed name from Republic of Turkey to Republic of Türkiye (see
    <https://en.wikipedia.org/wiki/Turkey> ).
-   Changed Macedonia to North Macedonia (following the Prespa
    agreement: <https://en.wikipedia.org/wiki/Prespa_agreement>).

### Bug Fixes

-   Escape characters in country names to allow for names with special
    symbols (brackets) in regex (#101)
-   Updated regex of India to exclude Bassas Da India (#111)

### Development

-   Minimum required version of Black is 22.3.0

## 0.7.4 - 20211118

### Classifications

-   added IEA classification (by @Kajwan\]

### Development

-   changed development environment to python 3.9
-   change github actions testing to development -\> production for
    multiple os
-   added link to example script on how to parse data for adding a new
    classification:
    <https://gist.github.com/konstantinstadler/dc3583a4674a39def0d4611c095eb788>

## 0.7.3 - 20210409

### Classifications

-   added GBDcode (numerical Global Burden of Disease codes)

### Bug Fixes

-   Update for regex for several regions which erroneous matched
    countries (solves #86)
-   CLI help fix (solves #81)
-   Added HKSAR for Hong Kong, N.Korea for North Korea and some Macaou
    tests (solves #84)
-   Fixed for pandas Series inputs (solves #54)
-   Fixed aggregation concordance (solves #82)
-   Indiana does not match India

### Development

-   functionality for testing regions which should not match
-   handle pandas future regex warning
-   moved from travis to github actions for CI testing
-   restructured tests and added test for consistent CHANGELOG - module
    version

## 0.7.2 - 20210127

### Classifications

-   added FAOcode (numerical FAO code)

### API

-   added CountryConverter().valid_country_classifications which gives
    all country classifications (without any aggregation like continents
    or models)

### Bug Fixes

-   French Guyana resettled to America (was Africa before) (fixes #76)
-   D.P.R of Korea resolves to North Korea (fixes #79)

## 0.7.1 - 20201014

### Classifications

-   added 2020 OECD membership for Colombia

### Misc

-   changed the description for installing from conda forge
-   updated contributing.rst
-   explained logging settings in the readme

## 0.7.0 - 20200925

### Breaking

-   removed support for python 3.5
-   minimum pandas version = 1.0
-   The classifications for the EU are now based on names (EU27, EU15,
    ...) - the years have been removed (Brexit had made this necessary).
-   The output of the class level attributes and methods for the
    classifications (e.g. coco.OECD or coco.EXIO3as()) has changed
-   The standard output of the command line changed from ISO3 to short
    names, pass --to=ISO3 for the previous behaviour

### Classifications

-   Added EU12, EU15, EU25, EU27_2007, EU28 and EU27 classification.
    This follows the names as explained here
    <https://ec.europa.eu/eurostat/statistics-explained/index.php/Glossary:EU_enlargements>
-   The classification EU is linked to EU27 (thus status after Brexit)
-   The classification UN is a shortcut for UNmember
-   Added IAM IMAGE and REMIND classifications
-   Added EEA, for now including UK as it is still in place
-   Added Schengen region classification
-   Updated Lithuania OECD membership
-   fixed Ireland, UK, US regex problems - UK, GB and US are now
    included in the regex search term
-   changed official name of Macao to Macau

### Internals

-   Adding class level attributes for the shortcuts to the
    classifications is now automated
-   multiple bug and spelling fixes
-   using black and isort for the code style
-   logger used in the country_converter is named (based on module
    \_\_name\_\_)
-   re-established test coverage

## 0.6.7 - 20191011

-   fixed various country spellings

-   Calling the command line (coco) without arguments prints help
    message

-   Deprecated pandas methods (ix, read_table) replaced

-   CLI interface allows to  
    -   include obsolete countries (--include_obsolete, -i)
    -   restrict to only UN membersstates (--UNmember_only, -u)
    -   return classifications (e.g. coco OECD or coco EXIO1)

-   Extended classification helper

## 0.6.6 - 20180729

-   Added Cecilia2050 classification (merging pull request #36 (with
    some futher modifications)
-   Changing Swaziland to Eswatini, following the official name change
    in April 2018
    (<https://unterm.un.org/UNTERM/Display/Record/UNHQ/NA/01b637e1-1497-4825-b73d-e0114a7f4d22>
    …). Closes issue #35
-   Removed space from McDonald in "Heard and Mc Donald Islands" and
    updated offical name to "Territory of Heard Island and McDonald
    Islands". Closes issus #34.

## 0.6.5 - 20180309

Coco now includes as switch for including obsolete countries (off by
default), see
<https://github.com/konstantinstadler/country_converter#classification-schemes>

Further improved test coverage

## 0.6.4 - 20180308

Improved test coverage Changed ISO3 for Kosovo from KSV to XKV

## 0.6.3 - 20180105

Switched ROW in WIOD to RoW

## 0.6.2 - 20180105

Switched WIOD country names to upper case to fit the WIOD database case

## 0.6.1 - 20180102

Minor spelling fixes

## 0.6.0 - 20180102

Aggregation concordance building functionality with

> -   method get_correspondance_dict in CountryConverter
> -   function agg_conc which build concordance matrices in various
>     formats
> -   notebook tutorial

Include Eora(26) country codes

CountryConverter accepts a parameter only_UNmember to restrict the
concordances to UN member countries.

Fix and close Issue #28 (Wrong ISO3 code for Palestine) and #25
(Non-standard codes).

## 0.5.4 - 20170922

Corrected Palestine ISO3 code to PSE

## 0.5.3 - 20170811

Minor bugfixes with UN codes and regions.

Fixing issue 22 and 23

## 0.5.2 - 20170807

Changed Futuna and Sahara to Uppercase

## 0.5.1 - 20170803

Minor update, added the citation for the JOSS article.

## 0.5.0 - 20170802

This is the version after the review for publication in The Journal of
Open Source Software.

### Changed

> -   Renamed XXin methods to XXas. For example coco.EU27in('ISO3')
>     becomese coco.EU27as('ISO3')
> -   Some updates in README.rst (related software, badges, motivation)
> -   Added CONTRIBUTING.rst

## 0.4.0 - 20170622

This version is available at Zenodo at 10.5281/zenodo.838036 .

### Changed

> -   Added CHANGELOG
> -   Updated docstrings
> -   Account for cases where countries or regions are specified with
>     'exclude ...'
> -   Possibility to add custom countryfile for own mappings
> -   Not found value can be specified also in the CLI version
> -   Automatically detect input format (ISO2, ISO3, ISOnumeric)
> -   Change ISO3 for Romania from ROM to ROU (bugfix)
> -   Change ISO3 for Congo from COD to COG (bugfix)
> -   Updated readme and IPython notebook tutorial

## pre 0.4.0 - before 20170501

Initial versions, including CLI and matlab examples.
