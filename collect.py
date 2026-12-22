"""Reads John Harrell's girls' daily pages into data.json. Use --full once a day."""
import datetime as dt, json, re, sys, time
from pathlib import Path
from urllib.parse import urljoin
from zoneinfo import ZoneInfo
import requests
from bs4 import BeautifulSoup

INDEX = "https://scoreboard.homestead.com/girls/daysked.htm"
UA = {"User-Agent": "IndianaGirlsHoopsMap (add your email here)"}
MONTHS = {"Nov": (2026, 11), "Dec": (2026, 12), "Jan": (2027, 1), "Feb": (2027, 2), "Mar": (2027, 3)}

def get(url, **kw):
    time.sleep(1.1)  # be polite
    r = requests.get(url, headers=UA, timeout=30, **kw)
    r.raise_for_status()
    return r

def parse(html):
    games, event = [], ""
    for tr in BeautifulSoup(html, "html.parser").find_all("tr"):
        c = [" ".join(td.get_text(" ").split()) for td in tr.find_all("td", recursive=False)]
        at = next((i for i, x in enumerate(c) if x in ("at", "vs.")), None)
        if at is None or at == 0 or at + 1 >= len(c):
            filled = [x for x in c if x]
            if len(filled) == 1 and re.search(r"Tournament|Shootout|Classic|Sectional|Regional|Semistate|State", filled[0]):
                event = filled[0]
            continue
        away, home, rest = c[at - 1], c[at + 1], c[at + 2:]
        clock = next((x for x in rest if re.search(r"\d:\d\d|TBA", x)), "")
        scores = [x for x in c if re.fullmatch(r"\d{1,3}", x)]
        extra = [x for x in rest if x and x != clock and x not in ("•", "°") and x not in scores]
        games.append({"away": away, "home": home, "neutral": c[at] == "vs.", "time": clock,
                      "score": scores if len(scores) == 2 else None,
                      "note": " ".join(extra), "event": event})
    return games

def locate(name, gyms):
    """Look a school up once and remember it. Fix wrong pins by editing gyms.json."""
    if name in gyms or re.search(r"\((Ky|Ill|Ohio|Mich)\.?\)|Winner|Loser|Seed|Pool|TBA", name):
        return
    m = re.fullmatch(r"(.+) \((.+)\)", name)
    q = f"{m[1]} High School, {m[2]}" if m else f"{name} High School"
    hit = get("https://nominatim.openstreetmap.org/search",
              params={"q": q + ", Indiana", "format": "json", "limit": 1}).json()
    ok = hit and hit[0].get("type") == "school"
    gyms[name] = [float(hit[0]["lat"]), float(hit[0]["lon"])] if ok else None

def load(path, default):
    p = Path(path)
    return json.loads(p.read_text()) if p.exists() else default

def main():
    data, gyms = load("data.json", {"days": {}}), load("gyms.json", {})
    today = dt.datetime.now(ZoneInfo("America/Indiana/Indianapolis")).date()
    links = {}
    for a in BeautifulSoup(get(INDEX).text, "html.parser").find_all("a", href=True):
        m = re.search(r"day(Nov|Dec|Jan|Feb|Mar)(\d+)\.htm", a["href"])
        if m:
            y, mo = MONTHS[m[1]]
            links[dt.date(y, mo, int(m[2]))] = urljoin(INDEX, a["href"])
    if not links:
        sys.exit("No date links found. The source layout may have changed.")
    full = "--full" in sys.argv or not data["days"]
    total = 0
    for day, url in sorted(links.items()):
        if not full and not -2 <= (day - today).days <= 0:
            continue
        games = parse(get(url).text)
        if not games:
            sys.exit(f"No games read from {url}. Keeping the last good data.")
        data["days"][day.isoformat()] = games
        total += len(games)
    names = {n for g in data["days"].values() for x in g for n in (x["away"], x["home"])}
    for n in sorted(names):
        locate(n, gyms)
    data["updated"] = dt.datetime.now(dt.timezone.utc).isoformat()
    Path("data.json").write_text(json.dumps(data))
    Path("gyms.json").write_text(json.dumps(gyms, indent=1, sort_keys=True))
    print(total, "games read;", sum(v is None for v in gyms.values()), "schools without a pin")

if __name__ == "__main__":
    main()
