"""A file is refused for `##` near a probe or a pragma only when the project's names could make one.

The include check refused any file that had `##` anywhere and a word such as `__has_cpp_attribute`
anywhere, and any file that had `##` and `_Pragma`. On 39 real libraries those two rules refused 22
files, and with them every file that can open one: robin_hood.h has
`#define ROBIN_HOOD(x) ROBIN_HOOD_PRIVATE_DEFINITION_##x()` and asks `__has_cpp_attribute`.

`##` joins whole names, and only names written somewhere in the project's code. When no two or more of
them spell a probe's name, no `##` can make one. Everything here is text only; no compiler is started.
"""

import unittest

from mission_control_next.llvm_clang import local_analysis
from mission_control_next.llvm_clang import translation_tokens as words
from mission_control_next.llvm_clang.translation_tokens import includes_safe, project_macros

MAIN = "int main(void){return 0;}\n"
PASTE = "#define KIT(x) KIT_PRIVATE_##x()\n"
ASKS = "#if defined(__has_cpp_attribute)\n#endif\n"
ROBIN_HOOD = PASTE + ASKS + MAIN
DIAGNOSTIC = "#define KIT_PRAGMA(x) _Pragma(#x)\nKIT_PRAGMA(GCC diagnostic push)\n"
PROBE = "A file probe assembled from pasted tokens"
PRAGMA = "A pragma assembled from pasted tokens"


def names(text):
    return words._code_names(words.tokens(text.encode(), words.INCLUDE_CHECK_TOKENS))


def why(files, name="main.c", known=True):
    """Why the include check refuses one file of a project, or None when it lets it through."""
    raw = {n: text.encode() for n, text in files.items()}
    try:
        includes_safe({name: raw[name]}, project_macros(raw) if known else None)
    except ValueError as error:
        return str(error)
    return None


class WhatCountsAsAName(unittest.TestCase):
    def test_names_in_code(self):
        self.assertEqual(names("int alpha = beta(gamma);\n"), {"int", "alpha", "beta", "gamma"})

    def test_the_word_after_a_lines_hash_is_not_one(self):
        self.assertEqual(names('#include "kit.h"\n'), set())
        self.assertEqual(names("#  include <kit/all.h>\n"), {"kit", "all", "h"})
        self.assertEqual(names("#define X include\n"), {"X", "include"}, "what a macro holds is")
        self.assertEqual(names("#if include\n#endif\n"), {"include"}, "what a line asks about is")
        self.assertEqual(names("int a; # include\n"), {"int", "a", "include"}, "a # that is not first on its line")
        self.assertEqual(names("#define X(a) # a include\n"), {"X", "a", "include"})

    def test_comments_and_strings_are_not_counted(self):
        self.assertEqual(
            names('int a; /* has include */ // __has_\nchar *s = "__has_ include";\n'), {"int", "a", "char", "s"}
        )

    def test_a_string_that_runs_over_a_line_end_is(self):
        # Clang ends it with the line and reads the next line as code. We read on, so we count its words.
        self.assertLessEqual({"__has_", "include"}, names('char *s = "open\n__has_ include "; int a;\n'))
        self.assertLessEqual({"__has_", "include"}, names('const char *s = R"(\n__has_ include\n)";\n'))

    def test_a_comment_that_opens_on_a_hash_line_is(self):
        # `#error x /*`: to Clang the rest of the line is the message and no comment opens.
        self.assertLessEqual({"__has_", "include"}, names("#error x /*\n__has_ include\n*/\n"))
        self.assertLessEqual({"__has_", "include"}, names("#if __has_include(<a/*b>)\n__has_ include */\n#endif\n"))

    def test_a_comment_that_opens_on_a_line_with_a_quote_is(self):
        # `0'0'/*'` in C++: to Clang the number 0'0 and then the character '/*'.
        self.assertLessEqual({"__has_", "include"}, names("int a = 0'0'/*';\n__has_ include */;\n"))
        self.assertLessEqual({"__has_"}, names('char *s = "x"; /* __has_\n */\n'))

    def test_an_ordinary_block_comment_is_not(self):
        self.assertEqual(names("int a;\n/*\n * __has_ include _ __\n */\nint b;\n"), {"int", "a", "b"})


