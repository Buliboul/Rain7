import unittest
from datetime import datetime

from core.data_processing import (
    precipitation_trend,
    normalize_ecmwf_value,
    process_data,
)


class PrecipitationTrendTests(unittest.TestCase):
    def test_missing_data(self):
        self.assertEqual(precipitation_trend([]), "missing")
        self.assertEqual(precipitation_trend([0] * 5), "missing")
        self.assertEqual(precipitation_trend([0, 0, None, None, None, None, 0, 0]), "missing")

    def test_dry_and_stable(self):
        self.assertEqual(precipitation_trend([0] * 24), "dry")
        self.assertEqual(precipitation_trend([2] * 24), "stable")
        self.assertEqual(precipitation_trend([1.8, 2.0, 2.2] * 8), "stable")

    def test_gradual_directional_changes(self):
        gradual_up = [float(value) for value in range(8)]
        gradual_down = list(reversed(gradual_up))
        self.assertIn(precipitation_trend(gradual_up), {"med_up", "strong_up", "small_up"})
        self.assertIn(precipitation_trend(gradual_down), {"med_down", "strong_down", "small_down"})

    def test_isolated_peak_is_reversal(self):
        peak = [0, 0, 0, 8, 0, 0, 0, 0]
        self.assertEqual(precipitation_trend(peak), "reversal_up_down")

    def test_multiple_events_are_volatile(self):
        events = [0, 6, 0, 6, 0, 6, 0, 6]
        self.assertEqual(precipitation_trend(events), "unpredictable")

    def test_missing_hours_do_not_create_adjacent_change(self):
        values = [0] * 6 + [None] + [6] * 17
        timestamps = [datetime(2026, 1, 1, hour) for hour in range(24)]
        trend = precipitation_trend(values, timestamps=timestamps)
        self.assertNotEqual(trend, "unpredictable")

    def test_four_segments_and_peak(self):
        values = [0] * 6 + [1] * 6 + [0.5] * 6 + [0] * 6
        timestamps = [datetime(2026, 1, 1, hour) for hour in range(24)]
        self.assertEqual(precipitation_trend(values, timestamps=timestamps), "reversal_up_down")

    def test_relative_variation_prevents_insignificant_fluctuation(self):
        values = [0, 0.03, 0, 0.03] * 6
        timestamps = [datetime(2026, 1, 1, hour) for hour in range(24)]
        self.assertEqual(precipitation_trend(values, timestamps=timestamps), "trace")

    def test_low_totals_are_not_classified_as_stable(self):
        timestamps = [datetime(2026, 1, 1, hour) for hour in range(24)]
        self.assertEqual(
            precipitation_trend([0] * 17 + [0.03, 0.03, 0.03, 0, 0, 0, 0], timestamps=timestamps),
            "trace",
        )

    def test_half_mm_short_event_is_significant_enough_for_stable(self):
        values = [0] * 11 + [0.17, 0.17, 0.16] + [0] * 10
        timestamps = [datetime(2026, 1, 1, hour) for hour in range(24)]
        self.assertEqual(precipitation_trend(values, timestamps=timestamps), "stable")

    def test_ecmwf_december_22_negative_artifacts(self):
        source = "open-meteo forecast ecmwf_ifs025"
        for value in (-0.07, -0.07, -0.07):
            normalized, raw, artifact = normalize_ecmwf_value(value, source)
            self.assertEqual(normalized, 0.0)
            self.assertEqual(raw, value)
            self.assertTrue(artifact)

        normalized, raw, artifact = normalize_ecmwf_value(-0.2, source)
        self.assertEqual(normalized, 0.0)
        self.assertEqual(raw, -0.2)
        self.assertTrue(artifact)

    def test_december_22_processes_and_reconciles(self):
        hours = [0.0] * 24
        for index in (8, 9, 10):
            hours[index] = -0.07
        forecast = {
            "daily": {
                "time": ["2026-12-22"],
                "precipitation_sum": [-0.2],
                "rain_sum": [0.0],
                "snowfall_sum": [0.0],
            },
            "hourly": {
                "time": [f"2026-12-22T{hour:02d}:00" for hour in range(24)],
                "precipitation": hours,
                "rain": [0.0] * 24,
                "snowfall": [0.0] * 24,
            },
        }
        data = process_data({}, forecast)
        day = data.forecast[next(iter(data.forecast))]
        self.assertEqual(day.precipitation_mm, 0.0)
        self.assertEqual(day.raw_precipitation_mm, -0.2)
        self.assertTrue(day.normalized_artifact)
        self.assertEqual(day.reconciliation, "consistent")
        day_hours = data.hourly[next(iter(data.hourly))]
        self.assertEqual([hour.precipitation_mm for hour in day_hours[8:11]], [0.0, 0.0, 0.0])
        self.assertEqual([hour.raw_precipitation_mm for hour in day_hours[8:11]], [-0.07, -0.07, -0.07])


if __name__ == "__main__":
    unittest.main()
