"""Проверки на малых учебных данных. Сетевые запросы не выполняются."""

import json
import unittest

import update


STAMP = "2025-04-01T00:00:00+00:00"


def sample(ticker, date="2025-03-01", value=101, fetched=STAMP):
    return update.row(ticker, date, value, 100, 99, 110, value-100, value-100,
                      ticker == "MAL3", fetched)


class QuotesTest(unittest.TestCase):
    def test_missing_script_and_wrong_currency(self):
        with self.assertRaises(ValueError):
            update.parse_page("<title>Blocked</title>", "MAL3")
        item = {"name": {"symbol": "MAL3"}, "price": {"currency": "CNY"},
                "base": {"path": "/commodities/aluminum", "isActive": True}}
        state = {"commodityStore": {"instrument": item}}
        page = json.dumps({"props": {"pageProps": {"state": state}}})
        with self.assertRaises(ValueError):
            update.parse_page(f'<script id="__NEXT_DATA__">{page}</script>', "MAL3")

    def test_invalid_quote(self):
        with self.assertRaises(ValueError):
            sample("MAL3", value=120)
        with self.assertRaises(ValueError):
            update.row("MAL3", "2025-03-01", 101, 100, 99, 102, 1, -1, True, STAMP)

    def test_cache_survives_outage(self):
        def offline(*args):
            raise ValueError("HTTP 403")

        old = [sample(t) for t in update.INSTRUMENTS]
        rows, warnings = update.refresh(old, offline)
        self.assertEqual(rows, old)
        self.assertTrue(warnings)
        with self.assertRaises(ValueError):
            update.refresh([], offline)

    def test_merge_and_archive(self):
        def incoming(ticker, history=False):
            latest = sample(ticker, value=102, fetched="2025-04-02T00:00:00+00:00")
            return latest, [sample(ticker, "2025-02-28")] if history else []

        rows, warnings = update.refresh([sample(t) for t in update.INSTRUMENTS], incoming)
        self.assertFalse(warnings)
        self.assertEqual(len(rows), 3)
        self.assertEqual([r["price"] for r in rows], [101,102,102])
        self.assertFalse(rows[-1]["active"])
        self.assertEqual(update.refresh(rows, incoming)[0], rows)

    def test_stale_response(self):
        def old_page(ticker, history=False):
            return sample(ticker, date="2025-02-19"), []

        old = [sample(t) for t in update.INSTRUMENTS]
        rows, warnings = update.refresh(old, old_page)
        self.assertEqual(rows, old)
        self.assertTrue(warnings)

    def test_historical_change(self):
        candles = [
            {"time": 1735689600000, "close": 100},
            {"time": 1735776000000, "close": 98, "low": 97, "high": 100, "open": 99},
        ]
        data = {"timeFrame": "Daily", "candles": candles}
        row, = update.series(data, sample("MAL3"), STAMP)
        self.assertEqual((row["date"], row["pct"]), ("2025-01-02", -2))
        candles.append(candles[-1])
        with self.assertRaises(ValueError):
            update.series(data, sample("MAL3"), STAMP)


if __name__ == "__main__":
    unittest.main()
