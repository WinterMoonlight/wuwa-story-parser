import unittest
from types import SimpleNamespace

from wuwa_story.engine.route import annotate_tree, evaluate, project


def line(idx, options=(), actions=()):
    return {"Id": idx, "offset": idx * 2, "type": 0, "WhoId": 1, "TidTalk": "line",
            "options": options, "actions": actions}


def option(target):
    return {"TidTalkOption": "option", "actions": [{"name": "JumpTalk", "target": target}]}


def walk(items, choices=None, context=None):
    speakers = SimpleNamespace(identify=lambda _: {"display_name": "A", "name_source": {"name": "A"}})
    return project(items, "state", 1, choices or {}, context or {"variables": {}},
                   {"line": "line", "option": "choose"}, speakers)


class TestRoute(unittest.TestCase):
    def test_non_contiguous_and_zero_id(self):
        items = [line(0, [option(21), option(10)]), line(10, actions=[{"name": "FinishTalk"}]), line(21)]
        self.assertEqual(walk(items)["visited"], [0, 21])
        self.assertEqual(walk(items, {"state:0": 1})["visited"], [0, 10])
        with self.assertRaises(ValueError):
            walk(items, {"state:0": 2})

    def test_progress_and_cycle(self):
        menu = line(1, [option(1), option(5)])
        self.assertEqual(walk([menu, line(5)])["visited"], [1, 1, 5])
        result = walk([line(1, actions=[{"name": "JumpTalk", "target": 1}])])
        self.assertEqual(result["gaps"][0]["kind"], "cycle")
        self.assertEqual(walk([line(1, [option(7)])])["gaps"][0]["kind"], "missing_target")

    def test_guard_is_unknown_until_observed(self):
        guard = {"mode": 0, "tests": [{"type": "CompareVar", "comparison": 0,
                 "left": {"scope": 1, "name": "flag"}, "right": {"value": False}}]}
        items = [line(0, [dict(option(3), guard=guard)]), line(3)]
        self.assertEqual(walk(items)["gaps"][0]["kind"], "unresolved_menu")
        self.assertEqual(walk(items, context={"variables": {"1:flag": False}})["visited"], [0, 3])
        self.assertIsNone(evaluate(guard, {}))
        self.assertFalse(evaluate(guard, {"variables": {"1:flag": True}}))

    def test_item_gate_and_tree_exclusion(self):
        gate = {"mode": 0, "tests": [{"type": "CheckItems", "comparison": 2,
                "items": [{"id": 8, "count": 2}]}]}
        self.assertIsNone(evaluate(gate, {}))
        self.assertTrue(evaluate(gate, {"items": {"8": 2}}))
        nodes = [{"Id": 1, "Type": "ConditionSelector", "ParentNodeId": None, "path": []},
                 {"Id": 2, "Type": "Sequence", "ParentNodeId": 1, "path": [0], "branch_condition": gate},
                 {"Id": 3, "Type": "ChildQuest", "ParentNodeId": 2, "path": [0, 0]}]
        self.assertTrue(annotate_tree(nodes, {"items": {"8": 1}})[3]["excluded"])
        self.assertFalse(annotate_tree(nodes, {})[3]["excluded"])
