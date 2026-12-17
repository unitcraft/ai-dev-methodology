#!/usr/bin/env python3
"""Страж универсальности инструментов хозяина (задача 103, правило 14б `state-machine-spec.md`).

Норма (правило 14б): инструмент хозяина универсален, если описывает среду исполнения
(чтение файла, запись файла, запуск команды и т. п.), а не предметный вызов под конкретный
документ или действие машины; предметный инструмент допустим, только если не раскладывается
на универсальные инструменты без потери смысла; причина — что теряется при разложении —
называется при её объявлении. Проверка правила: поиском по реестру хозяина у каждого
предметного инструмента стоит названная причина исключения. Уточнение критерия (интегратор,
2026-11-06): каждый инструмент — универсальный: не раскладывается на другие инструменты
без потери смысла; у каждого инструмента есть записанное доказательство, что он
не реализуется через существующие инструменты; раскладываемый — красный с указанием,
на какие инструменты.

Что проверяет:
  1. собирает все объявленные инструменты — объявления блока `alula` раздела
     «## Tools» реестра хозяина (`alula-machines/registry.md`; реестр версии 2 —
     объявления кодом Новы, раздел 7 спецификации Алулы; строки «читает» и «пишет» —
     таблица раздела «Tool metadata»); таблицы реестра версии 1 страж не читает —
     их не читает и загрузчик `parse_registry_table`;
  2. инструмент из списка универсальных (UNIVERSAL_TOOLS ниже) — зелёный;
     иначе он предметный и зелёный только с непустой причиной из отдельной таблицы
     `| tool | reason |` реестра (строки таблицы стоят цитатой `>`: загрузчик реестра
     читает только заголовок, блоки объявлений и таблицу метаданных; столбца причины
     среди объявлений не бывает, задача 110);
     пустая ячейка и `—` — причины нет;
  3. красный на каждый предметный инструмент без записанной причины: имя инструмента и причина
     находки; красный и тогда, когда записанная причина сама называет другие инструменты
     реестра (слово целиком), — декларация признаёт разложение: в находке перечисляются
     эти инструменты; код возврата 1.

Список универсальных инструментов закрытый: примеры правила 14б (чтение файла, запись
файла, запуск команды) и инструменты языка (`time_now`, `new_id` — шапка реестра, раздел 7а,
AL-113). Расширение 2026-11-06 — слово владельца (план тонкого хозяина v3.1, чат; эпик,
стадия 1, задача 111): универсальные инструменты файловой системы (`move_file`,
`delete_file`, `file_exists`, `list_dir`), процессов (`start_process`, `stop_process`,
`process_running`), замков (`acquire_lock`; `release_lock` с токеном войдёт в список
на стадии 4, когда заменит действующий без параметров), разбор дешёвым агентом
(`parse_agent`) и хеш
(`sha256`). Действующий реестр методики норме следует (строка реестра норм задачи 110
и её продолжение в эпике): прогон по нему зелёный, красный не ожидается.

Запуск: из корня репозитория `python doc/tasks/103-strazh-universalnosti-vneshnih-funkciy/check_host_universality.py`
(`--registry <путь>` — другой реестр; `--package-registry <путь>` или переменная среды
`ALULA_PACKAGE_REGISTRY` — реестр пакета языка для сверки связи (задача 119, М-1 эпика 118:
канонический источник 13 универсальных строк — реестр пакета; сверка объявлений и строк
«читает»/«пишет» байт-в-байт,
утечка ядра-4 в пакет — красный); без пути проверка связи пропускается с явным сообщением —
методика чужих путей не хранит; `--selftest` — самопроверка); код возврата 1 при находках.
"""
import argparse
import io
import os
import re
import sys

