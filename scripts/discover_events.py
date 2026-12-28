#!/usr/bin/env python3
"""Refresh dated public music programmes, retaining the last good feed on failure."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timedelta
import hashlib
import json
import math
from pathlib import Path
import re
import tempfile
import time
import unicodedata
from urllib.parse import urljoin, urlsplit
from zoneinfo import ZoneInfo

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
TZ = ZoneInfo('Europe/Prague')
UA = 'UKA/1.0 (+mailto:kontakt.uka@gmail.com; public music programmes)'
MONTHS = ['ledna','února','března','dubna','května','června','července','srpna','září','října','listopadu','prosince']
MUSIC = re.compile(r'karaoke|\bDJ\b|koncert|hudb|music|jazz|swing|jam\b|party|rave|cimbál|sbor|zpív|písn|folkl[oó]r|tour|kapel|šanson|blues', re.I)
NON_MUSIC = re.compile(r'pohádk|divadl|promít|kino|workshop|besed|výstav|prohlídk|přednášk|beer pong|turbo středa|akční čtvrtek', re.I)


def text(node):
    return node.get_text(' ', strip=True) if node else ''


def norm(value):
    value = unicodedata.normalize('NFKD', str(value or '')).casefold()
    return re.sub(r'[^a-z0-9]+', '', ''.join(c for c in value if not unicodedata.combining(c)))


def https_url(value, base):
    url = urljoin(base, str(value or ''))
    p = urlsplit(url)
    return url if p.scheme == 'https' and p.hostname and not p.username and not p.password else ''


def fetch(url):
    response = requests.get(url, headers={'User-Agent': UA}, timeout=(8, 25))
    response.raise_for_status()
    if len(response.content) > 12_000_000:
        raise ValueError('Source response exceeds 12 MB')
    response.encoding = 'utf-8'
    return response.text


def stamp(value):
    return datetime.fromisoformat(value.replace('Z', '+00:00')).replace(tzinfo=TZ) if not re.search(r'(Z|[+-]\d\d:\d\d)$', value) else datetime.fromisoformat(value.replace('Z','+00:00')).astimezone(TZ)


def cz_date(value):
    value = ' '.join(value.split())
    m = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(20\d\d)', value)
    if m:
        d, month, y = map(int, m.groups())
    else:
        m = re.search(r'(\d{1,2})\.\s*('+'|'.join(MONTHS)+r')\s+(20\d\d)', value, re.I)
        if not m:
            raise ValueError('Missing full event date')
        d, month, y = int(m[1]), MONTHS.index(m[2].lower())+1, int(m[3])
    return date(y, month, d).isoformat()


def category(title, genres=''):
    content = title+' '+genres
    if re.search(r'karaoke|\bDJ\b|clubbing|party|rave|techno', content, re.I):
        return 'klub'
    if re.search(r'opera', genres, re.I):
        return 'opera'
    if re.search(r'muzikál|tanec', genres, re.I):
        return 'divadlo'
    return 'koncert'


def record(source_key, key, title, day, clock, venue, city, url, **extra):
    date.fromisoformat(day)
    if clock and not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', clock):
        raise ValueError('Invalid start time')
    result = dict(id='discover-'+source_key+'-'+hashlib.sha256(str(key).encode()).hexdigest()[:20],
                  title=title.strip()[:512], date=day, time=clock, venue=venue.strip()[:512], city=city,
                  category=category(title), price=None, source=source_key, ticket_url=url)
    result.update(extra)
    return result


def coordinates(lat, lng):
    try:
        lat, lng = float(lat), float(lng)
        if math.isfinite(lat) and math.isfinite(lng) and 48.3 < lat < 51.2 and 12 < lng < 19.2:
            return {'lat': lat, 'lng': lng}
    except (TypeError, ValueError):
        pass
    return {}


def parse_mesto(raw):
    data = json.loads(raw)
    if not isinstance(data, list) or not data:
        raise ValueError('Brno music map returned no events')
    events = []
    for item in data:
        cats = item.get('category', {})
        places = [p for p in cats.get('10003', []) if str(p.get('depth')) != '0']
        if not places:
            continue
        place = places[-1]
        geo = coordinates(item.get('lat'), item.get('lng'))
        # The city calendar also lists trips outside Brno. Do not put those in Brno.
        if not geo or not (49.10 < geo['lat'] < 49.30 and 16.42 < geo['lng'] < 16.75):
            continue
        start = stamp(item['start'])
        end = stamp(item['end']) if item.get('end') else None
        genres = ', '.join(p['name'] for p in cats.get('10000', []) if str(p.get('depth')) != '0')
        title = item['name']
        if re.search(r'zrušeno|cancelled', title, re.I):
            continue
        url = 'https://www.mestohudby.cz/calendar/'+item['calendar']+'/event-'+str(item['id'])
        event = record('mestohudby', item['id'], title, start.date().isoformat(), start.strftime('%H:%M'),
                       place['name'], 'Brno', url, category=category(title, genres), **geo)
        # Midnight end timestamps are commonly all-day placeholders, not verified end times.
        if end and start < end <= start+timedelta(hours=18) and end.strftime('%H:%M') != '00:00':
            event['end_at'] = end.isoformat()
        event['source'] = 'Brno – město hudby / '+item.get('calendar_name', '')
        events.append(event)
    if not events:
        raise ValueError('No Brno events with valid places')
    return events


def collect_mesto(today):
    events = []
    for offset in (0, 30, 60):
        start = today+timedelta(days=offset)
        events.extend(parse_mesto(fetch(f'https://www.mestohudby.cz/get/calendar/ajax/events?sd={start.day}&sm={start.month}&sy={start.year}')))
    return events


def parse_vanoce(html):
    soup = BeautifulSoup(html, 'html.parser')
    events = []
    dated_cards = 0
    for card in soup.select('[data-elementor-post-type="elementor_library"]'):
        links = card.select('a[href*="/program/"]')
        if len(links) < 2:
            continue
        title = text(links[0])
        fields = links[1].select('.elementor-widget-text-editor')
        if len(fields) < 2 or not title:
            continue
        dated_cards += 1
        if NON_MUSIC.search(title) or 'rozsvícení' in title.lower():
            continue
        info, venue = text(fields[0]), text(fields[1])
        match = re.search(r'\b(\d\d):(\d\d)\b', info)
        if not match:
            continue
        day = cz_date(info)
        url = https_url(links[0].get('href'), 'https://brnenskevanoce.cz/')
        events.append(record('brnenskevanoce', url+day+match[0], title, day, match[0], venue, 'Brno', url,
                             source='Brněnské Vánoce – TIC BRNO'))
    if not dated_cards:
        fallbacks = soup.select('.dce-posts-container .dce-posts-fallback')
        if ('kulturniprogramnavanocnichtrzich' in norm(text(soup))
                and any(norm(text(node)) == 'nenalezenyzadnevysledky' for node in fallbacks)
                and not soup.select_one('.dce-posts-container a[href*="/program/"]')):
            return [], set()
        raise ValueError('Christmas programme layout changed or not published')
    pages = {a['href'] for a in soup.select('a[href]') if re.fullmatch(r'https://brnenskevanoce.cz/kulturni-program/page/\d+/', a['href'])}
    return events, pages


def collect_vanoce(today):
    if 2 <= today.month <= 9:
        return []
    events, pages = parse_vanoce(fetch('https://brnenskevanoce.cz/kulturni-program/'))
    if len(pages) > 20:
        raise ValueError('Unexpected Christmas pagination')
    for url in sorted(pages):
        batch, _ = parse_vanoce(fetch(url))
        events.extend(batch)
    return events


def parse_gabby(html):
    soup = BeautifulSoup(html, 'html.parser')
    groups = soup.select('.action-day-group')
    if not groups:
        raise ValueError('Missing pub calendar')
    events = []
    for group in groups:
        day = cz_date(text(group.select_one('.action-date-header')))
        for item in group.select('.action-item'):
            title = text(item.select_one('.action-name'))
            if not re.search('karaoke|živá hudba', title, re.I):
                continue
            clock = text(item.select_one('.time'))
            url = https_url(item.get('href'), 'https://www.gabbyspub.cz/')
            events.append(record('gabby', day+clock+title, title.title()+" – Gabby's Irish Pub", day, clock,
                                 "Gabby's Irish Pub", 'Praha', url, address='Vladislavova 1390/15, Praha 1', source="Gabby's Irish Pub"))
    return events


def jsonld_events(html):
    soup = BeautifulSoup(html, 'html.parser')
    def walk(obj):
        if isinstance(obj, list):
            for child in obj:
                yield from walk(child)
        elif isinstance(obj, dict):
            kind = obj.get('@type', [])
            kinds = kind if isinstance(kind, list) else [kind]
            if any(str(k).endswith('Event') for k in kinds) and obj.get('startDate'):
                yield obj
            for value in obj.values():
                if isinstance(value, (dict, list)):
                    yield from walk(value)
    for script in soup.select('script[type="application/ld+json"]'):
        try:
            yield from walk(json.loads(script.string or script.get_text()))
        except json.JSONDecodeError:
            continue


def parse_jsonld(html, source, base, default_venue, city, music_only=False):
    events = []
    for item in jsonld_events(html):
        if 'Cancelled' in str(item.get('eventStatus')):
            continue
        title = item.get('name', '')
        if music_only and not (MUSIC.search(title+' '+item.get('description', '')) or item.get('@type') == 'MusicEvent'):
            continue
        start = stamp(item['startDate'])
        url = https_url(item.get('url') or base, base)
        loc = item.get('location') or {}
        loc = loc if isinstance(loc, dict) else {}
        address = loc.get('address', {})
        address = address.get('streetAddress', '') if isinstance(address, dict) else str(address)
        geo = loc.get('geo') or {}
        event = record(source, url+start.isoformat(), title, start.date().isoformat(), start.strftime('%H:%M') if 'T' in item['startDate'] or ' ' in item['startDate'] else '',
                       loc.get('name') or default_venue, city, url, address=address, **coordinates(geo.get('latitude'), geo.get('longitude')))
        if item.get('endDate'):
            end = stamp(item['endDate'])
            if start < end <= start+timedelta(hours=18):
                event['end_at'] = end.isoformat()
        offers = item.get('offers', [])
        offers = offers if isinstance(offers, list) else [offers]
        prices = []
        for offer in offers:
            try:
                if offer.get('priceCurrency') == 'CZK' and float(offer.get('price', 0)) > 0:
                    prices.append(float(offer['price']))
            except (ValueError, TypeError):
                pass
        if prices:
            event.update(price=min(prices), price_max=max(prices), price_from=len(set(prices))>1)
        if item.get('isAccessibleForFree') is True:
            event.update(price=0, price_free_verified=True)
        events.append(event)
    return events


def friends_free_entry(html):
    description = BeautifulSoup(html, 'html.parser').select_one('.event-description-body')
    # Only an unqualified price line on the event itself counts.
    pattern = (r'(?:(?:Každé pondělí od \d{1,2}:\d{2}|'
               r'Pondělí \d{1,2}\. \d{1,2}\. \d{4} · \d{1,2}:\d{2}–\d{1,2}:\d{2}) · )?Vstup zdarma[.!]?')
    return any(re.fullmatch(pattern, ' '.join(line.split()), re.I) for line in text(description).splitlines())


def collect_friends(today):
    base = 'https://friendsclub.cz/program/'
    soup = BeautifulSoup(fetch(base), 'html.parser')
    links = sorted({https_url(a['href'], base) for a in soup.select('a.event[href]')})
    if not links:
        raise ValueError('Missing Friends programme')
    events = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for url, html in zip(links, pool.map(fetch, links)):
            batch = parse_jsonld(html, 'friends', url, 'Friends Club & Bar', 'Praha')
            if not batch:
                raise ValueError('Missing dated Friends detail')
            if len(batch)==1 and batch[0].get('price') is None and friends_free_entry(html):
                batch[0].update(price=0, price_free_verified=True, price_url=url)
            events.extend(batch)
    return events


def parse_queens(raw):
    items = json.loads(raw)['events']
    events = []
    for item in items:
        title = item['name']['cs']
        if not MUSIC.search(title):
            continue
        clock = re.search(r'\b\d{1,2}:\d{2}\b', item.get('time', ''))
        events.append(record('queens', item['date']+title, title+" – Queen's Pub", item['date'], clock[0].zfill(5) if clock else '',
                             "Queen's Pub", 'Brno', 'https://www.queenspubbrno.cz/events.html', address='Běhounská 2/22, Brno', source="Queen's Pub Brno"))
    return events


def parse_ponava(html):
    soup = BeautifulSoup(html, 'html.parser')
    cards = soup.select('.em-item-info')
    if not cards:
        raise ValueError('Missing Ponava programme')
    events = []
    for card in cards:
        anchor = card.select_one('.em-item-title a')
        if not anchor or not MUSIC.search(text(card)):
            continue
        title = text(anchor)
        if NON_MUSIC.search(title) and not MUSIC.search(title):
            continue
        day = cz_date(text(card.select_one('.em-event-date')))
        times = re.findall(r'\b\d{1,2}:\d{2}\b', text(card.select_one('.em-event-time')))
        url = https_url(anchor.get('href'), 'https://ponava.cafe/')
        event = record('ponava', url+day, title, day, times[0].zfill(5) if times else '',
                       'Ponava', 'Brno', url, address='Lužánecká 3, Brno', source='Ponava Café')
        if len(times) == 2:
            start = stamp(day+'T'+times[0].zfill(5))
            end = stamp(day+'T'+times[1].zfill(5))
            if end <= start:
                end += timedelta(days=1)
            event['end_at'] = end.isoformat()
        events.append(event)
    return events


def collect_artbar(today):
    base = 'https://www.artbar.club/shows'
    soup = BeautifulSoup(fetch(base), 'html.parser')
    links = sorted({a['href'] for a in soup.select('a[href]') if a['href'].startswith('https://www.artbar.club/events/')})
    if not links or len(links) > 100:
        raise ValueError('Unexpected Artbar programme')
    events = []
    with ThreadPoolExecutor(max_workers=3) as pool:
        for url, html in zip(links, pool.map(fetch, links)):
            # This venue also presents theatre and film. Exclude those named events.
            for event in parse_jsonld(html, 'artbar', url, 'ARTBAR', 'Brno'):
                if NON_MUSIC.search(event['title']):
                    continue
                event['source'] = 'ARTBAR'
                events.append(event)
    if not events:
        raise ValueError('Missing dated Artbar details')
    return events


def collect_metro(today):
    base = 'https://www.metromusic.cz/program/'
    soup = BeautifulSoup(fetch(base), 'html.parser')
    year = next(int(text(x)) for x in soup.select('option[selected]') if re.fullmatch('20[0-9]{2}', text(x)))
    events = []
    for card in soup.select('.program .item a.img[href]'):
        match = re.search(r'(\d+)/(\d+)\s*\((\d{1,2}:\d{2})\)', text(card.select_one('.date')))
        title = text(card.select_one('h3'))
        if not match or not title or re.search('zrušeno|soukrom|uzavřen|pronájem|stand.up|kvíz', title, re.I):
            continue
        day = date(year,int(match[2]),int(match[1])).isoformat()
        url = https_url(card['href'], base)
        events.append(record('metro',url+day,title,day,match[3].zfill(5),'Metro Music Bar','Brno',url,
                             source='Metro Music Bar', lat=49.1949269, lng=16.6099605))
    if not events:
        raise ValueError('Missing Metro programme')
    return events


def collect_prague(today):
    programmes = []
    for slug, venue, lat, lng in [
        ('staromestske', 'Staroměstské náměstí', 50.0875, 14.4213),
        ('vaclavske', 'Václavské náměstí', 50.0841, 14.4243),
    ]:
        url = 'https://www.trhypraha.cz/program/kulturni-program-'+slug+'-namesti'
        soup = BeautifulSoup(fetch(url), 'html.parser')
        day = None
        for row in soup.select('.editorBox h3, .editorBox p'):
            line = ' '.join(text(row).split())
            if row.name == 'h3':
                day = cz_date(line) if re.search(r'\d+\.\s*\d+\.\s*20\d\d', line) else None
                continue
            times, sep, title = line.partition('|')
            title = title.replace('Změna programu vyhrazena.', '').strip()
            if not day or not sep or not title or re.search('díln|divadl|pohádk|soutěž|moderace:|workshop|průvod', title, re.I):
                continue
            clocks = re.findall(r'\b\d{1,2}:\d{2}\b', times)
            if not clocks:
                continue
            interval = len(clocks)==2 and re.search(r'[-–—]', times)
            for clock in clocks[:1] if interval else clocks:
                event = record('trhypraha', slug+day+clock+title, title, day, clock.zfill(5),
                               venue, 'Praha', url, source='Trhy Praha', lat=lat, lng=lng)
                if interval and clocks[1] < '24:00':
                    event['end_at'] = stamp(day+'T'+clocks[1].zfill(5)).isoformat()
                programmes.append(event)
    if not programmes:
        raise ValueError('No dated Prague square programme')
    return programmes


# Listing page, same-site event path, venue and approximate map position.
CLUBS = {
    'kabinet': ('https://www.kabinetmuz.cz/program/', '/program/', 'Kabinet Múz', 49.19598, 16.6124),
    'pekarna': ('https://www.starapekarna.cz/program', '/akce/', 'Stará Pekárna', 49.20842, 16.60425),
    'fleda': ('https://www.fleda.cz/', '/program/', 'Fléda', 49.20987, 16.60327),
    'melodka': ('https://www.melodka.cz/program/', '/program/akce/', 'Melodka', 49.19269, 16.56484),
}


def club_price(key, soup):
    if key == 'fleda':
        field = next((dt for dt in soup.select('dt') if norm(text(dt)) == 'predprodej'), None)
        value = text(field.find_next_sibling('dd')) if field else ''
    elif key == 'melodka':
        value = next((text(p).split(':',1)[1] for p in soup.select('p')
                      if re.match(r'^CENA:', text(p), re.I)), '')
    else:
        return {}
    # Do not interpret voluntary admission, missing prices or time limits as zero.
    match = re.fullmatch(r'\s*([1-9]\d{0,4})\s*Kč(?:\s*/\s*([1-9]\d{0,4})\s*Kč)?\s*', value, re.I)
    if not match:
        return {}
    prices = [int(x) for x in match.groups() if x]
    result = {'price': min(prices)}
    if len(set(prices)) > 1:
        result.update(price_max=max(prices), price_from=True)
    elif key=='fleda':
        result['price_note']='předprodej'
    return result


def parse_club(key, url, html):
    _, _, venue, lat, lng = CLUBS[key]
    soup = BeautifulSoup(html, 'html.parser')
    title = text(soup.select_one('h1,h2'))
    body = ' '.join(text(soup).split())
    if not title:
        raise ValueError('Missing club event title')
    if re.search(r'zrušen|cancelled|soukromá akce|workshop|přednášk|meet jako brno|promítání', title, re.I):
        return []
    if key == 'pekarna':
        events = parse_jsonld(html, key, url, venue, 'Brno', music_only=True)
        for event in events:
            event.update(venue=venue, **coordinates(lat, lng))
        return events
    if key == 'kabinet':
        # The visible local time is authoritative. Some JSON-LD entries say UTC.
        match = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\s+začátek\s+(\d{1,2}:\d\d)', body, re.I)
        if re.search(r'videoklipová přednáška|community evening in English', body, re.I):
            return []
    elif key == 'melodka':
        match = re.search(r'(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})\s*\|\s*(\d{1,2}:\d\d)', body)
    else:
        match = re.search(r'Datum\s+(\d{1,2})/(\d{1,2})/(\d{4})\s+(?:Otevření\s+\d{1,2}:\d\d\s+)?Začátek\s+(\d{1,2}:\d\d)', body, re.I)
    if not match:
        raise ValueError('Missing local club start time')
    dd, mm, yyyy, clock = match.groups()
    day = date(int(yyyy), int(mm), int(dd)).isoformat()
    price = club_price(key, soup)
    if price:
        price['price_url'] = url
    return [record(key, url, title, day, clock.zfill(5), venue, 'Brno', url, source=venue, **coordinates(lat, lng), **price)]


def collect_club(key, today):
    base, prefix, *_ = CLUBS[key]
    listing = BeautifulSoup(fetch(base), 'html.parser')
    urls = set()
    for a in listing.select('a[href]'):
        url = https_url(a['href'], base)
        loc = urlsplit(url)
        if loc.netloc != urlsplit(base).netloc or not loc.path.startswith(prefix) or not loc.path[len(prefix):].strip('/'):
            continue
        match = re.match(r'(\d{4}-\d\d-\d\d|\d\d-\d\d-\d{4})-', loc.path[len(prefix):])
        if match:
            value = match[1]
            day = date.fromisoformat(value if value[4]=='-' else '-'.join(reversed(value.split('-'))))
            if not today-timedelta(days=1) <= day <= today+timedelta(days=100):
                continue
        urls.add(url)
    if not 0 < len(urls) <= 120:
        raise ValueError('Unexpected club programme size')
    events, failed = [], set()
    with ThreadPoolExecutor(max_workers=2) as pool:
        pending = {pool.submit(fetch, url): url for url in sorted(urls)}
        for job in as_completed(pending):
            url = pending[job]
            try:
                events.extend(parse_club(key, url, job.result()))
            except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
                print(f'DISCOVERY {key}: {url}: {exc}', flush=True)
                failed.add(url)
    if not events and failed:
        raise ValueError('Unavailable club details')
    return sorted(events, key=lambda e:e['id']), failed


def collect_endless(today):
    base = 'https://endlessfun-brno.com/'
    page = norm(text(BeautifulSoup(fetch(base), 'html.parser')))
    if 'kazdastredapatekasobotakaraokevecer' not in page:
        raise ValueError('Karaoke schedule changed')
    events = []
    for offset in range(21):
        day = today+timedelta(days=offset)
        # Weekly schedule only. Do not infer holiday dates or start times.
        if day.weekday() not in (2,4,5) or (day.month == 12 and day.day >= 24) or (day.month, day.day)==(1,1):
            continue
        events.append(record('endless', day.isoformat(), 'Karaoke večer – pravidelný program (termín a čas ověř u baru)',
                             day.isoformat(), '', 'Endless Fun', 'Brno', base, source='Endless Fun – týdenní program',
                             address='Masarykova 32, Brno', **coordinates(49.1918, 16.6107)))
    return events


def collect_hody(today):
    base = 'https://www.brno.cz/w/brnenske-hody'
    body = text(BeautifulSoup(fetch(base), 'html.parser').select_one('article'))
    year = re.search(r'Hlavní program Brněnských hodů\s+(20\d\d)', body, re.I)
    if not year:
        raise ValueError('Missing dated Brno folk festival programme')
    parts = re.split(r'(?:Pátek|Sobota|Neděle|Čtvrtek|Pondělí)\s+(\d{1,2})\.\s*(\d{1,2})\.', body[year.end():], flags=re.I)
    events = []
    for dd, mm, block in zip(parts[1::3], parts[2::3], parts[3::3]):
        day = date(int(year[1]), int(mm), int(dd)).isoformat()
        slots = re.split(r'(\d{1,2}:\d\d)\s*[–-]\s*(\d{1,2}:\d\d)', block)
        for start, end, label in zip(slots[1::3], slots[2::3], slots[3::3]):
            title = re.split(r'Změna programu|Odkazy', label)[0].strip()
            if not re.search(r'hudb|cimb[aá]l|muzik|dechov|kapel|koncert|hodová zábava|tančení|folkl[oó]r', title, re.I):
                continue
            finish = stamp(day+'T'+end.zfill(5))
            if finish <= stamp(day+'T'+start.zfill(5)):
                finish += timedelta(days=1)
            events.append(record('hody', day+start+title, 'Brněnské hody – '+title, day, start.zfill(5), 'Centrum Brna',
                                 'Brno', base, source='Statutární město Brno', end_at=finish.isoformat()))
    if not events:
        raise ValueError('No dated festival performances')
    return events


def collect_brno(today, section):
    base = 'https://deertone.cz/mesto/brno/'+section
    events = []
    for page in range(1, 9):
        url = base if page == 1 else base+'?page='+str(page)
        html = fetch(url)
        batch = parse_jsonld(html, 'deertone', url, '', 'Brno')
        if not batch:
            raise ValueError('Missing Brno city listing')
        for e in batch:
            if not e['venue'] or not e['ticket_url'].startswith('https://deertone.cz/akce/'):
                continue
            if re.search('zrušeno|cancelled|workshop|přednáška',e['title'],re.I):
                continue
            if section=='festivaly' and not re.search('piano|punk|benefiční večer|ostatky|hudební|jazz|rock|metal|karaoke',e['title'],re.I):
                continue
            if section in ('party','plesy'):
                e['category']='klub'
            e['source']='DEERTONE – Brno'
            e['venue']={'melodkanastrelaku':'Melodka','ponavacafe':'Ponava','clubfleda':'Fléda'}.get(norm(e['venue']),e['venue'])
            events.append(e)
        if min(e['date'] for e in batch) > (today+timedelta(days=100)).isoformat() or f'?page={page+1}"' not in html:
            break
    return events


def same_event(a, b):
    if a['date'] != b['date'] or norm(a.get('city')) != norm(b.get('city')):
        return False
    def title_key(e):
        return norm(e['title']).removesuffix('vyprodano').removesuffix('krestalba').removesuffix('krest')
    if title_key(a) != title_key(b):
        return False
    if a.get('time') and b.get('time') and a['time'] != b['time']:
        return False
    if norm(a.get('venue')) == norm(b.get('venue')):
        return True
    ga, gb = coordinates(a.get('lat'), a.get('lng')), coordinates(b.get('lat'), b.get('lng'))
    return bool(ga and gb and abs(ga['lat']-gb['lat']) < .001 and abs(ga['lng']-gb['lng']) < .001)


def reconcile(original, snapshots, today):
    previous = [e for e in original if str(e['id']).startswith('discover-')]
    events = [dict(e) for e in original if not str(e['id']).startswith('discover-')]
    venue_geo = {key: value for snapshot in snapshots.values() for key, value in snapshot.get('venues', {}).items()}
    # Approximate building or square positions for programmes without map data.
    venue_geo.update({
        'brno|namestisvobody': coordinates(49.1951, 16.608),
        'brno|dominikanskenamesti': coordinates(49.1939, 16.6062),
        'brno|exitclub': coordinates(49.1942286, 16.6081669),
        'brno|kcsemilasso': {'lat': 49.2272271, 'lng': 16.59300619999999},
        'brno|bobyhall': {'lat': 49.2122925, 'lng': 16.60806189999994},
        'brno|artbar': coordinates(49.2064, 16.6021),
        'brno|artbarklubovna': coordinates(49.2064, 16.6021),
        'brno|ponava': coordinates(49.2055, 16.6102),
        'brno|queenspub': coordinates(49.1972, 16.6091),
        'brno|nadvoristareradnice': coordinates(49.1925, 16.6086),
        'praha|gabbysirishpub': coordinates(50.0807, 14.4210),
        'praha|friendsclubbar': coordinates(50.0832, 14.4172),
    })
    for event in original+[e for s in snapshots.values() for e in s.get('events', [])]:
        geo = coordinates(event.get('lat'), event.get('lng'))
        if geo:
            venue_geo[norm(event.get('city'))+'|'+norm(event.get('venue'))] = geo
    candidates = [dict(e) for s in snapshots.values() for e in s.get('events', [])]
    # Prefer the club programme to an aggregator listing the doors time.
    candidates.sort(key=lambda e:e['id'].startswith('discover-deertone-'))
    direct = {(e['date'],norm(e['venue'])) for e in candidates if
              e['id'].split('-')[1] in (*CLUBS, 'ponava') and e['time']}
    # The detailed Christmas programme replaces the overlapping daily umbrella records.
    christmas_days = {e['date'] for e in candidates if e['id'].startswith('discover-brnenskevanoce-')}
    for item in candidates:
        if item['id'].startswith('discover-deertone-') and (item['date'],norm(item['venue'])) in direct:
            name = norm(item['title']).removeprefix('vanocnidarek')
            if any(e['date']==item['date'] and norm(e['venue'])==norm(item['venue']) and
                   (e.get('time')==item.get('time') or norm(e['title'])[:7]==name[:7]) for e in events):
                continue
        if item['date'] < today.isoformat() and not (item.get('end_at') and stamp(item['end_at']).date() >= today):
            continue
        if item['date'] < (today-timedelta(days=1)).isoformat() or item['date'] > (today+timedelta(days=100)).isoformat():
            continue
        if item['title'].startswith('Brněnské Vánoce na náměstí Svobody') and item['date'] in christmas_days:
            continue
        if 'lat' not in item:
            item.update(venue_geo.get(norm(item.get('city'))+'|'+norm(item.get('venue')), {}))
        if norm(item['title']).endswith('vyprodano') and item.get('verified_at'):
            item.update(ticket_status='sold_out',ticket_status_verified_at=item['verified_at'],
                        ticket_status_source=item['ticket_url'])
        match = next((e for e in events if e['id'] == item['id'] or same_event(e, item)), None)
        if match:
            if item.get('ticket_status')=='sold_out' and match['id'].startswith('discover-'):
                match.update({k:v for k,v in item.items() if k.startswith('ticket_status')})
                match['title'] = item['title']
            for field in ('lat','lng','address','end_at'):
                if match.get(field) in (None, '') and item.get(field) not in (None, ''):
                    match[field] = item[field]
            if match.get('price') is None and item.get('price') is not None:
                for field in ('price','price_max','price_from','price_free_verified','price_note','price_url'):
                    if field in item:
                        match[field] = item[field]
            continue
        old = next((e for e in previous if same_event(e,item)), None)
        if old:
            item['id'] = old['id']
        events.append(item)
    # A separate pricing pass enriches events after the calendar refresh.
    # Preserve that evidence only for the same occurrence, after all current
    # calendar feeds have had a chance to provide a newer price.
    by_id = {e['id']:e for e in previous}
    for item in events:
        old = by_id.get(item['id'])
        if not old or not same_event(old, item):
            continue
        if old.get('public_price_attempts'):
            item['public_price_attempts'] = old['public_price_attempts']
        if (item.get('price') is None and old.get('price') is not None
                and old.get('price_source') and old.get('price_checked_at')):
            for field in ('price','price_max','price_from','price_free_verified','price_note',
                          'price_source','price_checked_at','price_url'):
                if field in old:
                    item[field] = old[field]
    return sorted(events, key=lambda e:(e['date'],e.get('time') or '',e['title']))


SOURCES = {
    **{'brno'+k:(lambda today,k=k:collect_brno(today,k)) for k in ('koncerty','party','plesy','festivaly')},
    **{key: (lambda today, key=key: collect_club(key, today)) for key in CLUBS},
    'hody': collect_hody,
    'endless': collect_endless,
    'metro': collect_metro,
    'trhypraha': collect_prague,
    'mestohudby': collect_mesto,
    'brnenskevanoce': collect_vanoce,
    'gabby': lambda today: parse_gabby(fetch('https://www.gabbyspub.cz/cz/kalendar-akci/')),
    'friends': collect_friends,
    'ponava': lambda today: parse_ponava(fetch('https://ponava.cafe/kultura/')),
    'artbar': collect_artbar,
    'queens': lambda today: parse_queens(fetch('https://www.queenspubbrno.cz/data/events.json')),
}


def run(path=None, selected=None, dry_run=False):
    path = Path(path or ROOT/'events.json')
    data = json.loads(path.read_text(encoding='utf-8'))
    now = datetime.now(TZ)
    today = now.date()
    snapshots = data.get('discovery_sources', {})
    success = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {}
        for name, collect in SOURCES.items():
            if selected and name not in selected:
                continue
            previous = snapshots.get(name, {})
            if not selected and previous.get('status') == 'ok' and previous.get('checked_at'):
                if now-stamp(previous['checked_at']) < timedelta(hours=6 if name in CLUBS or name in ('friends','artbar','hody','endless') else 0.75):
                    success += 1
                    print(f'DISCOVERY {name}: recent verified snapshot reused', flush=True)
                    continue
            pending[pool.submit(collect, today)] = name
        for job in as_completed(pending):
            name = pending[job]
            old = snapshots.get(name, {})
            try:
                found = job.result()
                failed = set()
                if name in CLUBS:
                    found, failed = found
                upcoming = {e['id']:e for e in old.get('events', []) if e['ticket_url'] in failed and e['date'] >= today.isoformat()}
                venues = dict(old.get('venues', {}))
                for event in found:
                    geo = coordinates(event.get('lat'), event.get('lng'))
                    if geo:
                        venues[norm(event['city'])+'|'+norm(event['venue'])] = geo
                    if (today-timedelta(days=1)).isoformat() <= event['date'] <= (today+timedelta(days=100)).isoformat():
                        event['verified_at'] = today.isoformat()
                        upcoming[event['id']] = event
                if not upcoming and any(e['date'] >= today.isoformat() for e in old.get('events', [])) and name not in ('endless', 'hody', 'brnenskevanoce'):
                    raise ValueError('Empty upcoming programme; retaining previous snapshot')
                snapshots[name] = dict(events=list(upcoming.values()), venues=venues, checked_at=now.isoformat(timespec='seconds'), status='partial' if failed else 'ok')
                success += 1
                print(f'DISCOVERY {name}: {len(upcoming)} upcoming events', flush=True)
            except Exception as exc:
                snapshots[name] = {**old, 'last_attempt': now.isoformat(timespec='seconds'), 'status':'error', 'error':str(exc)[:300]}
                print(f'DISCOVERY {name}: failed, previous events retained ({exc})', flush=True)
    snapshots = dict(sorted(snapshots.items()))
    events = reconcile(data['events'], snapshots, today)
    print(f'DISCOVERY total: {len(data["events"])} -> {len(events)}; {success} sources refreshed', flush=True)
    if dry_run:
        return success
    data.update(events=events, discovery_sources=snapshots)
    if success:
        data['updated_at'] = now.isoformat(timespec='seconds')
    # Validate the new records before replacing the shared file. Workflow serializes syncs.
    from validate_data import event as validate_event
    ids = set()
    for e in events:
        validate_event(e, 'discovery')
        if e['id'] in ids:
            raise ValueError('Duplicate event ID')
        ids.add(e['id'])
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as temp:
        json.dump(data, temp, ensure_ascii=False, indent=2)
        temp.write('\n')
        temp_path = Path(temp.name)
    temp_path.replace(path)
    return success


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', action='append', choices=tuple(SOURCES))
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    raise SystemExit(0 if run(selected=args.source, dry_run=args.dry_run) else 1)
