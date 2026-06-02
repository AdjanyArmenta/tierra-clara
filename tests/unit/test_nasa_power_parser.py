import pytest

from tierra_clara.infrastructure.nasa_power import _parse_response

_MERIDA = (20.97, -89.62)

_FULL_PAYLOAD = {
    "properties": {
        "parameter": {
            "ALLSKY_SFC_SW_DWN": {
                "JAN": 4.93, "FEB": 5.72, "MAR": 6.12,
                "APR": 6.21, "MAY": 6.04, "JUN": 5.71,
                "JUL": 5.44, "AUG": 5.62, "SEP": 5.52,
                "OCT": 5.25, "NOV": 4.87, "DEC": 4.63,
                "ANN": 5.51,
            }
        }
    }
}


def test_annual_ghi():
    result = _parse_response(_FULL_PAYLOAD, *_MERIDA)
    assert result.ghi_annual_kwh_m2_day == 5.51


def test_twelve_months_present():
    result = _parse_response(_FULL_PAYLOAD, *_MERIDA)
    assert set(result.ghi_monthly_kwh_m2_day.keys()) == {
        "JAN", "FEB", "MAR", "APR", "MAY", "JUN",
        "JUL", "AUG", "SEP", "OCT", "NOV", "DEC",
    }


def test_ann_excluded_from_monthly():
    result = _parse_response(_FULL_PAYLOAD, *_MERIDA)
    assert "ANN" not in result.ghi_monthly_kwh_m2_day


def test_coordinates_preserved():
    lat, lon = _MERIDA
    result = _parse_response(_FULL_PAYLOAD, lat, lon)
    assert result.latitude == lat
    assert result.longitude == lon


def test_raises_when_annual_is_fill_value():
    payload = {
        "properties": {
            "parameter": {
                "ALLSKY_SFC_SW_DWN": {
                    **{m: 5.0 for m in ["JAN","FEB","MAR","APR","MAY","JUN",
                                         "JUL","AUG","SEP","OCT","NOV","DEC"]},
                    "ANN": -999.0,
                }
            }
        }
    }
    with pytest.raises(ValueError, match="no annual GHI data"):
        _parse_response(payload, *_MERIDA)


def test_fill_value_months_excluded():
    payload = {
        "properties": {
            "parameter": {
                "ALLSKY_SFC_SW_DWN": {
                    "JAN": -999.0, "FEB": 5.72, "MAR": 6.12,
                    "APR": 6.21, "MAY": 6.04, "JUN": 5.71,
                    "JUL": 5.44, "AUG": 5.62, "SEP": 5.52,
                    "OCT": 5.25, "NOV": 4.87, "DEC": 4.63,
                    "ANN": 5.40,
                }
            }
        }
    }
    result = _parse_response(payload, *_MERIDA)
    assert "JAN" not in result.ghi_monthly_kwh_m2_day
    assert len(result.ghi_monthly_kwh_m2_day) == 11
