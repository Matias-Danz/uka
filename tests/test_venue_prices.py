import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
import venue_prices as v


class VenuePriceTests(unittest.TestCase):
    def setUp(self):
        self.tm = dict(id='ticketmaster-1234', title='Anna K.', city='Praha 9', venue='O2 universum',
                       date='2027-04-23', time='20:00', price=None, ticket_url='https://www.ticketmaster.cz/event/1')
        self.hall = dict(self.tm, id='o2-42', city='Praha', title='ANNA K. – turné', price=990,
                         price_max=4990, price_checked_at='2026-12-27', source='O2 universum',
                         ticket_url='https://www.o2universum.cz/events/anna-k/')

    def test_exact_slot_and_artist(self):
        original = self.tm['ticket_url']
        self.assertEqual(v.crossfill_o2([self.tm,self.hall],'2026-12-28'),1)
        self.assertEqual(self.tm['price'],990)
        self.assertEqual(self.tm['price_url'],self.hall['ticket_url'])
        self.assertEqual(self.tm['ticket_url'],original)
        self.assertEqual(self.tm['price_checked_at'],'2026-12-27')
        self.hall['price']=1100
        v.crossfill_o2([self.tm,self.hall],'2026-12-28')
        self.assertEqual(self.tm['price'],1100)

    def test_no_guessing_or_overwriting(self):
        for change in (dict(time='21:00'),dict(time=''),dict(date='2027-04-24'),dict(city='Brno'),
                       dict(venue='O2 arena'),dict(title='ANNA KATE'),dict(o2_price_confirmed=False),
                       dict(price_checked_at='2025-01-01'),dict(ticket_url='https://other.invalid/events/anna/')):
            self.assertEqual(v.crossfill_o2([self.tm,dict(self.hall,**change)],'2026-12-28'),0)
            self.assertIsNone(self.tm['price'])
        v.crossfill_o2([self.tm,self.hall,self.hall.copy()],'2026-12-28')
        self.assertIsNone(self.tm['price'])
        self.tm['price']=500
        v.crossfill_o2([self.tm,self.hall],'2026-12-28')
        self.assertEqual(self.tm['price'],500)

    def test_extras(self):
        for label in ('Parking ticket','Fast Track'):
            self.assertFalse(v.concert(dict(self.tm,title='Anna K. | '+label)))
        self.assertTrue(v.concert(dict(self.tm,title='Fast Track Music Festival')))

    def test_meetfactory_explicit_fee_and_time(self):
        html = """<h1><span itemprop="name">Live Nation: Iceage</span></h1>
          <meta itemprop="startDate" content="2027-02-07T20:00">
          <p>Vstupenky: 600 Kč + poplatky v předprodeji</p><footer>Dotace 900 Kč</footer>"""
        event = dict(self.tm,title='Iceage',venue='MeetFactory',date='2027-02-07')
        self.assertEqual(v.meet_price(html,event),600)
        self.assertIsNone(v.meet_price(html,dict(event,time='19:00')))
        self.assertIsNone(v.meet_price(html,dict(event,title='Different Band')))
        self.assertIsNone(v.meet_price(html.replace('Vstupenky:', 'VIP:'),event))
