"""Обновление котировок и подготовка локальной копии проекта Power BI."""

import argparse
import json
import math
import os
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from shutil import copytree, ignore_patterns
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
LOCAL = ROOT / ".local"
DATA = LOCAL / "quotes.json"
INSTRUMENTS = {
    "MAL3": ("aluminum", "USD"),
    "DPVc1": ("pvc-com-futures", "CNY"),
}
LIMIT = 30
HEADERS = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36",
}


class PageData(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.parts = []

    def handle_starttag(self, tag, attrs):
        if tag == "script" and dict(attrs).get("id") == "__NEXT_DATA__":
            self.inside = True

    def handle_data(self, data):
        if self.inside:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag == "script":
            self.inside = False


def parse_page(html, ticker):
    parser = PageData()
    parser.feed(html)
    if not parser.parts:
        raise ValueError("страница не содержит блока котировок")
    state = json.loads("".join(parser.parts))["props"]["pageProps"]["state"]
    item = state["commodityStore"]["instrument"]
    slug, currency = INSTRUMENTS[ticker]
    if (item["name"]["symbol"] != ticker or item["price"]["currency"] != currency
            or item["base"]["path"] != "/commodities/" + slug):
        raise ValueError("не совпадают инструмент, адрес или валюта")
    if not isinstance(item["base"]["isActive"], bool):
        raise ValueError("не определён статус инструмента")
    return item, state.get("historicalDataStore", {})


def day(milliseconds):
    value = datetime.fromtimestamp(int(milliseconds) / 1000, timezone.utc)
    if value.year < 2000 or value.date() > datetime.now(timezone.utc).date():
        raise ValueError("некорректная дата котировки")
    return value.date().isoformat()


def row(ticker, date, price, opened, low, high, change, pct, active, fetched):
    if not all(type(x) in (int, float) and math.isfinite(x)
               for x in (price, opened, low, high, change, pct)):
        raise ValueError("ожидалось числовое значение")
    if not (0 < low <= price <= high and low <= opened <= high):
        raise ValueError("цена вне дневного диапазона")
    if price <= change or abs(100 * change / (price - change) - pct) > 0.02:
        raise ValueError("изменение не согласуется с ценой")
    return dict(ticker=ticker, date=date, price=price, open=opened, low=low, high=high,
                change=round(change, 2), pct=round(pct, 2), active=active, fetched=fetched)


def quote(item, fetched):
    p = item["price"]
    return row(item["name"]["symbol"], day(p["lastUpdateTime"]), p["last"], p["open"],
               p["low"], p["high"], p["change"], p["changePcr"], item["base"]["isActive"], fetched)


def series(history, latest, fetched):
    if history.get("timeFrame") != "Daily":
        raise ValueError("нет дневной истории")
    candles = sorted(history["candles"], key=lambda x: x["time"])
    rows = []
    for prev, cur in zip(candles, candles[1:]):
        date = day(cur["time"])
        if date <= day(prev["time"]) or prev["close"] <= 0:
            raise ValueError("дубли дат или неверное закрытие")
        if date >= latest["date"]:
            continue
        diff = cur["close"] - prev["close"]
        rows.append(row(latest["ticker"], date, cur["close"], cur["open"], cur["low"],
                        cur["high"], diff, 100 * diff / prev["close"], latest["active"], fetched))
    return rows


def download(ticker, historical=False):
    slug = INSTRUMENTS[ticker][0] + ("-historical-data" if historical else "")
    errors = []
    # Сначала адрес из задания. На региональных страницах сверяем тот же тикер и валюту.
    for host in ("www", "ca", "uk"):
        url = f"https://{host}.investing.com/commodities/{slug}"
        try:
            with urlopen(Request(url, headers=HEADERS), timeout=20) as response:
                html = response.read(8_000_000).decode("utf-8")
            item, history = parse_page(html, ticker)
            timestamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
            latest = quote(item, timestamp)
            rows = series(history, latest, timestamp) if historical else []
            print(f"{ticker}  {latest['date']}  {latest['price']:,.2f}  {url}")
            return latest, rows
        except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
            errors.append(f"{host}: {exc}")
    raise ValueError(" / ".join(errors))


def saved_page(ticker, historical=False):
    slug = INSTRUMENTS[ticker][0] + ("-historical-data" if historical else "")
    path = ROOT / "input" / (slug + ".html")
    try:
        if path.stat().st_size > 10_000_000:
            raise ValueError("страница больше 10 МБ")
        item, history = parse_page(path.read_text(encoding="utf-8-sig"), ticker)
        saved = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
        latest = quote(item, saved)
        return latest, series(history, latest, saved) if historical else []
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        raise ValueError(f"{path.name}: {exc}") from exc


def refresh(old, fetch=download):
    result = []
    problems = []
    for ticker in INSTRUMENTS:
        cache = {r["date"]: r for r in old if r["ticker"] == ticker}
        latest = None
        try:
            latest, _ = fetch(ticker)
        except ValueError as exc:
            print(f"{ticker} — обзор недоступен ({exc}). Проверяю страницу истории.")
        if latest is None or latest["active"]:
            try:
                backup, history = fetch(ticker, True)
                if latest is None or (backup["date"], backup["fetched"]) > (latest["date"], latest["fetched"]):
                    latest = backup
                for r in history:
                    earlier = cache.get(r["date"])
                    if r["date"] < latest["date"] and (not earlier or r["fetched"] >= earlier["fetched"]):
                        cache[r["date"]] = r
                if latest["active"] and not history:
                    problems.append(f"{ticker} — страница не содержит истории за предыдущие дни.")
            except ValueError as exc:
                problems.append(f"{ticker} — история не обновлена ({exc})")
        if latest is None or (cache and (latest["date"], latest["fetched"]) <
                             (max(cache), cache[max(cache)]["fetched"])):
            problems.append(f"{ticker} — нет свежего ответа. Сохранены предыдущие значения.")
        else:
            if not latest["active"]:
                cache.clear()
            cache[latest["date"]] = latest
        if not cache:
            raise ValueError(f"Нет котировки {ticker}. Файл не заменён.")
        result.extend(cache[d] for d in sorted(cache)[-LIMIT:])
    return result, problems


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", dir=path.parent, suffix=".tmp", delete=False, encoding="utf-8") as tmp:
        json.dump(value, tmp, ensure_ascii=False, indent=2, allow_nan=False)
    os.replace(tmp.name, path)


def prepare_project():
    dest = LOCAL / "report"
    template = ROOT / "powerbi"
    if not dest.exists():
        copytree(template, dest, ignore=ignore_patterns(".pbi"))
    model = dest / "Prices.SemanticModel" / "model.bim"
    db = json.loads(model.read_text(encoding="utf-8-sig"))
    param = next(e for e in db["model"]["expressions"] if e["name"] == "ФайлКотировок")
    value = '"' + str(DATA).replace("#(", "#(#)(") + '" meta [IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]'
    if param["expression"] != value:
        param["expression"] = value
        save_json(model, db)
    return dest / "Prices.pbip"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--open", action="store_true", help="Открыть проект в Power BI Desktop")
    parser.add_argument("--html", action="store_true", help="Прочитать сохранённые страницы из input")
    args = parser.parse_args()
    try:
        old = json.loads(DATA.read_text(encoding="utf-8")) if DATA.exists() else []
        prices, warnings = refresh(old, saved_page if args.html else download)
        save_json(DATA, prices)
        print(f"Сохранено строк: {len(prices)}. Файл: {DATA}")
        for message in warnings:
            print("Внимание!", message)
        project = prepare_project()
        if args.open and os.name == "nt":
            os.startfile(project)
        print("В Power BI нажмите «Главная» → «Обновить».")
        return 2 if warnings else 0
    except (OSError, KeyError, TypeError, ValueError, StopIteration) as exc:
        print("Не удалось подготовить данные или проект.", exc)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
