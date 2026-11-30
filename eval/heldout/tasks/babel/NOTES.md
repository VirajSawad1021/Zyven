# Notes

Covered number formatting and parsing (`format_decimal`, `parse_decimal`, `format_currency`), date and time formatting (`format_date`, `format_timedelta`), list formatting (`format_list`), unit formatting (`format_unit`), official language lookup (`get_official_languages`), locale parsing/display names (`Locale.parse`), and plural rules (`PluralRule`).

A timezone-name task was dropped because the installed environment lacks the timezone database needed to resolve named zones, making its answer dependent on machine data. The replacement currency-formatting task uses fixed inputs.
