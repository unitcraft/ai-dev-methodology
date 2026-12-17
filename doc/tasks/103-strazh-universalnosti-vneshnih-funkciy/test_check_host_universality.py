#!/usr/bin/env python3
"""Пробы стража универсальности инструментов (задача 103; причины отдельной
таблицей «## Reasons» — задача 110).

Позитивные: универсальная функция и предметная с записанной причиной — зелёные
(причина — столбец `reason` таблицы «Tools» или таблица «## Reasons»).
Негативные: предметная без столбца причины, с пустой причиной и с «—» — красные,
в находке имя функции и причина. Характеризация: действующий реестр методики
(`alula-machines/registry.md`) после задачи 110 норме 14б следует: у каждого из 59
предметного инструмента записана причина нераскладываемости, страж на нём зелёный.
Запуск из папки задачи: `python -m unittest -v test_check_host_universality`.
"""
import io
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
GUARD = os.path.join(HERE, "check_host_universality.py")
REGISTRY = os.path.join(REPO, "alula-machines", "registry.md")

sys.path.insert(0, HERE)
import check_host_universality as guard

READ_FILE = "read_file(path str) volatile -> str"
VERIFY = "verify_owner_route_decision(task_dir str) volatile -> str"
STOP = "stop_agent_group() acting -> nothing"
REASON = "решение владельца не раскладывается на инструменты без потери доверия"


def registry(decls, metadata=None, reason=None):
    """Реестр версии 2: объявления в блоке `alula`, метаданные, необязательная таблица причин."""
    metadata = metadata if metadata is not None else [d.split("(")[0] + " | — | —" for d in decls]
    text = ("# Реестр\n\nregistry_version: 2\nalula_version: 0.34\nlanguage: en\n\n"
            "## Tools\n\n```alula\n" + "\n".join(decls) + "\n```\n\n"
            "## Tool metadata\n\n| name | reads | writes |\n|---|---|---|\n"
            + "".join("| " + m + " |\n" for m in metadata))
    if reason is not None:
        text += "> | tool | reason |\n> |---|---|\n> | " + decls[0].split("(")[0] + " | " + reason + " |\n"
    return text


class CollectTest(unittest.TestCase):
    """Шаг 1 критерия: собрать все объявленные инструменты."""

    def test_all_declared_functions_collected(self):
        with io.open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        rows = guard.parse_tools(text)
        self.assertEqual(72, len(rows))
        names = [r["name"] for r in rows]
        self.assertIn("verify_token", names)
        self.assertIn("task_plan", names)
        self.assertIn("issue_token", names)
        self.assertEqual(len(set(names)), len(names))

    def test_signatures_and_metadata_are_read(self):
        """Объявление и строки «читает»/«пишет» читаются раздельно."""
        with io.open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        rows = {r["name"]: r for r in guard.parse_tools(text)}
        self.assertEqual("sha256(text str) -> str", rows["sha256"]["signature"])
        self.assertEqual("write_file(path str, content str) acting -> nothing",
                         rows["write_file"]["signature"])
        self.assertEqual("objects: the file", rows["write_file"]["writes"])
        self.assertEqual("objects: the file", rows["file_exists"]["reads"])

    def test_reasons_collected_for_every_declared_function(self):
        with io.open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        rows = guard.parse_tools(text)
        reasons = guard.parse_reasons(text)
        for row in rows:
            if row["name"].strip("`") in guard.UNIVERSAL_TOOLS:
                continue
            reason = reasons.get(row["name"], "")
            self.assertTrue(reason and reason != guard.EMPTY_CELL,
                            "у {0} нет причины в таблице причин".format(row["name"]))

    def test_universal_primitives_of_thin_host_are_declared(self):
        """Каркас тонкого хозяина (задача 111): универсальные инструменты эпика есть в реестре."""
        with io.open(REGISTRY, encoding="utf-8") as f:
            text = f.read()
        names = set(r["name"] for r in guard.parse_tools(text))
        for name in ("read_file", "write_file", "move_file", "delete_file", "file_exists",
                     "list_dir", "start_process", "stop_process", "process_running",
                     "run_command", "acquire_lock", "parse_agent", "sha256"):
            self.assertIn(name, names)

    def test_registry_without_tools_section_is_red(self):
        with self.assertRaises(ValueError):
            guard.parse_tools("# Реестр без раздела\n")

    def test_tools_without_block_is_red(self):
        with self.assertRaises(ValueError):
            guard.parse_tools("## Tools\n\n| name | parameters |\n")

    def test_registry_of_version_one_is_red(self):
        """Таблицы версии 1 страж не читает: реестр без объявлений — красный, не пустой список."""
        with self.assertRaises(ValueError):
            guard.parse_tools("## Tools\n\n| name | parameters | result | class | reads | writes |\n"
                              "|---|---|---|---|---|---|\n| read_file | path: text | text |"
                              " volatile | — | — |\n")

    def test_declaration_without_metadata_row_is_red(self):
        with self.assertRaises(ValueError):
            guard.parse_tools(registry([READ_FILE], metadata=[]))