def in_conditions(text):
    return words._condition_names(words.tokens(text.encode(), words.INCLUDE_CHECK_TOKENS))


class WhatCanTakePartInAnIf(unittest.TestCase):
    """A probe only works inside an `#if` or `#elif`. The words there, and on `#define` lines, are all it can use."""

    def test_the_three_kinds_of_line(self):
        self.assertEqual(in_conditions("#if alpha > beta\n#elif gamma\n#endif\n"), {"alpha", "beta", "gamma"})
        self.assertEqual(in_conditions("#define KIT delta + epsilon\n"), {"KIT", "delta", "epsilon"})
        self.assertEqual(in_conditions("#  if alpha\n# define KIT beta\n#endif\n"), {"alpha", "KIT", "beta"})

    def test_not_ordinary_code_and_not_the_other_hash_lines(self):
        code = "int __has_ = include(_, has);\nstruct s { int next; };\n"
        self.assertEqual(in_conditions(code), set())
        others = '#ifdef __has_\n#ifndef include\n#undef _\n#include "has.h"\n#pragma once\n#line 3\n#endif\n#endif\n'
        self.assertEqual(in_conditions(others), set())
        self.assertEqual(in_conditions("int a; # define B __has_\n"), set(), "a # that is not first on its line")

    def test_a_hash_line_as_clang_sees_it(self):
        self.assertEqual(in_conditions("/* c */ #define A __has_\n"), {"A", "__has_"}, "after a comment")
        self.assertEqual(in_conditions("/* c\n   d */ #define A __has_\n"), {"A", "__has_"})
        # A comment that ends on a later line does not end the line for Clang.
        self.assertEqual(
            in_conditions("#define A x /* c\n d */ __has_ /* e\n */ include\nint y;\n"), {"A", "x", "__has_", "include"}
        )
        self.assertEqual(in_conditions("#if x /* c\n */ && __has_\n#endif\n"), {"x", "__has_"})

    def test_a_macros_parameters_are_not_its_words(self):
        self.assertEqual(in_conditions("#define CAT(a, b) a##b\n"), {"CAT"})
        self.assertEqual(in_conditions("#define F(_) std::abort()\n"), {"F", "std", "abort"})
        self.assertEqual(in_conditions("#define F(first, ...) first __VA_ARGS__ rest\n"), {"F", "__VA_ARGS__", "rest"})
        self.assertEqual(in_conditions("#define F( _ , next ) _ next other\n"), {"F", "other"})

    def test_only_when_the_bracket_touches_the_name(self):
        self.assertEqual(in_conditions("#define F (_) x\n"), {"F", "_", "x"}, "a space: `(_) x` is the macro's text")
        self.assertEqual(in_conditions("#define F/**/(_) x\n"), {"F", "_", "x"}, "a comment is a space to Clang")
        self.assertEqual(in_conditions("#define F(_ x\n"), {"F", "_", "x"}, "no closing bracket")
        self.assertEqual(in_conditions("#if F(_)\n#endif\n"), {"F", "_"}, "only on a #define line")

    def test_where_our_reading_and_clangs_can_differ_every_word_counts(self):
        self.assertLessEqual(
            {"__has_", "include"}, in_conditions('char *s = "open\n#define A __has_ include "; int a;\n')
        )
        self.assertLessEqual({"__has_", "include"}, in_conditions("#error x /*\n#define A __has_ include\n*/\n"))
        self.assertLessEqual(
            {"__has_", "include"}, in_conditions("#if __has_include(<a/*b>)\n#define A __has_ include */\n#endif\n")
        )
        self.assertLessEqual({"__has_", "include"}, in_conditions("int a = 0'0'/*';\n#define A __has_ include */;\n"))
        self.assertLessEqual({"__has_"}, in_conditions('char *s = "x"; /* __has_\n */\n'))
        self.assertLessEqual({"__has_"}, in_conditions("#include <kit.h> /* __has_\n */\n"))
        self.assertLessEqual({"__has_"}, in_conditions("/* c */ #error x /* __has_\n */\n"), "a comment before the #")
        self.assertLessEqual({"__has_"}, in_conditions("#\n/* c */ # /* __has_\n */\n"), "a # with nothing after it")

    def test_a_less_than_sign_is_not_the_start_of_a_files_name(self):
        # oniguruma: `#define ONIG_SYN_OP2_ESC_V_VTAB (1U<<13) /* \\v as VTAB */`, 30 lines like it.
        self.assertEqual(in_conditions("#define FLAG (1U<<13) /* v as VTAB */\n"), {"FLAG"})
        self.assertEqual(in_conditions("#define FLAG (1 << 2) /* ID start: [_A-Za-z], next */\n"), {"FLAG"})
        self.assertEqual(in_conditions("#if a < b /* has include */\n#endif\n"), {"a", "b"})
        self.assertEqual(in_conditions("#define T(x) vector<x> /* of has */\n"), {"T", "vector"})
        # After a bracket or an #include it may be one.
        self.assertLessEqual({"__has_"}, in_conditions("#if CAT(p, q)(<a/*b>) /* __has_ */\n#endif\n"))
        self.assertLessEqual({"__has_"}, in_conditions("#define C __has_include(<a.h>) /* __has_ */\n"))
        self.assertLessEqual({"__has_"}, in_conditions("#  include <a.h> /* __has_ */\n"))
        self.assertLessEqual({"__has_"}, in_conditions("#include_next <a.h> /* __has_ */\n#import <b.h> /* in */\n"))

    def test_an_ordinary_comment_does_not(self):
        # md4c: `#define MD_FLAG_UNDERLINE 0x4000 /* Enable ... (and disables '_' for ...) */`.
        self.assertEqual(in_conditions("#define FLAG 0x4000 /* disables '_' for has include */\n"), {"FLAG"})
        self.assertEqual(in_conditions("int a;\n/*\n * __has_ include _ __\n */\n#if b /* __has_ */\n#endif\n"), {"b"})
        self.assertEqual(in_conditions('int a; /* it\'s __has_ */ int b; // "include"\n'), set())
        self.assertEqual(in_conditions("#define F 1 /* it's */ /* __has_ */\n"), {"F"}, "a quote inside a comment")


