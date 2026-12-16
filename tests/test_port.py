"""Порт программы (сборка 73): 8765 занят у пользователей прошивкой Blackbox на Move — программа на своём порту."""
import unittest

import app


class Port(unittest.TestCase):
    def test_default_port_not_blackbox(self):
        self.assertEqual(app.DEFAULT_PORT, 28765)
        self.assertNotEqual(app.DEFAULT_PORT, 8765)
