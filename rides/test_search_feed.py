import unittest
from datetime import datetime, timedelta
from .search_feed import prepare_feed, sort_key
from .timeparse import TZ

NOW = datetime(2026,12,17,16,30,30,tzinfo=TZ)


def post(hour, day=0, **kw):
    at = (NOW.replace(hour=hour, minute=0, second=0)+timedelta(days=day)).timestamp()
    return dict(dict(kind='driver', trip_at=at, expires_at=at+3600, ts=NOW.timestamp()-300,
                     from_place='Кишинёв', to_place='Тирасполь', has_time=True,
                     phone='068123456', chat='A'), **kw)


def feed(*rows):
    return sorted(prepare_feed(rows, NOW, lambda p:p.get('phone')),key=sort_key)


class SearchFeed(unittest.TestCase):
    def test_order(self):
        items=feed(post(7,1), post(16), post(10), post(17,phone=None), post(18), post(19,has_time=False),
                   post(19,-1), post(6,2))
        self.assertEqual([p['_section'] for p in items],
                         ['upcoming','upcoming','uncertain','past','past','future','future'])
        self.assertEqual([datetime.fromtimestamp(p['trip_at'],TZ).hour for p in items],[17,18,19,16,10,7,6])

    def test_time(self):
        self.assertEqual(feed(post(16,trip_at=NOW.timestamp()-30))[0]['_section'],'upcoming')
        for age, section in [(20,'upcoming'),(30,'uncertain')]:
            row=post(16,has_time=False,when_label='сейчас',ts=NOW.timestamp()-age*60)
            self.assertEqual(feed(row)[0]['_section'],section)

    def test_duplicates(self):
        items=feed(post(17),post(17,chat='B',phone='+373 68 123 456'),post(17,chat='C'),post(18),post(17,1))
        self.assertEqual(len(items),3)
        self.assertEqual(items[0]['also'],['B','C'])

    def test_separate(self):
        self.assertEqual(len(feed(post(17),post(17,kind='passenger'),post(17,phone='+380968123456'),
                                  post(17,from_place='Тирасполь',to_place='Кишинёв'))),4)
        self.assertEqual(len(feed(post(17,phone=None,author_id=1),post(17,phone=None,author_id=2))),2)


class SearchEndpoint(unittest.IsolatedAsyncioTestCase):
    async def test_days(self):
        from unittest.mock import AsyncMock, patch
        from aiohttp import web
        from aiohttp.test_utils import TestClient, TestServer
        from . import webapp

        db = AsyncMock()
        db.recent_posts.return_value = []
        db.posts_for_stats.return_value = []
        rows = [post(17), post(17,chat='B'), post(15), post(14,has_time=False), post(8,1), post(7,2)]
        for i,row in enumerate(rows):
            row.update(id=i+1, places=['Кишинёв','Тирасполь'],source='group',text='Есть места')
        db.search_posts.return_value = rows
        app = web.Application()
        webapp.make_webapp(app, db, None)
        with patch.object(webapp, 'check_init_data', return_value={'id': 11}), \
                patch.object(webapp, 'datetime', wraps=datetime) as clock:
            clock.now.return_value = NOW
            async with TestClient(TestServer(app)) as client:
                for day, expected in [('all',['upcoming','uncertain','past','future','future']),
                                      ('today',['upcoming','uncertain','past']),
                                      ('tomorrow',['future']),('2026-12-19',['future'])]:
                    res = await client.get('/app/api/rides',params={'from':'Кишинёв','to':'Тирасполь','day':day})
                    self.assertEqual(res.status, 200)
                    data = await res.json()
                    self.assertEqual([x['section'] for x in data['items']],expected)
                    self.assertEqual(data['counts']['all'],3)
                    self.assertEqual(data['counts']['today'],1)