class WhatNamesCanSpell(unittest.TestCase):
    def could(self, *given, word="__has_include"):
        return words.could_paste(set(given), (word,))

    def test_two_or_more_names_end_to_end(self):
        self.assertTrue(self.could("__has_", "include"))
        self.assertTrue(self.could("__ha", "s_in", "clude"))
        self.assertTrue(self.could("_", "has", "include"), "a name may be used twice")
        self.assertTrue(self.could("__", "h", "a", "s", "_", "i", "n", "c", "l", "u", "d", "e"))
        self.assertTrue(self.could("__has_include", "_next", word="__has_include_next"))

    def test_not_one_name_alone_and_not_with_a_piece_missing(self):
        self.assertFalse(self.could("__has_include"), "written out, it is the other rules' to judge")
        self.assertFalse(self.could("__has_", "includes"))
        self.assertFalse(self.could("__has", "include"))
        self.assertFalse(self.could("__has_", "includ"), "one letter short at the end")
        self.assertFalse(self.could("_has_", "include"), "one letter short at the start")
        self.assertFalse(self.could("has_", "include"))
        self.assertFalse(self.could("__HAS_", "include"), "capitals are other letters")
        self.assertFalse(self.could())

    def test_the_name_clang_gives_an_underscore(self):
        self.assertFalse(self.could("_has_include"))
        self.assertTrue(self.could("__USER_LABEL_PREFIX__", "_has_include"))
        self.assertTrue(self.could("__USER_LABEL_", "PREFIX__", "_has_include"), "that name pasted together too")
        self.assertFalse(self.could("__USER_LABEL_PREFIX", "_has_include"))

    def test_a_name_written_with_a_number_is_any_name(self):
        self.assertTrue(self.could("\\u005f_has_include"))
        self.assertTrue(self.could("a\\u0062c"))

    def test_every_probe_and_every_pragma_word(self):
        self.assertTrue(words.could_paste({"__has_", "embed"}, words._PROBES))
        self.assertTrue(words.could_paste({"__has_include", "_", "next"}, words._PROBES))
        for pieces in (("include_", "alias"), ("__", "debug"), ("_Prag", "ma"), ("__prag", "ma")):
            self.assertTrue(words.could_paste(set(pieces), words._PRAGMA_WORDS), pieces)
            self.assertFalse(words.could_paste(set(pieces[:1]), words._PRAGMA_WORDS), pieces)
        self.assertFalse(words.could_paste({"GCC", "diagnostic", "push", "x"}, words._PRAGMA_WORDS))


