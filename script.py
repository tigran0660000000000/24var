#!/usr/bin/env python3
"""
Вариант №24. Конфигурационное управление.

Инструмент командной строки для учебного конфигурационного языка (вариант 24).

- Вход: файл с текстом на учебном языке (ключ -i / --input).
- Выход: XML в стандартный вывод.

Требуется библиотека sly:
    pip install sly
"""

import argparse
import re
import sys
import xml.etree.ElementTree as ET

from sly import Lexer, Parser


# ---------- ЛЕКСЕР ----------

class ConfigLexer(Lexer):
    # Имена токенов
    tokens = { 'NAME', 'NUMBER', 'STRING', 'DEF' }

    # Односимвольные лексемы, которые можно использовать в грамматике Parser
    literals = { '{', '}', ',', '=', '[', ']', '?' }

    # Пробелы/табуляция игнорируются
    ignore = ' \t\r'

    # Однострочные комментарии: -- Это однострочный комментарий
    @_(r'--.*')
    def COMMENT(self, t):
        pass

    # Подсчёт строк (для сообщений об ошибках)
    @_(r'\n+')
    def newline(self, t):
        self.lineno += len(t.value)

    # Ключевое слово def
    @_(r'def')
    def DEF(self, t):
        return t

    # Имена: [_A-Z][_a-zA-Z0-9]*
    @_(r'[_A-Z][_a-zA-Z0-9]*')
    def NAME(self, t):
        return t

    # Числа: [+-]?\d+
    @_(r'[+-]?\d+')
    def NUMBER(self, t):
        t.value = int(t.value)
        return t

    # Строки: "Это строка"
    @_(r'"([^"\\]|\\.)*"')
    def STRING(self, t):
        # Убираем кавычки и обрабатываем escape-последовательности
        raw = t.value[1:-1]
        t.value = bytes(raw, 'utf-8').decode('unicode_escape')
        return t

    # Ошибки лексера
    def error(self, t):
        raise SyntaxError(f"Illegal character {t.value[0]!r} at line {self.lineno}")


# ---------- ПАРСЕР ----------

class ConfigParser(Parser):
    tokens = ConfigLexer.tokens

    # Без отладочного файла
    debugfile = None

    def __init__(self):
        # Таблица констант: имя -> значение (Python-объект)
        self.consts = {}

    # program : const_list value
    @_('const_list value')
    def program(self, p):
        return p.value

    # const_list : const_list const_def
    @_('const_list const_def')
    def const_list(self, p):
        return None

    # const_list : (пусто)
    @_('')
    def const_list(self, p):
        return None

    # const_def : DEF NAME "=" value
    @_('DEF NAME "=" value')
    def const_def(self, p):
        self.consts[p.NAME] = p.value
        return None

    # ----- значения -----

    @_('NUMBER')
    def value(self, p):
        return p.NUMBER

    @_('STRING')
    def value(self, p):
        return p.STRING

    @_('array')
    def value(self, p):
        return p.array

    # Подстановка константы: ?[имя]
    @_('"?" "[" NAME "]"')
    def value(self, p):
        name = p.NAME
        if name not in self.consts:
            raise NameError(f"Undefined constant {name!r}")
        return self.consts[name]

    # ----- массивы -----

    # array : { value_list }
    @_('"{" value_list "}"')
    def array(self, p):
        return p.value_list

    # value_list : (пусто)
    @_('')
    def value_list(self, p):
        return []

    # value_list : value_items
    @_('value_items')
    def value_list(self, p):
        return p.value_items

    # value_items : value_items , value
    @_('value_items "," value')
    def value_items(self, p):
        return p.value_items + [p.value]

    # value_items : value
    @_('value')
    def value_items(self, p):
        return [p.value]

    # ----- обработка ошибок -----

    def error(self, tok):
        if tok is None:
            raise SyntaxError("Syntax error: unexpected end of input")
        raise SyntaxError(
            f"Syntax error at line {tok.lineno}, "
            f"token={tok.type}, value={tok.value!r}"
        )


# ---------- ПРЕОБРАЗОВАНИЕ В XML ----------

def value_to_xml(value):
    """
    Преобразует Python-представление значения в XML-элемент.

    Соглашение:
      - число  -> <number>42</number>
      - строка -> <string>hello</string>
      - массив -> <array><item>...</item>...</array>
    """
    if isinstance(value, list):
        arr_el = ET.Element('array')
        for item_val in value:
            item_el = ET.SubElement(arr_el, 'item')
            child_el = value_to_xml(item_val)
            item_el.append(child_el)
        return arr_el
    elif isinstance(value, str):
        el = ET.Element('string')
        el.text = value
        return el
    elif isinstance(value, int):
        el = ET.Element('number')
        el.text = str(value)
        return el
    else:
        raise TypeError(f"Unsupported value type: {type(value)!r}")


def build_xml_tree(value):
    root = ET.Element('config')
    root.append(value_to_xml(value))
    return root


def indent(elem, level: int = 0):
    """Красивое форматирование XML (отступы и переводы строк)."""
    i = "\n" + level * "  "
    if len(elem):
        if not elem.text or not elem.text.strip():
            elem.text = i + "  "
        for child in elem:
            indent(child, level + 1)
        if not child.tail or not child.tail.strip():
            child.tail = i
    else:
        if level and (not elem.tail or not elem.tail.strip()):
            elem.tail = i


# ---------- ПРЕДОБРАБОТКА МНОГОСТРОЧНЫХ КОММЕНТАРИЕВ ----------

# |#
# Это многострочный
# комментарий
# #|
MULTILINE_COMMENT_RE = re.compile(r'\|\#.*?\#\|', re.S)


def strip_multiline_comments(text: str) -> str:
    """Удаляем многострочные комментарии вида |# ... #| перед лексическим разбором."""
    return MULTILINE_COMMENT_RE.sub('', text)


# ---------- CLI ----------

def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        description="Транслятор учебного конфигурационного языка (вариант 24) в XML"
    )
    parser.add_argument(
        "-i", "--input",
        required=True,
        help="путь к входному файлу с конфигурацией",
    )
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_args(argv)

    # читаем файл
    try:
        with open(args.input, encoding='utf-8') as f:
            source = f.read()
    except OSError as e:
        print(f"Не удалось открыть файл {args.input!r}: {e}", file=sys.stderr)
        return 1

    # удаляем многострочные комментарии; однострочные режет лексер
    source = strip_multiline_comments(source)

    lexer = ConfigLexer()
    parser = ConfigParser()

    try:
        value = parser.parse(lexer.tokenize(source))
    except (SyntaxError, NameError, TypeError) as e:
        print(f"Ошибка: {e}", file=sys.stderr)
        return 1

    root = build_xml_tree(value)
    indent(root)
    tree = ET.ElementTree(root)

    # XML в stdout как требует задание
    tree.write(sys.stdout.buffer, encoding='utf-8', xml_declaration=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
