"""Regression checks for recurring events, midnight boundaries and source failures."""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import discover_events as d


class DiscoveryTests(unittest.TestCase):
    def event(self, key='1', day='2026-12-02'):
        return d.record('sample', key, 'Jam Session', day, '20:00', 'Club', 'Brno', 'https://example.org/event')

    def test_cross_source_duplicate_but_separate_showtimes(self):
        first = self.event()
        copy = {**first, 'id':'discover-other-1'}
        late = {**copy, 'id':'discover-other-2', 'time':'22:00'}
        result = d.reconcile([], {'a':{'events':[first]}, 'b':{'events':[copy, late]}}, date(2026,12,2))
        self.assertEqual(len(result), 2)
        again = d.reconcile(result, {'a':{'events':[first]}, 'b':{'events':[copy, late]}}, date(2026,12,2))
        self.assertEqual(result, again)

    def test_new_sources_cannot_overwrite_existing_manual_price(self):
        original = {**self.event(), 'id':'manual-1', 'price':500}
        imported = {**self.event(), 'price':100, 'lat':49.2, 'lng':16.6}
        result = d.reconcile([original], {'a':{'events':[imported]}}, date(2026,12,2))
        self.assertEqual(result[0]['price'], 500)
        self.assertEqual(result[0]['lat'], 49.2)

    def test_repeated_pub_events_have_distinct_dates_and_no_sports(self):
        def group(day):
            return f'<div class="action-day-group"><h2 class="action-date-header">{day}. prosince 2026</h2><a class="action-item" href="/karaoke"><div class="action-name">KARAOKE</div><span class="time">23:00</span></a><a class="action-item"><div class="action-name">FOOTBALL</div><span class="time">20:00</span></a></div>'
        events = d.parse_gabby(group(2)+group(3))
        self.assertEqual(len(events), 2)
        self.assertNotEqual(events[0]['id'], events[1]['id'])

    def test_jsonld_preserves_overnight_end_and_unknown_price(self):
        payload = {'@type':'MusicEvent','name':'Karaoke','startDate':'2026-12-02T21:00:00+01:00','endDate':'2026-12-03T05:00:00+01:00'}
        events = d.parse_jsonld('<script type="application/ld+json">'+json.dumps(payload)+'</script>', 'test', 'https://example.org/e', 'Club','Praha')
        self.assertEqual(events[0]['end_at'], '2026-12-03T05:00:00+01:00')
        self.assertIsNone(events[0]['price'])

    def test_failed_source_retains_last_verified_events(self):
        today = d.datetime.now(d.TZ).date()
        old = self.event(day=today.isoformat())
        snapshot = {'events':[old], 'status':'ok','checked_at':'2020-01-01T00:00:00+01:00'}
        def broken(_):
            raise ValueError('Temporary outage')
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'events.json'
            path.write_text(json.dumps({'events':[old], 'discovery_sources':{'sample':snapshot}}))
            with patch.dict(d.SOURCES, {'sample':broken}, clear=True):
                self.assertEqual(d.run(path=path), 0)
            saved=json.loads(path.read_text())
            self.assertEqual(saved['events'], [old])
            self.assertEqual(saved['discovery_sources']['sample']['status'],'error')

    def test_dry_run_never_writes(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'events.json'
            original=json.dumps({'events':[]})
            path.write_text(original)
            with patch.dict(d.SOURCES, {'sample':lambda _:[]}, clear=True):
                d.run(path=path, dry_run=True)
            self.assertEqual(path.read_text(),original)

    def test_sold_out_is_not_a_second_show(self):
        first = self.event()
        other = {**first, 'id':'discover-other-1','title':'Jam Session – VYPRODÁNO!', 'verified_at':'2026-12-01'}
        results = d.reconcile([], {'a':{'events':[first,other]}},date(2026,12,2))
        self.assertEqual(len(results),1)
        self.assertEqual(results[0]['ticket_status'],'sold_out')
