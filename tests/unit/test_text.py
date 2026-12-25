import unittest
from wuwa_story.text import render_text, guide_text, format_templates
from wuwa_story.output.render import event_line


class RenderingTests(unittest.TestCase):
    def test_female_branch_is_not_pronoun_guessing(self):
        self.assertEqual(render_text('{PlayerName}，{Male=哥哥;Female=姐姐}，{TA}来了。'),
                         '漂泊者，姐姐，她来了。')
        self.assertEqual(render_text('{Male=她;Female=他}'), '他')
        self.assertEqual(render_text('{FEMALE=女士;MALE=先生}'), '女士')
        self.assertEqual(render_text('{Male=哥哥;Female={PlayerName}}'), '漂泊者')
        self.assertEqual(render_text('他与她：{0}、{未知}'), '他与她：{0}、{未知}')

    def test_display_preserves_raw_text(self):
        raw = '{PlayerName}{Male=哥哥;Female=姐姐}'
        event = {"kind": "dialogue", "display_name": "{PlayerName}", "raw_text": raw}
        self.assertEqual(event_line(event), "漂泊者：漂泊者姐姐")
        self.assertEqual(event["raw_text"], raw)


class TemplateTests(unittest.TestCase):
    def test_input_arguments_use_labels_without_selecting_a_device(self):
        value = {'text': '按{0}并推动{1}', 'source_table': 'guidetips',
                 'format_argument_candidates': {'2': ['跳跃', '1#MoveForward'],
                                                '3': ['跳跃', '0#MoveForward']}}
        self.assertEqual(guide_text(value), '按【跳跃】并推动【前后移动】')
        self.assertEqual(guide_text({'text': '按{0}', 'source_table': 'guidetips'}), '按【操作键】')
        self.assertEqual(format_templates('奖励{0}'), '奖励【参数1】')

    def test_dynamic_names_use_values_or_descriptive_placeholders(self):
        token = '{Cus:Var,VarType=Global Key=main_team_name}'
        self.assertEqual(format_templates(token), '【队伍名称】')
        self.assertEqual(format_templates(token, {('global', 'main_team_name'): '呼啸浪潮'}), '呼啸浪潮')
        self.assertEqual(format_templates('{unknown}'), '{unknown}')