# Универсальные инструменты среды исполнения (закрытый перечень, см. документацию выше).
# Первоначальный состав — примеры правила 14б и инструменты языка (задача 103).
# Расширение 2026-11-06 (слово владельца, план тонкого хозяина v3.1, чат): файловая
# система, процессы, замки, разбор дешёвым агентом и хеш — хозяин приводится к
# тонкому клиенту (эпик, стадия 1, задача 111). Расширение далее — решение методики.
UNIVERSAL_TOOLS = frozenset({
    "read_file",
    "write_file",
    "move_file",
    "delete_file",
    "file_exists",
    "list_dir",
    "start_process",
    "stop_process",
    "process_running",
    "run_command",
    "acquire_lock",
    "parse_agent",
    "sha256",
    "time_now",
    "new_id",
})

DEFAULT_REGISTRY = os.path.join("alula-machines", "registry.md")
TOOLS_SECTION = "## Tools"
METADATA_SECTION = "## Tool metadata"
DECL_BLOCK = re.compile(r"^```alula[ \t]*\n(.*?)^```[ \t]*$", re.M | re.S)
DECL_NAME = re.compile(r"([A-Za-z_][A-Za-z_0-9]*)\s*\(")
EMPTY_CELL = "—"

REASON_MISSING = "предметный инструмент без записанной причины нераскладываемости"

# Ядро-4 доверенных решений методики (эпик 118, REQ-2): в реестре пакета их быть не должно —
# их контракты типизированы объектами методики (Opening с маршрутами, шаблоны журнала).
TRUSTED_CORE = frozenset({
    "issue_token",
    "verify_token",
    "journal_write",
    "release_lock",
})

# Что сравнивается в сверке связи: объявление и строки «читает»/«пишет» (раздел 7 спецификации Алулы).
LINK_COLUMNS = ("signature", "reads", "writes")


class Finding(object):
    """Одна находка: имя инструмента и причина."""

    def __init__(self, name, reason):
        self.name = name
        self.reason = reason

    def __str__(self):
        return "КРАСНЫЙ: {0} — {1} (правило 14б)".format(self.name, self.reason)


def split_row(line):
    """Ячейки строки таблицы: деление по каждому `|` без обратной косой перед ним (как GitHub)."""
    cells = re.split(r"(?<!\\)\|", line.strip())
    if cells and cells[0].strip() == "":
        cells = cells[1:]
    if cells and cells[-1].strip() == "":
        cells = cells[:-1]
    return [c.strip().replace("\\|", "|") for c in cells]


