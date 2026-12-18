"""One-shot GitHub Actions collector. Records verified live readings or fails."""
import csv
import datetime as dt
import pathlib
import sys
import html
import re
import urllib.request

URLS = [
    "https://statewisebcast.dpgold.in:7768/VOTSBroadcastStreaming/Services/xml/GetLiveRateByTemplateID/dpgold",
    "https://www.dpgold.com/",
]

def fetch():
    problems = []
    for url in URLS:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Cache-Control": "no-cache"})
            with urllib.request.urlopen(request, timeout=10) as response:
                text = response.read(500000).decode("utf-8", "replace")
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", text)))
            match = re.search(r"GOLD\s+(?:IMPORTED|IMP)\s*999\b", text, re.I)
            if not match:
                raise ValueError("Imported 999 not found")
            values = re.findall(r"(?<![\w.])(?:\d{1,3}(?:,\d{3})+|\d{4,7})(?:\.\d+)?", text[match.end():match.end()+160])
            for item in values:
                number = float(item.replace(",", ""))
                if 1000 <= number <= 1000000:
                    return number, url
            raise ValueError("No valid rate found")
        except Exception as error:
            problems.append(str(error))
    raise RuntimeError("Application could not access DP Gold: " + "; ".join(problems)[:230])

path = pathlib.Path(__file__).with_name('history.csv')
try:
    rate, source = fetch()
except Exception as err:
    print('No record saved. DP Gold unavailable:', err, file=sys.stderr)
    sys.exit(1)
now = dt.datetime.now(dt.timezone.utc)
records = []
if path.exists():
    with path.open(newline='', encoding='utf-8') as f:
        for row in csv.DictReader(f):
            try:
                t = dt.datetime.fromisoformat(row['timestamp'].replace('Z', '+00:00'))
                if t.tzinfo and t >= now - dt.timedelta(days=3):
                    records.append((t.isoformat(timespec='seconds'), float(row['rate'])))
            except (ValueError,KeyError):
                pass
records.append((now.isoformat(timespec='seconds'), rate))
with path.open('w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(['timestamp','rate'])
    writer.writerows(records)
print('Rate captured: ', rate, 'from', source)