class TheProbeRule(unittest.TestCase):
    def test_as_robin_hood_writes_it(self):
        self.assertIsNone(why({"main.c": ROBIN_HOOD}))
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD}, known=False), "without the project's names, as it was")

    def test_a_probe_pasted_together_is_refused(self):
        attack = '#define CAT(a, b) a##b\n#if CAT(__has_, include)("/etc/passwd")\n#endif\n' + MAIN
        self.assertIn(PROBE, why({"main.c": attack}))
        three = '#define CAT3(a, b, c) a##b##c\n#if CAT3(__ha, s_in, clude)("/etc/passwd")\n#endif\n' + ASKS + MAIN
        self.assertIn(PROBE, why({"main.c": three}))

    def test_the_pieces_may_be_in_any_file_of_the_project(self):
        project = {"main.c": ROBIN_HOOD, "other.h": "#define A __has_\n#define B include\n"}
        self.assertIn(PROBE, why(project))
        three = {"a.h": "#define P __ha\n", "b.h": "#if s_in\n#endif\n", "sub/c.h": "#if 0\n#elif clude\n#endif\n"}
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, **three}))
        del three["b.h"]
        self.assertIsNone(why({"main.c": ROBIN_HOOD, **three}), "one piece short")

    def test_names_in_ordinary_code_are_no_pieces_of_a_probe(self):
        # A probe only works inside an #if. What an #if works out is made of its own line and of #define
        # lines; the name of a variable never takes part.
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "other.h": "int __has_;\nint include;\n"}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "test.c": "int _ = 0;\nint has;\nint include;\n"}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "test.c": "#ifdef __has_\n#endif\n#undef include\n"}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "test.c": "void f(void) { g(__has_, include); }\n"}))

    def test_pieces_only_in_a_comment_or_a_string_are_none(self):
        self.assertIsNone(why({"main.c": ROBIN_HOOD + "/* __has_ include */\n"}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD + 'const char *s = "__has_ include";\n'}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "kit.h": '#include "include.h"\n', "include.h": "int __has_;\n"}))

    def test_pieces_where_our_reading_and_clangs_can_differ_are_pieces(self):
        for hidden in ("#error x /*\nint __has_; int include;\n*/\n", "int a = 0'0'/*';\n__has_ include */;\n"):
            with self.subTest(hidden=hidden):
                self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, "other.cpp": hidden}))

    def test_a_lone_underscore_that_is_pasted_keeps_the_old_rule(self):
        # utf8.h's tests have `#define UTF8_TEST_NAME3(set, name) set##_##name`. With `has` and `include`
        # on such lines too, `_`, `_`, `has`, `_`, `include` spells a probe.
        pasted = "#define NAME3(set, name) set##_##name\n"
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, "test.h": pasted + "#define H has\n#define I include\n"}))
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "test.h": pasted + "#define H has\n"}), "no `include`")

    def test_a_macros_own_parameter_is_no_piece(self):
        # frozen: `#define FROZEN_THROW_OR_ABORT(_) std::abort()`. The `_` stands for what it is handed.
        more = "#define H has\n#define I include\n"
        self.assertIsNone(why({"main.c": ROBIN_HOOD, "f.h": "#define THROW_OR_ABORT(_) abort()\n" + more}))
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, "f.h": "#define THROW_OR_ABORT (_) abort()\n" + more}))

    def test_a_file_without_the_two_together_is_never_refused_for_this(self):
        pieces = {"other.h": "#define A __has_\n#define B include\n"}
        self.assertIsNone(why({"main.c": MAIN, **pieces}))
        self.assertIsNone(why({"main.c": PASTE + MAIN, **pieces}))
        self.assertIsNone(why({"main.c": ASKS + MAIN, **pieces}))
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, **pieces}))

    def test_when_the_projects_text_is_not_known_nothing_is_let_through(self):
        raw = {"main.c": ROBIN_HOOD.encode()}
        for unknown in (None, {}, {"KIT": ["(x) KIT_PRIVATE_##x()"]}, dict(project_macros(raw))):
            with self.subTest(unknown=unknown):
                with self.assertRaisesRegex(ValueError, PROBE):
                    includes_safe(raw, unknown)
        self.assertIsNone(project_macros({"main.c": ROBIN_HOOD.encode(), "bad.h": b"\0int x;\n"}))
        self.assertIsNone(project_macros({"main.c": ROBIN_HOOD.encode(), "bad.h": b"int caf\xe9;\n"}))

    def test_the_other_rules_about_probes_are_as_they_were(self):
        self.assertIn("renamed __has_include", why({"main.c": PASTE + "#define HI __has_include\n" + MAIN}))
        self.assertIn("file probing", why({"main.c": PASTE + "#if __has_include_next(<a.h>)\n#endif\n" + MAIN}))
        self.assertIn("absolute", why({"main.c": PASTE + '#if __has_include("/etc/passwd")\n#endif\n' + MAIN}))
        self.assertIsNone(why({"main.c": PASTE + '#if __has_include("kit.h")\n#endif\n' + MAIN}))


