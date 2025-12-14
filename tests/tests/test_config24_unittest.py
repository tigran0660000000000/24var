import unittest
import xml.etree.ElementTree as ET

from script import (
    ConfigLexer,
    ConfigParser,
    strip_multiline_comments,
    build_xml_tree,
)


class ConfigLangTests(unittest.TestCase):
    # ---- ВСПОМОГАТЕЛЬНЫЕ МЕТОДЫ ----

    def parse_value(self, text: str):
        text = strip_multiline_comments(text)
        lexer = ConfigLexer()
        parser = ConfigParser()
        return parser.parse(lexer.tokenize(text))

    def xml_as_python(self, root: ET.Element):
        def convert(el: ET.Element):
            if el.tag == "config":
                return convert(list(el)[0])
            if el.tag == "number":
                return int(el.text)
            if el.tag == "string":
                return el.text or ""
            if el.tag == "array":
                result = []
                for item in el.findall("item"):
                    child = list(item)[0]
                    result.append(convert(child))
                return result
            raise AssertionError(f"unexpected tag: {el.tag!r}")

        return convert(root)

    # ---- ПРОСТЫЕ КОНСТРУКЦИИ ----

    def test_single_number(self):
        value = self.parse_value("42")
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), 42)

    def test_negative_number(self):
        value = self.parse_value("-15")
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), -15)

    def test_single_string(self):
        value = self.parse_value('"hello"')
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), "hello")

    def test_string_with_escape(self):
        value = self.parse_value(r'"line1\nline2"')
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), "line1\nline2")

    # ---- МАССИВЫ И ВЛОЖЕННЫЕ МАССИВЫ ----

    def test_simple_array_of_numbers(self):
        value = self.parse_value("{ 1, 2, 3 }")
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [1, 2, 3])

    def test_array_of_mixed_values(self):
        value = self.parse_value('{ 1, "abc", -5 }')
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [1, "abc", -5])

    def test_nested_arrays(self):
        value = self.parse_value("{ 1, { 2, 3 }, { {4}, 5 } }")
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [1, [2, 3], [[4], 5]])

    # ---- КОНСТАНТЫ ----

    def test_const_number_and_usage(self):
        src = """
        def X = 10
        ?[X]
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), 10)

    def test_const_array_and_usage(self):
        src = """
        def A = { 1, 2, 3 }
        ?[A]
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [1, 2, 3])

    def test_multiple_consts_and_usage_in_array(self):
        src = """
        def PORT = 8080
        def MSG = "OK"
        { 1, ?[PORT], ?[MSG] }
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [1, 8080, "OK"])

    def test_nested_const_array_usage(self):
        src = """
        def INNER = { 1, 2 }
        def OUTER = { ?[INNER], 3 }
        ?[OUTER]
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [[1, 2], 3])

    def test_undefined_constant_raises(self):
        src = "{ ?[NO_SUCH_CONST] }"
        with self.assertRaises(NameError):
            self.parse_value(src)

    # ---- КОММЕНТАРИИ ----

    def test_single_line_comment_ignored(self):
        src = """
        -- это комментарий
        123
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), 123)

    def test_multiline_comment_ignored(self):
        src = """
        |#
          многострочный
          комментарий
        #|
        7
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), 7)

    def test_comments_mixed_with_code(self):
        src = """
        -- константа X
        def X = 5

        |# длинный
           многострочный
           комментарий
        #|

        def ARR = { 1, 2, ?[X] }

        { ?[X], ?[ARR] }   -- результат
        """
        value = self.parse_value(src)
        root = build_xml_tree(value)
        self.assertEqual(self.xml_as_python(root), [5, [1, 2, 5]])

    # ---- ВСЁ ВМЕСТЕ, С ВЛОЖЕННОСТЬЮ ----

    def test_full_language_features_nested(self):
        src = r'''
        -- пример, который использует все конструкции

        |#
          Описание конфигурации:
          - константы
          - массивы
          - строки и числа
          - однострочные и многострочные комментарии
        #|

        def NAME = "service"
        def PORT = 8000
        def ADDR = { "127.0.0.1", "0.0.0.0" }
        def CFG  = { ?[NAME], ?[PORT], ?[ADDR], { 1, 2, { 3, 4 } } }

        { ?[CFG], "done" }
        '''

        value = self.parse_value(src)
        root = build_xml_tree(value)
        result = self.xml_as_python(root)

        self.assertEqual(
            result,
            [
                ["service", 8000, ["127.0.0.1", "0.0.0.0"], [1, 2, [3, 4]]],
                "done",
            ],
        )


if __name__ == "__main__":
    unittest.main()