class PositiveProbeTest(unittest.TestCase):
    """Позитивные пробы: страж зелёный."""

    def test_universal_primitive_is_green(self):
        counts, findings = guard.check_registry(registry([READ_FILE]))
        self.assertEqual(1, counts["universal"])
        self.assertEqual([], findings)

    def test_domain_function_with_reason_in_reasons_table_is_green(self):
        """Задача 110: причина в отдельной таблице реестра — зелёная."""
        counts, findings = guard.check_registry(registry([VERIFY], reason=REASON))
        self.assertEqual(1, counts["justified"])
        self.assertEqual([], findings)


class NegativeProbeTest(unittest.TestCase):
    """Негативные пробы: красный с названием функции и причиной."""

    def test_domain_function_without_reason_is_red(self):
        counts, findings = guard.check_registry(registry([STOP]))
        self.assertEqual(1, counts["unjustified"])
        self.assertEqual(1, len(findings))
        self.assertEqual("stop_agent_group", findings[0].name)
        self.assertEqual(guard.REASON_MISSING, findings[0].reason)
        self.assertIn("stop_agent_group", str(findings[0]))
        self.assertIn("без записанной причины", str(findings[0]))

    def test_empty_reason_is_red(self):
        _, findings = guard.check_registry(registry([STOP], reason=""))
        self.assertEqual(1, len(findings))

    def test_dash_reason_is_red(self):
        _, findings = guard.check_registry(registry([STOP], reason="—"))
        self.assertEqual(1, len(findings))

    def test_reason_naming_other_function_is_red_with_primitives(self):
        """Уточнение критерия: декларация, называющая другие функции реестра, сама
        признаёт разложение — красный с перечнем этих инструментов."""
        text = registry([READ_FILE, "proposal_with_fingerprint() volatile -> str"])
        _, findings = guard.check_registry(
            text + "> | tool | reason |\n> |---|---|\n"
            "> | proposal_with_fingerprint | читает файл read_file и считает отпечаток |\n")
        self.assertEqual(1, len(findings))
        self.assertEqual("proposal_with_fingerprint", findings[0].name)
        self.assertIn("раскладывается на инструменты: read_file", findings[0].reason)

    def test_reason_mentioning_undeclared_name_is_green(self):
        """Имя не из реестра — не разложение на существующие инструменты."""
        _, findings = guard.check_registry(
            registry([VERIFY], reason="доверие теряется при разложении на чтение read_dir и сверку"))
        self.assertEqual([], findings)

    def test_reason_naming_itself_is_green(self):
        _, findings = guard.check_registry(
            registry([VERIFY], reason="verify_owner_route_decision не раскладывается без потери доверия"))
        self.assertEqual([], findings)


class SelftestTest(unittest.TestCase):
    """Самотест стража."""

    def test_selftest_flag_is_green(self):
        p = subprocess.run([sys.executable, GUARD, "--selftest"],
                           capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(0, p.returncode, p.stdout + p.stderr)
        self.assertIn("самотест: ИТОГ зелёный", p.stdout)


class CurrentRegistryTest(unittest.TestCase):
    """Характеризация после задачи 110: действующий реестр норме 14б следует —
    у каждого из 59 предметного инструмента записана причина нераскладываемости
    в таблице причин реестра, страж на нём зелёный (бывшая красная проба задачи 103
    перевёрнута этой правкой)."""

    def test_current_registry_is_green_with_all_reasons(self):
        p = subprocess.run([sys.executable, GUARD, "--registry", REGISTRY],
                           capture_output=True, text=True, encoding="utf-8", cwd=REPO)
        self.assertEqual(0, p.returncode, p.stdout + p.stderr)
        self.assertIn("инструментов 72", p.stdout)
        self.assertIn("предметных с причиной 59", p.stdout)
        self.assertIn("предметных без причины 0", p.stdout)
        self.assertIn("ИТОГ: зелёный", p.stdout)


if __name__ == "__main__":
    unittest.main()
