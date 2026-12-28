"""Public venue prices for Czech Ticketmaster listings. Never infer seat stock."""
from datetime import date
import re
import unicodedata
from urllib.parse import urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup


def addon(event):
    return bool(re.search(r'\|\s*(?:parking ticket|fast track)\s*$', str(event.get('title','')), re.I)
                or re.match(r'^Parking Garage\b', str(event.get('venue','')), re.I))


def concert(event):
    return str(event.get('id','')).startswith('ticketmaster-') and not addon(event)


def words(value):
    s = unicodedata.normalize('NFKD', str(value or '').casefold().replace('™',''))
    return ' '.join(re.findall('[a-z0-9]+', ''.join(c for c in s if not unicodedata.combining(c))))


def eligible(event, source):
    return concert(event) and (event.get('price') is None or event.get('price_source') == source)


def matching_show(event, venue):
    if (not event.get('time') or not event.get('date') or event['date'] != venue.get('date')
            or event['time'] != venue.get('time') or words(event.get('venue')) != words(venue.get('venue'))
            or not re.fullmatch(r'praha(?: \d+)?', words(event.get('city')))
            or not re.fullmatch(r'praha(?: \d+)?', words(venue.get('city')))):
        return False
    title, official = words(event.get('title')), words(venue.get('title'))
    if not title or not official or re.search(r'\b(vip|upgrade|parking|fast track|early entry|meet greet|package|tribute|afterparty)\b',title+' '+official):
        return False
    if title == official:
        return True
    if title == 'harry potter and the goblet of fire in concert':
        return official == 'harry potter a ohnivy pohar in concert'
    # Tour subtitles can be translated even if the full artist lineup matches.
    head = words(str(event['title']).split(' – ')[0])
    if len(head)>=10 and head==words(str(venue['title']).split(' – ')[0]):
        return True
    artist = words(str(event.get('artist') or '').split(',')[0])
    for name in (title, artist, words(venue.get('artist'))):
        if len(name.replace(' ','')) < 4:
            continue
        if (official+' ').startswith(name+' ') and (title+' ').startswith(name+' '):
            return True
        if name == artist and (official+' ').startswith(name+' ') and title == 'swan lake' and name=='labuti jezero':
            return True
    return False


def crossfill_o2(events, checked):
    official = []
    for row in events:
        url = urlparse(str(row.get('ticket_url','')))
        host = {'o2 arena':'www.o2arena.cz','o2 universum':'www.o2universum.cz'}.get(words(row.get('venue')))
        if host and url.scheme=='https' and url.netloc==host and url.path.startswith('/events/'):
            official.append(row)
    count = 0
    for event in events:
        if not concert(event):
            continue
        matches = [o for o in official if matching_show(event,o)]
        if len(matches)!=1:
            continue
        other = matches[0]
        source = str(other.get('source') or 'O2 official')+' (stejná akce)'
        if (not eligible(event,source) or not other.get('price') or not other.get('price_checked_at')
                or other.get('o2_price_confirmed') is False):
            continue
        verified = other['price_checked_at'][:10]
        try:
            age = (date.fromisoformat(checked[:10])-date.fromisoformat(verified)).days
        except ValueError:
            continue
        if not 0 <= age <= 14:
            continue
        if event.get('price') is None:
            count += 1
        event.update(price=other['price'],price_max=other.get('price_max'),price_source=source,
                     price_url=other['ticket_url'],price_from=True,price_checked_at=verified)
    print(f'CENY O2 → Ticketmaster: {count} nových cen')
    return count


MEET = 'https://www.meetfactory.cz'
MEET_SOURCE = 'MeetFactory – předprodej bez poplatků'


def meet_price(html, event):
    doc = BeautifulSoup(html, 'html.parser')
    name = doc.select_one('h1 [itemprop="name"]')
    start = doc.select_one('meta[itemprop="startDate"]')
    if not name or not start or not event.get('time'):
        return None
    if start.get('content','')[:16] != event['date']+'T'+event['time']:
        return None
    if words(name.get_text()).removeprefix('live nation ') != words(event['title']):
        return None
    body = ' '.join(doc.get_text(' ',strip=True).replace('\u200b',' ').split())
    prices = re.findall(r'Vstupenky:\s*(\d{2,5}) Kč \+ poplatky v předprodeji\b',body,re.I)
    return int(prices[0]) if len(prices)==1 and int(prices[0])>0 else None


def refresh_meet(events, checked, session, user_agent):
    pending = [e for e in events if eligible(e,MEET_SOURCE) and words(e.get('venue'))=='meetfactory'
               and re.fullmatch(r'praha(?: \d+)?',words(e.get('city'))) and e.get('time')
               and e['date']>=checked[:10] and e.get('meet_checked_at')!=checked[:10]]
    if not pending:
        return
    robots = RobotFileParser()
    def read(path):
        url = MEET+path
        if path!='/robots.txt' and not robots.can_fetch(user_agent,url):
            return ''
        response = session.get(url,timeout=10,allow_redirects=False)
        if response.status_code!=200 or len(response.content)>3000000:
            return ''
        return response.content.decode('utf-8',errors='replace')
    try:
        rules = read('/robots.txt')
        if not rules:
            return
        robots.parse(rules.splitlines())
        page = read('/cs/program/hudba')
        if not page:
            return
        soup = BeautifulSoup(page,'html.parser')
        links = {}
        for card in soup.select('.ab-box'):
            link = card.select_one('h3 a[href]')
            start = card.select_one('meta[itemprop="startDate"]')
            if not link or not start or not re.fullmatch('/cs/program/detail/[a-zA-Z0-9_-]+',link['href']):
                continue
            key = (start.get('content','')[:16],words(link.get_text()).removeprefix('live nation '))
            links.setdefault(key,set()).add(link['href'])
        count = requests_used = 0
        for event in sorted(pending,key=lambda e:e.get('meet_checked_at','')):
            paths = links.get((event['date']+'T'+event['time'],words(event['title'])),set())
            if len(paths)!=1:
                continue
            if requests_used>=8:
                break
            requests_used+=1
            path = next(iter(paths))
            html = read(path)
            if not html:
                break
            price = meet_price(html,event)
            event['meet_checked_at'] = checked[:10]
            if price:
                event.update(price=price,price_max=None,price_from=False,price_note='předprodej + poplatky',
                             price_source=MEET_SOURCE,price_url=MEET+path,price_checked_at=checked[:10])
                count+=1
        print(f'MeetFactory: {count} ověřených cen')
    except requests.RequestException:
        print('MeetFactory: web nedostupný, původní ceny zůstávají')
