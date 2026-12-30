"""Plain text formatting shared by task titles, media and reading output."""
import re

TOKEN = re.compile(r'\{([^{}]*)\}')


def render_text(text, gender="female"):
    def replace(match):
        token = match.group(1)
        if token.casefold() == 'playername':
            return '漂泊者'
        if token == 'TA':
            return '他' if gender == 'male' else '她'
        fields = token.split(';')
        pairs = [field.partition('=') for field in fields]
        if (len(pairs) == 2 and all(p[1] for p in pairs)
                and {p[0].strip().casefold() for p in pairs} == {'male', 'female'}):
            return next(p[2] for p in pairs if p[0].strip().casefold() == gender)
        return match.group(0)
    # Inner tokens (e.g. PlayerName inside a gender branch) resolve first.
    while True:
        rendered = TOKEN.sub(replace, text)
        if rendered == text:
            return rendered
        text = rendered





TAG = re.compile(r'''</?[A-Za-z][\w:-]*(?=[\s=/>])(?:"[^"\r\n]*"|'[^'\r\n]*'|[^'"<>])*?>''')
ANNOTATION_TAG = re.compile(r'</?ano(?=[=>\s])', re.IGNORECASE)
ANNOTATION_PAIR = re.compile(r'<ano=([^<>\r\n]+)>([^<>]*)</ano>', re.IGNORECASE)
LINE_BREAK = re.compile(r'<br\s*/?>', re.IGNORECASE)


def reading_markup(text):
    """Keep visible wording, annotation glosses and explicit line breaks."""
    text = LINE_BREAK.sub('\n', text)
    # Keep annotation pairs until their glosses have been converted to text.
    text = TAG.sub(lambda match: match[0] if ANNOTATION_TAG.match(match[0]) else '', text)
    while True:
        rendered = ANNOTATION_PAIR.sub(
            lambda match: match.group(2) + '〔' + match.group(1) + '〕', text)
        if rendered == text:
            return TAG.sub('', rendered)
        text = rendered


VARIABLE = re.compile(r'Cus:Var,\s*VarType=(Global|Self)\s+Key=([^\s{}]+)', re.IGNORECASE)
AXIS_LABELS = {'MoveForward': '前后移动', 'MoveRight': '左右移动',
               'LookUp': '上下视角', 'Turn': '左右视角'}
VARIABLE_LABELS = {'main_team_name': '队伍名称'}


def format_templates(text, named_values=None, argument_candidates=None, input_context=False):
    """Use supplied values or explicit readable labels for unresolved fields."""
    named_values = named_values or {}
    argument_candidates = argument_candidates or {}

    def replace(match):
        token = match.group(1)
        if token.isdigit():
            index = int(token)
            labels = []
            for values in argument_candidates.values():
                if index >= len(values):
                    continue
                value = values[index].split('#')[-1]
                label = AXIS_LABELS.get(value, value)
                if label and label not in labels:
                    labels.append(label)
            if labels:
                return '【' + '／'.join(labels) + '】'
            return '【操作键】' if input_context else f'【参数{index + 1}】'
        variable = VARIABLE.fullmatch(token)
        if variable:
            scope, key = variable.groups()
            value = named_values.get((scope.casefold(), key))
            if value is not None:
                return value
            return '【' + VARIABLE_LABELS.get(key, '变量 ' + key) + '】'
        return match.group(0)

    return TOKEN.sub(replace, render_text(text))


def guide_text(value):
    return format_templates(value.get('text', ''),
                            argument_candidates=value.get('format_argument_candidates'),
                            input_context=value.get('source_table') in {'guidetips', 'guidefocusnew', 'guidetutorialpage'})



def clean(text):
    return reading_markup(format_templates((text or "").removeprefix("{message}"))).strip()
