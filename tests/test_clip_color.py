"""Сборка 68 (отчёт друга 30.11): цвет клипа — всегда цвет его дорожки, как у Move (175 клипов из 175 в проектах Alex).
Раньше новый клип брал цвет у первого клипа проекта (обычно дорожка 1 — «все красные»), а перенесённый — у старой дорожки."""
import copy
import unittest

import app
import loops
from tests.test_clip_ops import cell, song


def colored():
    s = song()
    for i, c in enumerate((3, 9, 15, 21)):                # у каждой дорожки свой цвет
        s["tracks"][i]["color"] = c
    s["tracks"][0]["clipSlots"][0]["clip"]["color"] = 3
    s["tracks"][2]["clipSlots"][1]["clip"]["color"] = 15
    return s


class ClipColor(unittest.TestCase):
    def test_generated_clip_gets_its_track_color(self):
        s = app.put_clip(colored(), 2, 0, [{"noteNumber": 36, "startTime": 0.0, "duration": 0.25, "velocity": 100.0}], 4)
        self.assertEqual(cell(s, 2, 0)["color"], 15)          # дорожка 2, а не 3 с клипа-образца дорожки 0

    def test_generated_clip_on_other_melodic_track(self):
        s = app.put_clip(colored(), 3, 0, [{"noteNumber": 60, "startTime": 0.0, "duration": 1.0, "velocity": 100.0}], 4)
        self.assertEqual(cell(s, 3, 0)["color"], 21)

    def test_moved_clip_takes_destination_color(self):
        s = app.clip_op(colored(), "move", (0, 0), (3, 1))
        self.assertEqual(cell(s, 3, 1)["color"], 21)

    def test_swap_recolors_both(self):
        s = colored()
        s["tracks"][3]["clipSlots"][1]["clip"] = copy.deepcopy(cell(s, 0, 0))
        s["tracks"][3]["clipSlots"][1]["clip"]["color"] = 21
        s = app.clip_op(s, "swap", (0, 0), (3, 1))
        self.assertEqual((cell(s, 0, 0)["color"], cell(s, 3, 1)["color"]), (3, 21))

    def test_track_without_color_keeps_clip_color(self):
        s = colored()
        del s["tracks"][3]["color"]
        s = app.clip_op(s, "copy", (0, 0), (3, 1))
        self.assertEqual(cell(s, 3, 1)["color"], 3)

    def test_audio_loop_gets_track_color_not_template(self):
        clip = loops.audio_clip({"color": 3, "isEnabled": True}, "Samples/UPLOAD/a.wav", 120.0, 8, None, 9)
        self.assertEqual(clip["color"], 9)


if __name__ == "__main__":
    unittest.main()