class ThePragmaRule(unittest.TestCase):
    def test_a_macro_that_only_writes_a_diagnostic_pragma(self):
        self.assertIsNone(why({"main.c": PASTE + DIAGNOSTIC + MAIN}))
        self.assertIn(PRAGMA, why({"main.c": PASTE + DIAGNOSTIC + MAIN}, known=False), "as it was")

    def test_a_pragma_word_pasted_together_is_refused(self):
        for pieces in ("int include_; int alias;", "int __; int debug;", "int _Prag; int ma;", "int __prag; int ma;"):
            with self.subTest(pieces=pieces):
                self.assertIn(PRAGMA, why({"main.c": PASTE + DIAGNOSTIC + MAIN, "other.h": pieces + "\n"}))

    def test_the_two_rules_are_judged_apart(self):
        # Pieces of a probe do not refuse a file for its pragma, and the other way round.
        probe_pieces = {"other.h": "#define A __has_\n#define B include\n"}
        self.assertIn(PROBE, why({"main.c": ROBIN_HOOD, **probe_pieces}))
        self.assertIsNone(why({"main.c": PASTE + DIAGNOSTIC + MAIN, **probe_pieces}))
        pragma_pieces = {"other.h": "int include_;\nint alias;\n"}
        self.assertIsNone(why({"main.c": ROBIN_HOOD, **pragma_pieces}))

    def test_a_pragma_that_loads_a_file_is_refused_as_it_was(self):
        self.assertIn("Pragma-driven", why({"main.c": PASTE + '#pragma include_alias("a.h", "b.h")\n' + MAIN}))
        self.assertIn(
            "Pragma-driven", why({"main.c": PASTE + '_Pragma("include_alias(\\"a.h\\", \\"b.h\\")")\n' + MAIN})
        )


class ThroughTheAnalysis(unittest.TestCase):
    """The same, the way the analysis asks: only a Clang that keeps to its list of folders gets the new rule."""

    def refusals(self, files, told):
        raw = {n: text.encode() for n, text in files.items()}
        joined = local_analysis._as_the_compiler_reads_them(raw)
        units = [n for n in raw if n.endswith((".c", ".cpp"))]
        return local_analysis._refusals(joined, local_analysis._reachable(units, joined), told)

    def test_with_the_list_the_header_and_the_files_that_open_it_are_read(self):
        project = {
            "kit.h": PASTE + ASKS,
            "main.c": '#include "kit.h"\n' + MAIN,
            "test.cpp": '#include "kit.h"\n' + MAIN,
        }
        self.assertEqual(self.refusals(project, True), {})
        self.assertEqual(set(self.refusals(project, False)), {"kit.h"}, "without the list, as it was")

    def test_with_the_list_a_pasted_probe_is_still_refused(self):
        attack = '#define CAT(a, b) a##b\n#if CAT(__has_, include)("/etc/passwd")\n#endif\n'
        project = {"kit.h": attack, "main.c": '#include "kit.h"\n' + MAIN}
        self.assertEqual(set(self.refusals(project, True)), {"kit.h"})


if __name__ == "__main__":
    unittest.main()