def section(text, heading):
    """Текст раздела реестра от заголовка до следующего `## `; нет раздела — None."""
    m = re.search(r"^" + re.escape(heading) + r"[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else None


def parse_metadata(text):
    """Таблица раздела «Tool metadata»: {имя инструмента: [читает, пишет]}.

    Без раздела или таблицы — ValueError: страж не работает молча.
    """
    body = section(text, METADATA_SECTION)
    if body is None:
        raise ValueError("в реестре нет раздела «Tool metadata»")
    rows = [ln for ln in body.splitlines() if ln.strip().startswith("|")]
    if len(rows) < 2 or split_row(rows[0]) != ["name", "reads", "writes"]:
        raise ValueError("в разделе «Tool metadata» нет таблицы «name | reads | writes»")
    if not re.match(r"^:?-+:?$", split_row(rows[1])[0].replace(" ", "")):
        raise ValueError("вторая строка таблицы «Tool metadata» — не разделитель")
    out = {}
    for ln in rows[2:]:
        cells = split_row(ln)
        if len(cells) != 3:
            raise ValueError("строка метаданных не из трёх ячеек: {0}".format(ln))
        out[cells[0]] = [cells[1], cells[2]]
    return out


def parse_tools(text):
    """Объявления раздела «## Tools» (реестр версии 2): список словарей
    {name, signature, reads, writes}.

    Объявление — строка блока `alula`; строки «читает» и «пишет» — таблица раздела
    «Tool metadata». Без раздела, блока или таблицы — ValueError: страж не работает молча.
    """
    body = section(text, TOOLS_SECTION)
    if body is None:
        raise ValueError("в реестре нет раздела «## Tools»")
    decls = [ln.strip() for block in DECL_BLOCK.findall(body)
             for ln in block.splitlines() if ln.strip()]
    if not decls:
        raise ValueError("в разделе «## Tools» нет блока объявлений")
    metadata = parse_metadata(text)
    out = []
    for decl in decls:
        m = DECL_NAME.match(decl)
        if not m:
            raise ValueError("в разделе «## Tools» строка без имени инструмента: {0}".format(decl))
        cells = metadata.get(m.group(1))
        if cells is None:
            raise ValueError("в разделе «Tool metadata» нет строки инструмента {0}".format(m.group(1)))
        out.append({"name": m.group(1), "signature": decl,
                    "reads": cells[0], "writes": cells[1]})
    return out


def parse_reasons(text):
    """Таблица причин реестра: {имя инструмента: причина}.

    Отдельная таблица `| tool | reason |`, строки стоят цитатой (`>`): загрузчик
    реестра читает только заголовок, блоки объявлений и таблицу метаданных, столбца
    причины среди объявлений не бывает (задача 110). Заголовок таблицы — с первой
    ячейкой «tool» (не «name»: иначе это таблица инструментов). Таблицы нет — пустой
    словарь: причины необязательны для стража, предметный инструмент без причины — красный.
    """
    rows = None
    for ln in text.splitlines():
        if not ln.startswith(">"):
            continue
        cells = split_row(ln[1:])
        if cells == ["tool", "reason"]:
            rows = []
        elif rows is not None and cells and cells[0]:
            rows.append(cells)
    out = {}
    for cells in rows or []:
        if len(cells) < 2:
            continue
        out[cells[0].strip("`")] = cells[1]
    return out


def referenced_functions(reason, names, own):
    """Имена других инструментов реестра, названные в записанной причине (слово целиком).

    Декларация, называющая другие инструменты, сама признаёт разложение на них.
    """
    found = []
    for n in sorted(names):
        if n != own and re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", reason):
            found.append(n)
    return found


def check_registry(text):
    """Сверка реестра с правилом 14б. Возвращает (числа, находки)."""
    rows = parse_tools(text)
    reasons = parse_reasons(text)
    names = set(row.get("name", "").strip("`") for row in rows)
    universal, justified = 0, 0
    findings = []
    for row in rows:
        name = row.get("name", "").strip("`")
        if name in UNIVERSAL_TOOLS:
            universal += 1
            continue
        reason = reasons.get(name, "").strip()
        if not reason or reason == EMPTY_CELL:
            findings.append(Finding(name, REASON_MISSING))
            continue
        decomposed = referenced_functions(reason, names, name)
        if decomposed:
            findings.append(Finding(
                name,
                "раскладывается на инструменты: {0}: записанная причина сама называет "
                "реализацию через них".format(", ".join(decomposed))))
        else:
            justified += 1
    counts = {
        "total": len(rows),
        "universal": universal,
        "justified": justified,
        "unjustified": len(findings),
    }
    return counts, findings


def check_package_link(meth_text, pkg_text):
    """Сверка связи реестров (задача 119, М-1): объявления и строки «читает»/«пишет»
    13 универсальных инструментов методики равны реестру пакета байт-в-байт; ядро-4 в пакете отсутствует.

    Возвращает находки (список Finding); пустой список — зелёный.
    """
    meth_rows = {r["name"].strip("`"): r for r in parse_tools(meth_text)}
    pkg_rows = {r["name"].strip("`"): r for r in parse_tools(pkg_text)}
    findings = []
    linked = sorted(UNIVERSAL_TOOLS - {"time_now", "new_id"})
    for name in linked:
        if name not in meth_rows:
            findings.append(Finding(name, "универсальная строка отсутствует в реестре методики"))
            continue
        if name not in pkg_rows:
            findings.append(Finding(name, "универсальная строка отсутствует в реестре пакета"))
            continue
        for col in LINK_COLUMNS:
            a = meth_rows[name].get(col, "")
            b = pkg_rows[name].get(col, "")
            if a != b:
                findings.append(Finding(
                    name,
                    "строки реестров расходятся в колонке {0}: методика «{1}» против пакета «{2}»"
                    .format(col, a, b)))
    for name in sorted(TRUSTED_CORE & set(pkg_rows)):
        findings.append(Finding(name, "строка доверенного ядра методики утекла в реестр пакета"))
    return findings


def report(path, counts, findings, out):
    for f in findings:
        out.write(str(f) + "\n")
    out.write(
        "реестр {0}: инструментов {1}; универсальных {2}; предметных с причиной {3}; "
        "предметных без причины {4}\n".format(
            path, counts["total"], counts["universal"], counts["justified"], counts["unjustified"]))
    out.write("ИТОГ: {0}\n".format("КРАСНЫЙ" if findings else "зелёный"))


def selftest(out):
    """Самопроверка стража на встроенных реестрах: список не пуст и находки ловятся."""
    ok = True

    def expect(label, cond):
        nonlocal ok
        out.write("самотест: {0} — {1}\n".format(label, "ок" if cond else "ПРОВАЛ"))
        ok = ok and cond

    expect("список универсальных инструментов не пуст", len(UNIVERSAL_TOOLS) > 0)

    def registry(decls, metadata, reasons=""):
        return ("# Реестр\n\nregistry_version: 2\nalula_version: 0.34\nlanguage: en\n\n"
                "## Tools\n\n```alula\n" + "\n".join(decls) + "\n```\n\n"
                "## Tool metadata\n\n| name | reads | writes |\n|---|---|---|\n"
                + metadata + ("> | tool | reason |\n> |---|---|\n" + reasons if reasons else ""))

    read_file = "read_file(path str) volatile -> str"
    verify = "verify_owner_route_decision(task_dir str) volatile -> str"
    stop = "stop_agent_group() acting -> nothing"
    reason = "решение владельца не раскладывается на инструменты без потери доверия"
    quoted = "> | verify_owner_route_decision | " + reason + " |\n"

    table_universal = registry([read_file], "| read_file | — | — |\n")
    counts, findings = check_registry(table_universal)
    expect("универсальный инструмент зелёный", counts["total"] == 1 and not findings)

    table_reason = registry([verify], "| verify_owner_route_decision | — | — |\n", quoted)
    counts, findings = check_registry(table_reason)
    expect("предметная с причиной из таблицы причин зелёная", counts["justified"] == 1 and not findings)

    table_bare = registry([stop], "| stop_agent_group | — | — |\n")
    counts, findings = check_registry(table_bare)
    expect(
        "предметная без причины красная с именем и причиной",
        len(findings) == 1 and findings[0].name == "stop_agent_group"
        and findings[0].reason == REASON_MISSING)

    table_dash = registry([stop], "| stop_agent_group | — | — |\n",
                           "> | tool | reason |\n> |---|---|\n> | stop_agent_group | — |\n")
    counts, findings = check_registry(table_dash)
    expect("причина «—» — причины нет", len(findings) == 1)

    table_decomposed = registry(
        [read_file, "proposal_with_fingerprint() volatile -> str"],
        "| read_file | — | — |\n| proposal_with_fingerprint | — | — |\n",
        "> | tool | reason |\n> |---|---|\n"
        "> | proposal_with_fingerprint | читает файл read_file и считает отпечаток |\n")
    counts, findings = check_registry(table_decomposed)
    expect(
        "причина, называющая другой инструмент, — красный с перечнем инструментов",
        len(findings) == 1 and findings[0].name == "proposal_with_fingerprint"
        and "read_file" in findings[0].reason)

    link_rows = [
        "read_file(path str) volatile -> str",
        "write_file(path str, content str) acting -> nothing",
        "move_file(from str, to str) acting -> nothing",
        "delete_file(path str) acting -> nothing",
        "file_exists(path str) volatile -> bool",
        "list_dir(path str) volatile -> []str",
        "start_process(command str, dir str, log_path str) acting -> int>=1",
        "stop_process(pid int>=1) acting -> nothing",
        "process_running(pid int>=1) volatile -> bool",
        "run_command(command str, dir str) acting -> ExecResult",
        "acquire_lock(path str, token str) acting -> bool",
        "parse_agent(instruction str, input str) volatile -> str",
        "sha256(text str) -> str",
    ]
    link_meta = [
        "read_file | — | —",
        "write_file | — | objects: the file",
        "move_file | — | objects: the moved file",
        "delete_file | — | objects: the deleted file",
        "file_exists | objects: the file | —",
        "list_dir | objects: the folder | —",
        "start_process | — | objects: the process and its log",
        "stop_process | — | objects: the process",
        "process_running | objects: the process | —",
        "run_command | — | —",
        "acquire_lock | — | objects: the lock",
        "parse_agent | service: the cheap agent | —",
        "sha256 | — | —",
    ]

    def link_registry(decls=link_rows, meta=link_meta):
        return registry(decls, "".join("| " + m + " |\n" for m in meta))

    link_meth = link_registry()
    findings = check_package_link(link_meth, link_meth)
    expect("сверка связи: одинаковые 13 строк зелёные", not findings)

    findings = check_package_link(
        link_meth,
        link_registry(meta=["read_file | objects: the file | —"] + link_meta[1:]))
    expect(
        "сверка связи: расхождение ячейки красное с именем и колонкой",
        len(findings) == 1 and findings[0].name == "read_file"
        and "reads" in findings[0].reason)

    findings = check_package_link(link_meth, link_registry(link_rows[:-1], link_meta[:-1]))
    expect("сверка связи: отсутствие строки в пакете красное",
           len(findings) == 1 and findings[0].name == "sha256")

    core_leak = link_registry(link_rows + ["verify_token(task_dir str, token str) volatile -> ?Opening"],
                               link_meta + ["verify_token | objects: trusted token openings | —"])
    findings = check_package_link(link_meth, core_leak)
    expect("сверка связи: утечка ядра-4 в пакет красная",
           len(findings) == 1 and findings[0].name == "verify_token")

    out.write("самотест: ИТОГ {0}\n".format("зелёный" if ok else "КРАСНЫЙ"))
    return ok


def main(argv):
    ap = argparse.ArgumentParser(description="Страж универсальности инструментов хозяина (правило 14б).")
    ap.add_argument("--registry", default=DEFAULT_REGISTRY,
                    help="реестр хозяина (по умолчанию %(default)s, запуск из корня репозитория)")
    ap.add_argument("--package-registry", default=os.environ.get("ALULA_PACKAGE_REGISTRY"),
                    help="реестр пакета языка для сверки связи (задача 119); иначе переменная "
                         "ALULA_PACKAGE_REGISTRY; без пути проверка связи пропускается")
    ap.add_argument("--selftest", action="store_true", help="самопроверка без чтения реестра")
    args = ap.parse_args(argv)

    if args.selftest:
        return 0 if selftest(sys.stdout) else 1

    with io.open(args.registry, encoding="utf-8") as f:
        text = f.read()
    try:
        counts, findings = check_registry(text)
    except ValueError as e:
        sys.stdout.write("КРАСНЫЙ: {0}: {1}\n".format(args.registry, e))
        return 1
    report(args.registry, counts, findings, sys.stdout)
    red = bool(findings)

    if args.package_registry:
        with io.open(args.package_registry, encoding="utf-8") as f:
            pkg_text = f.read()
        try:
            link_findings = check_package_link(text, pkg_text)
        except ValueError as e:
            sys.stdout.write("КРАСНЫЙ: {0}: {1}\n".format(args.package_registry, e))
            return 1
        for f2 in link_findings:
            sys.stdout.write(str(f2) + "\n")
        sys.stdout.write(
            "сверка связи с пакетом {0}: строк {1}; находок {2}; ИТОГ: {3}\n".format(
                args.package_registry,
                len(UNIVERSAL_TOOLS) - 2,
                len(link_findings),
                "КРАСНЫЙ" if link_findings else "зелёный"))
        red = red or bool(link_findings)
    else:
        sys.stdout.write(
            "проверка связи с пакетом пропущена: не задан путь (--package-registry <путь> "
            "или переменная среды ALULA_PACKAGE_REGISTRY)\n")

    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
