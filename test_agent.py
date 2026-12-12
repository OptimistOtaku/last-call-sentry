import unittest
from datetime import datetime, timedelta
from agent import CASES, MINIMUM, UTC, fixtures, gap, ZoneInfo

class TestDepartureSearch(unittest.TestCase):
    def test_bad_search_reproduces_both_directions(self):
        for case, wrong, right in zip(CASES,[80,-20,50,20,29],[20,40,20,20,29]):
            a,t = fixtures(case)
            self.assertEqual(gap(a,t['A'],False),wrong)
            self.assertEqual(gap(a,t['A'],True),right)

    def test_earliest(self):
        for case,key in zip(CASES,'BABBB'):
            a,t = fixtures(case)
            self.assertEqual(next(k for k,d in t.items() if gap(a,d,True)>=MINIMUM),key)

    def test_round_trip_across_2026(self):
        for name in set(c[0] for c in CASES.values()):
            tz = ZoneInfo(name)
            epoch = datetime(2026,1,1,tzinfo=UTC)
            for hour in range(365*24):
                start = epoch+timedelta(hours=hour,minutes=45)
                for mins in (29,30,31,70):
                    end = start+timedelta(minutes=mins)
                    self.assertEqual(gap(start.astimezone(tz),end.astimezone(tz),True),mins)

if __name__=='__main__':
    unittest.main()
