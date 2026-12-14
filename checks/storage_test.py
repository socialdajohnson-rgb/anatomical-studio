from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
import storage as s


class Storage(unittest.TestCase):
    def test_decimal_ceiling(self):
        self.assertEqual(s.LIMIT, 10**12)
        self.assertTrue(s.budget(s.LIMIT-10, 2*s.LIMIT, 10)['fits'])
        self.assertFalse(s.budget(s.LIMIT-10, 2*s.LIMIT, 11)['fits'])

    def test_other_users_of_disk(self):
        self.assertTrue(s.budget(10, s.FREE_FLOOR+1, 1)['fits'])
        self.assertFalse(s.budget(10, s.FREE_FLOOR+1, 2)['fits'])
        self.assertFalse(s.budget(0, 0)['fits'])

    def test_over_limit(self):
        result=s.budget(s.LIMIT+1, 2*s.LIMIT)
        self.assertFalse(result['fits'])
        self.assertEqual(result['usable_bytes'],0)

    def test_known_sizes_only(self):
        for x in [None, True, -1, 0.5, '1']:
            with self.assertRaises(ValueError):
                s.budget(0, s.LIMIT, x)


if __name__ == '__main__':
    unittest.main()
