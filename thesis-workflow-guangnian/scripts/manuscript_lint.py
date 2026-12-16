#!/usr/bin/env python3
"""Read-only citation and placeholder checks; no scholarly validation.

Supports sequential-numbered (GB/T 7714 numeric) and author-year (APA-style)
in-text citations. Every finding is advisory and needs human confirmation.
"""

import argparse as tw_cli
import json as tw_json
import re as tw_re
import sys as tw_sys
from pathlib import Path as tw_Path


TW_BYTE_LIMIT = 8 * 1024 * 1024
TW_REFERENCE_LABELS = {
    "参考文献", "主要参考文献", "参考书目", "引用文献", "引文",
    "references", "reference", "bibliography", "works cited",
}
TW_BRACKET_NUMBERS = tw_re.compile(r"\[(\d+(?:\s*[,，;；–—-]\s*\d+)*)\]")
TW_PAREN_CITE = tw_re.compile(r"[\(（]([^()（）]*?[,，]\s*(?:19|20)\d{2}[a-z]?[^()（）]*?)[\)）]")
TW_AUTHOR_CITE = tw_re.compile(r"\b([A-Z][A-Za-z\u4e00-\u9fa5'-]+)\s*[\(（]\s*((?:19|20)\d{2}[a-z]?)\s*[\\)）]")
TW_CN_AUTHOR_CITE = tw_re.compile(r"(?<![\u4e00-\u9fa5])([\u4e00-\u9fa5]{2,6})[\(（]\s*((?:19|20)\d{2}[a-z]?)\s*[\)）]")
TW_YEAR = tw_re.compile(r"\b((?:19|20)\d{2}[a-z]?)\b")
TW_PAREN_NUMBER = tw_re.compile(r"[\(（](\d{1,4})[\)）]")
TW_ORG_HINT = tw_re.compile(
    r"(组织|机构|协会|学会|委员会|中心|研究院|研究所|大学|学院|公司|集团|部|局|署|"
    r"organization|association|institute|university|college|committee|"
    r"council|commission|academy|corporation|society|department|agency)",
    tw_re.IGNORECASE,
)
TW_ENTRY_START_LINE = tw_re.compile(
    r"^\s*(?:[A-Z][A-Za-z\-]+,\s*[A-Z]\.|[A-Z][A-Za-z\-]+\s+[A-Z]\.|[\u4e00-\u9fa5]{2,4}\s*[,，.．。])"
)
# Academic lead-ins before an author-year citation are not part of the author
# name: "(see Smith, 2020)" must key to Smith, not "see". Longer forms come
# first so "see also" is not reduced by the "see" alternative.
TW_CITE_LEADIN = tw_re.compile(
    r"^\s*(?:see\s+also|see|cf\.?|e\.g\.?|i\.e\.?|viz\.?|supra|infra|"
    r"op\.?\s*cit\.?|among\s+others|and\s+others|"
    r"参见|另见|例如|比如|见)\s*[,，:：]?\s*",
    tw_re.IGNORECASE,
)

TW_SEVERITY = {
    "open_evidence": "human_review",
    "outline_step": "human_review",
    "multiple_lists": "must_fix",
    "style_mismatch": "must_fix",
    "catalog_duplicate_content": "must_fix",
    "author_year_no_year": "must_fix",
    "citation_syntax": "must_fix",
    "paren_number_cite": "human_review",
    "bad_catalog_number": "must_fix",
    "repeated_catalog_number": "must_fix",
    "catalog_empty_item": "must_fix",
    "catalog_not_used": "human_review",
    "citation_without_item": "must_fix",
    "catalog_absent": "must_fix",
    "catalog_unreadable": "must_fix",
    "catalog_gaps": "human_review",
    "citation_order": "human_review",
    "author_year_without_item": "must_fix",
    "author_year_not_used": "human_review",
    "author_year_duplicate": "must_fix",
    "author_year_unreadable": "must_fix",
    "corp_author_alias": "human_review",
}

# Last-resort wording only. Normal hints are generated from the actual
# number/author/year/line and the document inventory by tw_build_hint().
TW_FALLBACK_HINTS = {
    "open_evidence": "把占位替换为真实材料或删除；保留时写明所缺内容与获取方式。",
    "outline_step": "补齐中间一级标题，或把该标题降到与上级相邻层级。",
    "multiple_lists": "合并为一个书目区；确需分区时分别单独核对，其余区不计入本次结果。",
    "style_mismatch": "统一为一种引文体例：数字编号统一为 [n]，或作者年份统一为（作者, 年份），书目格式同步修改。",
    "catalog_duplicate_content": "确认是否重复登记同一文献；保留一条并让正文引用指向它。",
    "author_year_no_year": "补全可核实的出版年份（如 (2020) 或 2020.）；无法确认时按缺失来源处理，不要猜年份。",
    "citation_syntax": "改为 [n]、[n, m] 或 [n-m]；范围须递增且跨度不超过 200 项。",
    "paren_number_cite": "若确为引文，改为方括号 [n]；若为序号或年份，保留并在核对说明中注明。",
    "bad_catalog_number": "把编号改为 1–9999 的正整数，并与正文引用一致。",
    "repeated_catalog_number": "给两条文献分配不同编号，正文引用同步更新。",
    "catalog_empty_item": "补齐题名、作者、出处等内容，或删除空编号并清理对应正文引用。",
    "catalog_not_used": "在相应论述后补上引用，或删除未被正文引用的书目条目。",
    "citation_without_item": "在书目区补上该编号的文献，或修正正文编号使其指向已有条目。",
    "catalog_absent": "增加“参考文献 / References”标题及条目，或移除正文中的引文。",
    "catalog_unreadable": "按可识别格式重写：数字编号体例以 [n] 起行；作者年份体例需含作者与年份。",
    "catalog_gaps": "补齐缺号条目或重新连续编号，并同步更新正文引用。",
    "citation_order": "按正文首次出现的顺序重新编号，或在确认体例后调整引用位置。",
    "author_year_without_item": "补上对应作者年份书目，或修正正文作者/年份使其匹配已有条目。",
    "author_year_not_used": "在正文补引该条目，或将其从未使用的书目中删除。",
    "author_year_duplicate": "合并重复条目（注意 2020a/2020b 是不同文献），保留正文实际引用的一条。",
    "author_year_unreadable": "按“作者. (年份). 题名. 出处.”重写，使作者与年份可识别。",
    "corp_author_alias": "人工比对缩写、全称与他语写法是否同一机构；确认后统一正文与书目署名。",
}


def tw_visible_rows(tw_document):
    """Keep original line positions while masking common Markdown code syntax."""
    tw_rows = []
    tw_fence_char = None
    tw_fence_width = 0
    for tw_line_index, tw_raw_row in enumerate(tw_document.splitlines(), 1):
        tw_fence_hit = tw_re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", tw_raw_row)
        if tw_fence_char is not None:
            if (tw_fence_hit and tw_fence_hit[1][0] == tw_fence_char
                    and len(tw_fence_hit[1]) >= tw_fence_width
                    and not tw_fence_hit[2].strip()):
                tw_fence_char = None
            tw_rows.append((tw_line_index, ""))
            continue
        if tw_fence_hit:
            tw_fence_char = tw_fence_hit[1][0]
            tw_fence_width = len(tw_fence_hit[1])
            tw_rows.append((tw_line_index, ""))
            continue
        tw_clean_row = tw_re.sub(r"(`+)(.*?)\1", "", tw_raw_row)
        if tw_re.match(r"^ {0,3}\[\d+\]:", tw_clean_row):
            tw_clean_row = ""
        tw_rows.append((tw_line_index, tw_clean_row))
    return tw_rows


def tw_heading_parts(tw_row):
    tw_heading_hit = tw_re.match(r"^ {0,3}(#{1,6})\s+(.+?)\s*$", tw_row)
    if tw_heading_hit:
        return len(tw_heading_hit[1]), tw_re.sub(r"\s+#+$", "", tw_heading_hit[2])
    return 0, tw_row.strip()


def tw_expand_numbers(tw_cluster):
    tw_expanded = []
    for tw_segment in tw_re.split(r"\s*[,，;；]\s*", tw_cluster):
        tw_ends = tw_re.split(r"\s*[–—-]\s*", tw_segment.strip())
        if len(tw_ends) > 2 or any(len(tw_end) > 4 for tw_end in tw_ends):
            raise ValueError("编号或连续范围超出支持格式")
        tw_values = [int(tw_end) for tw_end in tw_ends]
        if min(tw_values) < 1:
            raise ValueError("编号须从正整数开始")
        if len(tw_values) == 2:
            if tw_values[1] < tw_values[0] or tw_values[1] - tw_values[0] >= 200:
                raise ValueError("连续范围倒序或超过 200 项")
            tw_expanded.extend(range(tw_values[0], tw_values[1] + 1))
        else:
            tw_expanded.extend(tw_values)
    return tw_expanded


def tw_find_sections(tw_rows):
    tw_sections = []
    for tw_row_number, tw_row in tw_rows:
        tw_depth, tw_label = tw_heading_parts(tw_row)
        if tw_label.casefold() in TW_REFERENCE_LABELS:
            tw_sections.append((tw_row_number, tw_depth))
    return tw_sections


def tw_reference_end(tw_rows, tw_begin, tw_depth):
    tw_end = len(tw_rows) + 1
    for tw_row_number, tw_row in tw_rows:
        tw_depth_here, _ = tw_heading_parts(tw_row)
        if (tw_row_number > tw_begin and tw_depth_here
                and (tw_depth == 0 or tw_depth_here <= tw_depth)):
            tw_end = tw_row_number
            break
    return tw_end


def tw_strip_placeholders(tw_row):
    """Mask 〔补证：…〕 content so its example citations are not counted."""
    return tw_re.sub(r"〔补证\s*[:：][^〕]*〕", "", tw_row)


def tw_shared_checks(tw_rows, tw_record):
    tw_last_depth = 0
    for tw_row_number, tw_row in tw_rows:
        tw_depth, _ = tw_heading_parts(tw_row)
        if tw_depth:
            if tw_last_depth and tw_depth > tw_last_depth + 1:
                tw_record("outline_step", "标题层级增加超过一级", tw_row_number)
            tw_last_depth = tw_depth
        if tw_re.search(r"〔补证\s*[:：]", tw_row):
            tw_record("open_evidence", "仍有补证占位内容", tw_row_number)


def tw_inspect_numeric(tw_rows, tw_sections, tw_record):
    tw_ref_begin = None
    tw_ref_end = len(tw_rows) + 1
    if tw_sections:
        tw_ref_begin, tw_ref_depth = tw_sections[0]
        tw_ref_end = tw_reference_end(tw_rows, tw_ref_begin, tw_ref_depth)

    tw_catalog = {}
    tw_cited_rows = {}
    tw_first_seen = []
    tw_numeric_marks = False
    tw_previous_entry = None
    tw_seen_content = {}
    for tw_row_number, tw_row in tw_rows:
        if tw_ref_begin is not None and tw_ref_begin < tw_row_number < tw_ref_end:
            tw_entry_hit = tw_re.match(r"^\s*\[(\d+)\]\s*(.*)$", tw_row)
            if tw_entry_hit:
                tw_previous_entry = None
                if len(tw_entry_hit[1]) > 4 or int(tw_entry_hit[1]) < 1:
                    tw_record("bad_catalog_number", "书目编号超出 1 至 9999", tw_row_number)
                    continue
                tw_entry_number = int(tw_entry_hit[1])
                if tw_entry_number in tw_catalog:
                    tw_record("repeated_catalog_number", f"书目编号 {tw_entry_number} 重复", tw_row_number)
                else:
                    tw_catalog[tw_entry_number] = [tw_row_number, tw_entry_hit[2].strip()]
                    tw_previous_entry = tw_entry_number
            elif tw_previous_entry is not None and tw_row.strip():
                tw_catalog[tw_previous_entry][1] += " " + tw_row.strip()
            continue
        if tw_row_number == tw_ref_begin:
            continue
        tw_scan_row = tw_strip_placeholders(tw_row)
        for tw_paren_hit in TW_PAREN_NUMBER.finditer(tw_scan_row):
            tw_paren_value = int(tw_paren_hit[1])
            if 1900 <= tw_paren_value <= 2099:
                continue  # likely a year, not a reference number
            tw_record("paren_number_cite",
                      f"正文出现圆括号数字「{tw_paren_hit[0]}」；顺序编码体例应使用方括号 [n]，请人工确认是否为引文",
                      tw_row_number)
        for tw_bracket_hit in TW_BRACKET_NUMBERS.finditer(tw_scan_row):
            tw_numeric_marks = True
            try:
                tw_cluster_values = tw_expand_numbers(tw_bracket_hit[1])
            except ValueError as tw_problem:
                tw_record("citation_syntax", str(tw_problem), tw_row_number)
                continue
            for tw_cited_number in tw_cluster_values:
                if tw_cited_number not in tw_cited_rows:
                    tw_cited_rows[tw_cited_number] = tw_row_number
                    tw_first_seen.append(tw_cited_number)

    if tw_numeric_marks and tw_ref_begin is None:
        tw_record("catalog_absent", "发现编号引文，但没有识别到参考文献标题")
    if tw_ref_begin is not None and not tw_catalog:
        tw_record("catalog_unreadable", "书目区没有识别到以 [正整数] 起行的条目", tw_ref_begin)
    for tw_entry_number, (tw_row_number, tw_entry_content) in tw_catalog.items():
        if not tw_entry_content:
            tw_record("catalog_empty_item", f"编号 {tw_entry_number} 没有书目内容", tw_row_number)
        if tw_entry_number not in tw_cited_rows:
            tw_record("catalog_not_used", f"正文未发现编号 {tw_entry_number}", tw_row_number)
        tw_norm = tw_normalize_entry(tw_entry_content)
        if len(tw_norm) >= 12:
            if tw_norm in tw_seen_content:
                tw_record("catalog_duplicate_content",
                          f"编号 {tw_entry_number} 与编号 {tw_seen_content[tw_norm]} 书目内容相同，疑为重复登记",
                          tw_row_number)
            else:
                tw_seen_content[tw_norm] = tw_entry_number
    if tw_ref_begin is not None:
        for tw_cited_number in sorted(tw_cited_rows.keys() - tw_catalog.keys()):
            tw_record("citation_without_item", f"编号 {tw_cited_number} 没有对应书目", tw_cited_rows[tw_cited_number])
    if tw_catalog:
        tw_gaps = sorted(set(range(1, max(tw_catalog) + 1)) - tw_catalog.keys())
        if tw_gaps:
            tw_gap_preview = ", ".join(map(str, tw_gaps[:20]))
            tw_record("catalog_gaps", f"书目编号存在空缺，共 {len(tw_gaps)} 项；前 20 项：{tw_gap_preview}",
                      tw_ref_begin)
    if tw_first_seen and tw_first_seen != list(range(1, len(tw_first_seen) + 1)):
        tw_bad_number = next(
            (tw_number for tw_index, tw_number in enumerate(tw_first_seen, 1)
             if tw_number != tw_index), None)
        tw_record("citation_order", "正文首次出现的引文编号不是从 1 依次增加；核对所用体例",
                  tw_cited_rows.get(tw_bad_number))

    tw_scope = "numbered_text" if tw_numeric_marks or tw_ref_begin is not None else "not_checked"
    return sorted(tw_cited_rows), sorted(tw_catalog), tw_scope


def tw_normalize_entry(tw_text):
    """Normalize a bibliography entry for duplicate-content detection."""
    tw_lower = tw_text.casefold()
    tw_plain = tw_re.sub(r"[^0-9a-z\u4e00-\u9fa5]+", "", tw_lower)
    return tw_plain


def tw_author_key(tw_text, tw_leadin=True):
    """Reduce a cited author string to a comparable first-author key.

    GB/T 7714 author-year handling: take the first listed author, strip
    ``et al.`` / ``and`` / ``&`` / ``等``, and normalize Chinese inter-punct
    (``·`` ``•`` ``・``) and intra-name spaces so ``阿依·古丽``, ``阿依古丽``
    and ``张 三`` match ``张三``.
    """
    # Lead-ins occur only in in-text citations, never at the start of a
    # bibliography entry. Callers parsing a bibliography pass tw_leadin=False,
    # so a real surname such as "See, J." is not mistaken for the word "see".
    tw_source = tw_text.strip()
    if tw_leadin:
        tw_stripped = TW_CITE_LEADIN.sub("", tw_source)
        # If stripping consumed the whole string, it was a real surname
        # (See, Cf, 见), not a lead-in -- fall back to the original text.
        tw_source = tw_stripped if tw_stripped else tw_source
    tw_head = tw_re.split(r"\s+(?:et\s+al\.?|and)\b|\s*&\s*|[,，、;；]", tw_source, maxsplit=1)[0]
    tw_head = tw_re.sub(r"^[^\w\u4e00-\u9fa5]+|[^\w\u4e00-\u9fa5]+$", "", tw_head)
    tw_head = tw_re.sub(r"(?:等|etc\.?)$", "", tw_head).strip()
    # Chinese names may carry a middle dot (minority transliteration) or an
    # inserted space; remove both so spelling variants share one key.
    tw_head = tw_re.sub(r"(?<=[\u4e00-\u9fa5])[\s·•・](?=[\u4e00-\u9fa5])", "", tw_head)
    tw_token = tw_re.match(r"([\w\u4e00-\u9fa5'-]+)", tw_head)
    return tw_token.group(1).casefold() if tw_token else ""


def tw_collect_paragraphs(tw_rows, tw_begin, tw_end):
    tw_groups = []
    tw_current = []
    for tw_row_number, tw_row in tw_rows:
        if tw_row_number <= tw_begin or tw_row_number >= tw_end:
            continue
        if not tw_row.strip():
            if tw_current:
                tw_groups.append(tw_current)
                tw_current = []
            continue
        tw_current.append((tw_row_number, tw_row))
    if tw_current:
        tw_groups.append(tw_current)
    return tw_groups


def tw_author_year_entries(tw_rows, tw_begin, tw_end, tw_record):
    tw_entries = []
    for tw_group in tw_collect_paragraphs(tw_rows, tw_begin, tw_end):
        tw_buffer = []
        tw_buffer_has_year = False
        for tw_row_number, tw_line in tw_group:
            tw_year_hit = TW_YEAR.search(tw_line)
            tw_starts_entry = tw_re.match(r"^\s*[^\s\d\[\(（]", tw_line)
            if tw_buffer and tw_year_hit and tw_buffer_has_year and tw_starts_entry:
                tw_entries.append(tw_buffer)
                tw_buffer = []
                tw_buffer_has_year = False
            tw_buffer.append((tw_row_number, tw_line))
            if tw_year_hit:
                tw_buffer_has_year = True
        if tw_buffer:
            tw_entries.append(tw_buffer)

    tw_catalog = {}
    for tw_entry in tw_entries:
        tw_text = " ".join(x[1].strip() for x in tw_entry if x[1].strip())
        tw_year_hit = TW_YEAR.search(tw_text)
        if not tw_year_hit:
            continue
        tw_author_text = tw_text[:tw_year_hit.start()]
        tw_author_text = tw_re.sub(r"^\s*\d+[\.、]\s*", "", tw_author_text)
        tw_key = (tw_author_key(tw_author_text, tw_leadin=False), tw_year_hit.group(1).lower())
        if not tw_key[0]:
            continue
        tw_row_number = tw_entry[0][0]
        if tw_key in tw_catalog:
            tw_record("author_year_duplicate",
                      f"作者年份条目 {tw_key[0]} {tw_key[1]} 重复", tw_row_number)
        else:
            tw_catalog[tw_key] = [tw_row_number, tw_text]

    # Detect bibliography lines that look like entries but were never parsed
    # because they lack a recognizable year. These are silently skipped above.
    tw_covered_rows = set()
    for tw_entry in tw_entries:
        tw_has_year = any(TW_YEAR.search(x[1]) for x in tw_entry)
        if tw_has_year and tw_author_key(" ".join(x[1] for x in tw_entry), tw_leadin=False):
            for tw_index, (tw_row_number, tw_line) in enumerate(tw_entry):
                # A line that itself looks like a new entry start but carries
                # no year was swallowed into this paragraph; leave it uncovered
                # so the no-year check below can report it.
                if (tw_index > 0 and TW_ENTRY_START_LINE.match(tw_line)
                        and not TW_YEAR.search(tw_line)):
                    continue
                tw_covered_rows.add(tw_row_number)
    for tw_row_number, tw_line in tw_rows:
        if not (tw_begin < tw_row_number < tw_end):
            continue
        if tw_row_number in tw_covered_rows:
            continue
        if not TW_ENTRY_START_LINE.match(tw_line):
            continue
        tw_text = tw_line.strip()
        if len(tw_normalize_entry(tw_text)) >= 12 and tw_author_key(tw_text, tw_leadin=False):
            tw_record("author_year_no_year",
                      f"书目条目「{tw_text[:40]}」未识别到年份，无法与正文作者年份引文对应",
                      tw_row_number)
    return tw_catalog


def tw_author_year_citations(tw_rows, tw_ref_begin, tw_ref_end):
    tw_cited = {}
    tw_first_seen = []
    for tw_row_number, tw_row in tw_rows:
        if tw_ref_begin is not None and tw_ref_begin <= tw_row_number < tw_ref_end:
            continue
        tw_row = tw_strip_placeholders(tw_row)
        tw_hits = []
        for tw_hit in TW_PAREN_CITE.finditer(tw_row):
            for tw_segment in tw_re.split(r"\s*[;；]\s*", tw_hit.group(1)):
                tw_year_hit = TW_YEAR.search(tw_segment)
                if not tw_year_hit:
                    continue
                tw_author = tw_re.sub(r"[,，]\s*$", "", tw_segment[:tw_year_hit.start()]).strip()
                if tw_author:
                    tw_hits.append((tw_author, tw_year_hit.group(1)))
        for tw_author, tw_year in TW_AUTHOR_CITE.findall(tw_row):
            tw_hits.append((tw_author, tw_year))
        for tw_author, tw_year in TW_CN_AUTHOR_CITE.findall(tw_row):
            tw_hits.append((tw_author, tw_year))
        for tw_author, tw_year in tw_hits:
            tw_key = (tw_author_key(tw_author), tw_year.lower())
            if not tw_key[0]:
                continue
            if tw_key not in tw_cited:
                tw_cited[tw_key] = [tw_row_number, tw_author]
                tw_first_seen.append(tw_key)
    return tw_cited, tw_first_seen


def tw_inspect_author_year(tw_rows, tw_sections, tw_record):
    tw_ref_begin = None
    tw_ref_end = len(tw_rows) + 1
    if tw_sections:
        tw_ref_begin, tw_ref_depth = tw_sections[0]
        tw_ref_end = tw_reference_end(tw_rows, tw_ref_begin, tw_ref_depth)

    tw_cited, tw_first_seen = tw_author_year_citations(tw_rows, tw_ref_begin, tw_ref_end)
    tw_catalog = tw_author_year_entries(tw_rows, tw_ref_begin, tw_ref_end, tw_record)

    if tw_cited and tw_ref_begin is None:
        tw_record("catalog_absent", "发现作者年份引文，但没有识别到参考文献标题")
    if tw_ref_begin is not None and tw_cited and not tw_catalog:
        tw_record("author_year_unreadable", "书目区没有识别到含作者与年份的条目", tw_ref_begin)

    # Corporate authors may appear as an acronym in text and a full name in
    # the bibliography (or in different languages). Such aliases cannot be
    # resolved mechanically; pair the ordinary missing-item finding with a
    # human-review hint instead of silently guessing an equivalence.
    def tw_org_like(tw_name):
        return bool(TW_ORG_HINT.search(tw_name)) or (
            tw_name.isalpha() and 2 <= len(tw_name) <= 8 and tw_name.upper() == tw_name)

    # Corporate authors may appear as an acronym in text and a full name in the
    # bibliography (or in different languages). Such aliases cannot be resolved
    # mechanically. Offer a human-review hint ONLY when a cited item AND an
    # unused bibliography entry in THIS document both look institutional -- a
    # per-item, paired judgement. A single org name elsewhere must not flag
    # every unrelated author (e.g. the old bug that tagged "smith 2022").
    tw_cited_unmatched = [(tw_key, tw_val) for tw_key, tw_val in tw_cited.items()
                          if tw_key not in tw_catalog]
    tw_catalog_unmatched = [(tw_key, tw_val) for tw_key, tw_val in tw_catalog.items()
                            if tw_key not in tw_cited]
    tw_cited_org = [(tw_key, tw_val) for tw_key, tw_val in tw_cited_unmatched
                    if tw_org_like(tw_val[1])]
    tw_catalog_org = [(tw_key, tw_val) for tw_key, tw_val in tw_catalog_unmatched
                      if tw_org_like(tw_val[1])]
    tw_alias_pair_possible = bool(tw_cited_org) and bool(tw_catalog_org)

    for tw_key, (tw_row_number, tw_raw_author) in tw_cited_unmatched:
        tw_record("author_year_without_item",
                  f"作者年份引文 {tw_key[0]} {tw_key[1]} 没有对应书目", tw_row_number)
        if tw_alias_pair_possible and tw_org_like(tw_raw_author):
            tw_record("corp_author_alias",
                      f"引文作者「{tw_raw_author}」与某未引用书目条目疑似机构名/缩写/他语别名（如 WHO↔世界卫生组织↔World Health Organization）；脚本无法自动判定是否同一机构，请人工确认",
                      tw_row_number)
    for tw_key, (tw_row_number, tw_entry_text) in tw_catalog_unmatched:
        tw_record("author_year_not_used",
                  f"书目条目 {tw_key[0]} {tw_key[1]} 未在正文引用", tw_row_number)
        if tw_alias_pair_possible and tw_org_like(tw_entry_text):
            tw_record("corp_author_alias",
                      f"书目作者「{tw_entry_text[:40]}」疑似机构名/缩写/他语别名；若正文以缩写/他语引用，属别名不必改，请人工确认",
                      tw_row_number)

    tw_used = sorted(f"{tw_key[0]} {tw_key[1]}" for tw_key in tw_cited)
    tw_listed = sorted(f"{tw_key[0]} {tw_key[1]}" for tw_key in tw_catalog)
    tw_scope = "author_year_text" if tw_cited or tw_catalog else "not_checked"
    return tw_used, tw_listed, tw_scope


def tw_inspect(tw_document, tw_style="auto"):
    tw_rows = tw_visible_rows(tw_document)
    tw_findings = []

    def tw_record(tw_tag, tw_detail, tw_row_number=None):
        tw_findings.append({
            "tw_rule": tw_tag,
            "tw_detail": tw_detail,
            "tw_row": tw_row_number,
            "tw_severity": TW_SEVERITY.get(tw_tag, "human_review"),
            "tw_hint": TW_FALLBACK_HINTS.get(tw_tag, "请人工核对后决定是否需要修改。"),
        })

    tw_shared_checks(tw_rows, tw_record)
    tw_sections = tw_find_sections(tw_rows)
    if len(tw_sections) > 1:
        tw_later = len(tw_sections) - 1
        tw_record("multiple_lists",
                  f"发现 {len(tw_sections)} 个书目区；仅第一个参与核对，其余 {tw_later} 个（含其中全部文献）未校验",
                  tw_sections[1][0])

    # Bibliography bodies may legitimately contain bracketed volume/issue
    # numbers (e.g. "Journal, 10[1], 20-30") or years. Those must not drive
    # citation-style detection, which is based on in-text marks only.
    tw_ref_body_rows = set()
    if tw_sections:
        tw_begin0, tw_depth0 = tw_sections[0]
        tw_end0 = tw_reference_end(tw_rows, tw_begin0, tw_depth0)
        for tw_rn0, _ in tw_rows:
            if tw_begin0 <= tw_rn0 < tw_end0:
                tw_ref_body_rows.add(tw_rn0)
    # Placeholder examples are masked here too, matching the citation scan:
    # an example "(Smith, 2020)" inside 〔补证：…〕 must not decide the style.
    tw_body_rows = [(tw_rn, tw_strip_placeholders(tw_row)) for tw_rn, tw_row in tw_rows
                    if tw_rn not in tw_ref_body_rows]
    tw_numeric_marks = any(TW_BRACKET_NUMBERS.search(tw_row) for _, tw_row in tw_body_rows)
    tw_author_marks = any(TW_PAREN_CITE.search(tw_row) or TW_AUTHOR_CITE.search(tw_row)
                          or TW_CN_AUTHOR_CITE.search(tw_row)
                          for _, tw_row in tw_body_rows)
    if tw_style == "auto":
        tw_style = "apa" if tw_author_marks and not tw_numeric_marks else "gb7714-numeric"
    if tw_style == "apa" and tw_numeric_marks:
        tw_hit_row = next((tw_rn for tw_rn, tw_row in tw_body_rows
                           if TW_BRACKET_NUMBERS.search(tw_row)), None)
        tw_record("style_mismatch", "作者年份体例下发现方括号数字引文", tw_hit_row)
    if tw_style == "gb7714-numeric" and tw_author_marks:
        tw_hit_row = next((tw_rn for tw_rn, tw_row in tw_body_rows
                           if TW_PAREN_CITE.search(tw_row) or TW_AUTHOR_CITE.search(tw_row)
                           or TW_CN_AUTHOR_CITE.search(tw_row)), None)
        tw_record("style_mismatch", "顺序编码体例下发现作者年份引文", tw_hit_row)

    if tw_style == "apa":
        tw_used, tw_listed, tw_scope = tw_inspect_author_year(tw_rows, tw_sections, tw_record)
    else:
        tw_used, tw_listed, tw_scope = tw_inspect_numeric(tw_rows, tw_sections, tw_record)

    tw_context = {
        "tw_rows": tw_rows,
        "tw_sections": tw_sections,
        "tw_style": tw_style,
        "tw_used": tw_used,
        "tw_listed": tw_listed,
        "tw_findings": tw_findings,
        "tw_catalog_texts": tw_numbered_catalog(tw_rows, tw_sections),
    }
    for tw_finding in tw_findings:
        tw_finding["tw_hint"] = tw_build_hint(tw_finding, tw_context)

    tw_must = sum(1 for tw_finding in tw_findings
                  if tw_finding["tw_severity"] == "must_fix")
    tw_human = sum(1 for tw_finding in tw_findings
                   if tw_finding["tw_severity"] == "human_review")
    return {
        "tw_observations": tw_findings,
        "tw_style": tw_style,
        "tw_citation_scope": tw_scope,
        "tw_used_numbers": tw_used,
        "tw_listed_numbers": tw_listed,
        "tw_summary": {"tw_must_fix": tw_must, "tw_human_review": tw_human},
        "tw_notice": "仅检查支持的文本模式与体例；不证明来源真实、论述准确、格式合规或稿件可提交。作者年份解析为启发式，须人工确认。",
    }


def tw_snippet(tw_text, tw_limit=48):
    tw_plain = " ".join(str(tw_text or "").split())
    return tw_plain if len(tw_plain) <= tw_limit else tw_plain[:tw_limit] + "…"


def tw_format_numbers(tw_numbers, tw_limit=8):
    tw_sorted = sorted(tw_numbers)
    tw_shown = ", ".join(f"[{tw_number}]" for tw_number in tw_sorted[:tw_limit])
    return (tw_shown + ("…" if len(tw_sorted) > tw_limit else "")) or "（空）"


def tw_detail_number(tw_detail):
    tw_hit = tw_re.search(r"编号\s*(\d+)", tw_detail)
    return tw_hit.group(1) if tw_hit else None


def tw_quoted(tw_text, tw_limit=30):
    tw_hit = tw_re.search(r"「([^」]*)」", tw_text or "")
    return tw_snippet(tw_hit.group(1), tw_limit) if tw_hit else ""


def tw_line_text(tw_context, tw_item):
    tw_row = tw_item.get("tw_row")
    for tw_rn, tw_row_text in tw_context["tw_rows"]:
        if tw_rn == tw_row:
            return tw_row_text.strip()
    return ""


def tw_numbered_catalog(tw_rows, tw_sections):
    """Re-read the first bibliography for entry text keyed by number."""
    tw_texts = {}
    if not tw_sections:
        return tw_texts
    tw_begin, tw_depth = tw_sections[0]
    tw_end = tw_reference_end(tw_rows, tw_begin, tw_depth)
    tw_current = None
    for tw_rn, tw_row in tw_rows:
        if not (tw_begin < tw_rn < tw_end):
            continue
        tw_hit = tw_re.match(r"^\s*\[(\d+)\]\s*(.*)$", tw_row)
        if tw_hit:
            tw_current = int(tw_hit[1])
            tw_texts[tw_current] = tw_hit[2].strip()
        elif tw_current is not None and tw_row.strip():
            tw_texts[tw_current] += " " + tw_row.strip()
    return tw_texts


def tw_first_citation_order(tw_context):
    """Recover the actual first-seen numeric order from the source lines."""
    tw_rows = tw_context["tw_rows"]
    tw_sections = tw_context["tw_sections"]
    tw_begin = tw_sections[0][0] if tw_sections else None
    tw_end = (tw_reference_end(tw_rows, tw_begin, tw_sections[0][1])
              if tw_sections else len(tw_rows) + 1)
    tw_order = []
    for tw_rn, tw_row in tw_rows:
        if tw_begin is not None and tw_begin <= tw_rn < tw_end:
            continue
        for tw_hit in TW_BRACKET_NUMBERS.finditer(tw_strip_placeholders(tw_row)):
            try:
                tw_values = tw_expand_numbers(tw_hit.group(1))
            except ValueError:
                continue
            for tw_value in tw_values:
                if tw_value not in tw_order:
                    tw_order.append(tw_value)
    return tw_order


def tw_author_year_pairs(tw_labels):
    tw_pairs = []
    for tw_label in tw_labels or []:
        tw_hit = tw_re.match(r"^(.*?)\s+((?:19|20)\d{2}[a-z]?)$", str(tw_label).strip())
        if tw_hit:
            tw_pairs.append((tw_hit.group(1).casefold(), tw_hit.group(2)))
    return tw_pairs


def tw_close_authors(tw_author, tw_pairs, tw_limit=3):
    """Offer only near-identical surnames as candidates, never blind guesses."""
    tw_author = (tw_author or "").casefold()
    tw_scored = []
    for tw_name, tw_year in tw_pairs:
        if tw_name == tw_author:
            tw_score = 0
        elif len(tw_name) >= 3 and len(tw_author) >= 3 and tw_name[:3] == tw_author[:3]:
            tw_score = 1
        elif len(tw_name) >= 2 and tw_author[:2] == tw_name[:2]:
            tw_score = 2
        else:
            continue
        tw_scored.append((tw_score, f"{tw_name} {tw_year}"))
    tw_scored.sort()
    return [tw_label for _, tw_label in tw_scored[:tw_limit]]


def tw_build_hint(tw_item, tw_context):
    """Derive an actionable hint from this finding and whole-document context."""
    tw_tag = tw_item["tw_rule"]
    tw_detail = tw_item.get("tw_detail", "")
    tw_row = tw_item.get("tw_row")
    tw_line = tw_line_text(tw_context, tw_item)
    tw_fallback = TW_FALLBACK_HINTS.get(tw_tag, "请人工核对后决定是否需要修改。")
    tw_at = f"第 {tw_row} 行" if tw_row is not None else "本文"

    if tw_tag == "citation_without_item":
        tw_number = tw_detail_number(tw_detail)
        tw_have = [int(x) for x in tw_context["tw_listed"] if str(x).isdigit()]
        if not tw_number:
            return tw_fallback
        if not tw_have:
            return (f"正文引用 [{tw_number}]，但书目区没有可识别的编号条目；"
                    f"补上该文献或移除引文。")
        tw_near = min(tw_have, key=lambda tw_value: abs(tw_value - int(tw_number)))
        return (f"正文引用 [{tw_number}]，书目区只有 {tw_format_numbers(tw_have)}；"
                f"请补上 [{tw_number}] 的条目，或核对是否为 [{tw_near}] 的笔误。")

    if tw_tag == "catalog_not_used":
        tw_number = tw_detail_number(tw_detail)
        tw_entry = tw_context["tw_catalog_texts"].get(int(tw_number), "") if tw_number else ""
        return (f"编号 [{tw_number}] 的书目「{tw_snippet(tw_entry)}」未在正文出现；"
                f"在相关论述后补引，或删除该条并调整编号。")

    if tw_tag == "catalog_gaps":
        tw_hit = tw_re.search(r"前 20 项：([^\n]+)", tw_detail)
        tw_gaps = tw_hit.group(1).strip() if tw_hit else "（见发现说明）"
        tw_have = [int(x) for x in tw_context["tw_listed"] if str(x).isdigit()]
        return (f"编号 {tw_gaps} 没有对应条目；当前书目为 {tw_format_numbers(tw_have)}，"
                f"补齐缺号或重排编号，并同步正文引用。")

    if tw_tag == "citation_order":
        tw_order = tw_first_citation_order(tw_context)[:6]
        if not tw_order:
            return tw_fallback
        tw_expected = list(range(1, len(tw_order) + 1))
        return (f"正文首次引用顺序为 {' → '.join(map(str, tw_order))}；"
                f"按出现顺序重排为 {' → '.join(map(str, tw_expected))}，或调整引用位置。")

    if tw_tag == "catalog_duplicate_content":
        tw_hit = tw_re.search(r"编号\s*(\d+)\s*与编号\s*(\d+)", tw_detail)
        if not tw_hit:
            return tw_fallback
        tw_entry = tw_context["tw_catalog_texts"].get(int(tw_hit.group(1)), "")
        return (f"编号 [{tw_hit.group(1)}] 与 [{tw_hit.group(2)}] 内容相同"
                f"（「{tw_snippet(tw_entry)}」）；合并为一条并统一正文引用，"
                f"或补齐其中一条的差异字段。")

    if tw_tag == "paren_number_cite":
        tw_mark = tw_re.search(r"「([^」]*)」", tw_detail)
        tw_value = tw_re.search(r"\d+", tw_mark.group(1)) if tw_mark else None
        if not tw_value:
            return tw_fallback
        return (f"{tw_at}的「{tw_mark.group(1)}」若表示引文应改为 [{tw_value.group(0)}]；"
                f"若是列举序号则保留，并在核对说明中注明。")

    if tw_tag == "citation_syntax":
        return (f"{tw_at}的编号写法「{tw_snippet(tw_line, 36)}」无法解析；"
                f"改为 [n]、[n, m] 或 [n-m]，范围须递增且跨度不超过 200 项。")

    if tw_tag in {"bad_catalog_number", "repeated_catalog_number", "catalog_empty_item"}:
        tw_specific = {
            "bad_catalog_number": "把编号改为 1–9999 的正整数并与正文一致",
            "repeated_catalog_number": "为两条文献分配不同编号并同步正文",
            "catalog_empty_item": "补齐题名、作者、出处或删除空编号",
        }[tw_tag]
        return f"{tw_at}的条目「{tw_snippet(tw_line, 36)}」：{tw_specific}。"

    if tw_tag == "style_mismatch":
        tw_target = "[n] 数字编号" if tw_context["tw_style"] == "apa" else "（作者, 年份）作者年份写法"
        return (f"当前判定为 {tw_context['tw_style']}，{tw_at}「{tw_snippet(tw_line, 36)}」"
                f"却用了另一种写法；全篇统一为 {tw_target}，书目格式同步修改。")

    if tw_tag == "multiple_lists":
        tw_locs = "、".join(f"第 {tw_rn} 行" for tw_rn, _ in tw_context["tw_sections"][:5])
        return f"{tw_locs} 都像书目标题；仅第一处参与核对，合并书目区或分别单独核对。"

    if tw_tag in {"catalog_absent", "catalog_unreadable"}:
        tw_format = ("按“作者. (年份). 题名. 出处.”列条目"
                     if tw_context["tw_style"] == "apa" else "以 [n] 起行列条目")
        tw_body = (f"{tw_at}「{tw_snippet(tw_line, 36)}」不是可识别条目；"
                   if tw_tag == "catalog_unreadable" else "")
        return f"{tw_body}补上“参考文献 / References”标题，并{tw_format}。"

    if tw_tag == "author_year_without_item":
        tw_hit = tw_re.match(
            r"作者年份引文\s+(.+?)\s+((?:19|20)\d{2}[a-z]?)\s+没有对应书目", tw_detail)
        if not tw_hit:
            return tw_fallback
        tw_author, tw_year = tw_hit.group(1), tw_hit.group(2)
        tw_candidates = tw_close_authors(
            tw_author, tw_author_year_pairs(tw_context["tw_listed"]))
        if tw_candidates:
            return (f"正文「{tw_author} {tw_year}」无对应条目；书目中有 "
                    f"{'、'.join(tw_candidates)}，请核对是否同一作者（注意 2020a/2020b 区分），"
                    f"或补上该年份条目。")
        return (f"正文「{tw_author} {tw_year}」无对应条目；"
                f"补上该文献，或修正正文作者/年份与已有书目一致。")

    if tw_tag == "author_year_not_used":
        tw_hit = tw_re.match(
            r"书目条目\s+(.+?)\s+((?:19|20)\d{2}[a-z]?)\s+未在正文引用", tw_detail)
        if not tw_hit:
            return tw_fallback
        tw_author, tw_year = tw_hit.group(1), tw_hit.group(2)
        tw_candidates = tw_close_authors(
            tw_author, tw_author_year_pairs(tw_context["tw_used"]))
        if tw_candidates:
            return (f"书目「{tw_author} {tw_year}」未被引用；正文引用了 "
                    f"{'、'.join(tw_candidates)}，请核对是否为同一文献，或在正文补引。")
        return f"书目「{tw_author} {tw_year}」未被引用；在正文补引，或将其从未使用书目中删除。"

    if tw_tag == "author_year_no_year":
        tw_entry = tw_quoted(tw_detail, 36) or tw_snippet(tw_line, 36)
        return (f"{tw_at}的条目「{tw_entry}」未识别到年份；"
                f"按同区条目格式补 (年份)，无法核实则按缺失来源处理。")

    if tw_tag == "author_year_duplicate":
        tw_hit = tw_re.search(r"作者年份条目\s+(.+?)\s+重复", tw_detail)
        tw_label = tw_hit.group(1) if tw_hit else tw_snippet(tw_line, 36)
        return (f"「{tw_label}」在书目区重复；合并为一条"
                f"（2020a/2020b 属不同文献应保留区分），并统一正文引用。")

    if tw_tag == "author_year_unreadable":
        return (f"{tw_at}的「{tw_snippet(tw_line, 36)}」无法识别作者与年份；"
                f"按“作者. (年份). 题名. 出处.”重写。")

    if tw_tag == "corp_author_alias":
        tw_texts = [tw_other["tw_detail"] for tw_other in tw_context["tw_findings"]
                    if tw_other["tw_rule"] == "corp_author_alias"]
        tw_cited = [tw_quoted(x) for x in tw_texts if x.startswith("引文作者")]
        tw_listed = [tw_quoted(x) for x in tw_texts if x.startswith("书目作者")]
        if tw_cited and tw_listed:
            return (f"正文「{tw_cited[0]}」与书目「{tw_listed[0]}」疑似同一机构的不同写法；"
                    f"确认缩写、全称与他语对应关系后统一署名，不必机械改引文。")
        return tw_fallback

    if tw_tag == "open_evidence":
        tw_hit = tw_re.search(r"〔补证\s*[:：]([^〕]*)〕", tw_line)
        tw_what = tw_snippet(tw_hit.group(1), 36) if tw_hit else tw_snippet(tw_line, 36)
        return f"{tw_at}仍有补证「{tw_what}」；补入可核实的材料后再提交，或删除该标记。"

    if tw_tag == "outline_step":
        tw_current = tw_re.match(r"^#{1,6}\s+(.+?)\s*$", tw_line)
        if tw_current:
            tw_previous = ""
            for tw_rn, tw_prev_row in tw_context["tw_rows"]:
                if tw_row is not None and tw_rn < tw_row and tw_prev_row.startswith("#"):
                    tw_previous = tw_prev_row.strip()
            return (f"标题「{tw_snippet(tw_current.group(1), 30)}」层级跳跃"
                    + (f"，上一标题为「{tw_snippet(tw_previous, 30)}」；" if tw_previous else "；")
                    + "补一级中间标题，或降低该标题层级。")
        return tw_fallback

    return tw_fallback


def tw_render_text(tw_payload):
    """Render the same findings as a short, actionable terminal report."""
    tw_lines = [
        f"引文体例：{tw_payload['tw_style']} ｜ 检查范围：{tw_payload['tw_citation_scope']} ｜ "
        f"必须修复：{tw_payload['tw_summary']['tw_must_fix']} ｜ "
        f"人工复核：{tw_payload['tw_summary']['tw_human_review']}"
    ]
    if not tw_payload["tw_observations"]:
        tw_lines.append("未发现本脚本覆盖的问题；仍需人工确认来源、论证与格式。")
    else:
        tw_findings = sorted(
            tw_payload["tw_observations"],
            key=lambda tw_item: (
                0 if tw_item["tw_severity"] == "must_fix" else 1,
                tw_item["tw_row"] is None,
                tw_item["tw_row"] or 0,
            ),
        )
        for tw_title, tw_wanted in (("必须修复", "must_fix"), ("人工复核", "human_review")):
            tw_group = [tw_item for tw_item in tw_findings
                        if tw_item["tw_severity"] == tw_wanted]
            if not tw_group:
                continue
            tw_lines.append(f"【{tw_title}】{len(tw_group)} 项")
            for tw_item in tw_group:
                tw_where = (f"第 {tw_item['tw_row']} 行" if tw_item["tw_row"] is not None
                            else "未定位行")
                tw_lines.append(f"  {tw_where} [{tw_item['tw_rule']}] {tw_item['tw_detail']}")
                tw_lines.append(f"    → 建议：{tw_item['tw_hint']}")
    tw_lines.append(f"提示：{tw_payload['tw_notice']}")
    return "\n".join(tw_lines)


def tw_run_cli():
    tw_options = tw_cli.ArgumentParser(
        description="只读检查 Markdown/纯文本中的引文与占位；不验证学术内容。",
        epilog="退出码：0=未阻断（默认发现问题也返回 0）；1=--require-clean 命中失败口径；2=输入或读取错误。",
    )
    tw_options.add_argument("tw_manuscript", type=tw_Path, metavar="draft.md", nargs="?",
                            help="待检查的 .md/.markdown/.txt 文件；与 --stdin 二选一")
    tw_options.add_argument("--require-clean", action="store_true", dest="tw_require_clean",
                            help="命中 --fail-on 口径时返回 1（默认未启用）")
    tw_options.add_argument("--style", choices=["auto", "gb7714-numeric", "apa"],
                            default="auto", dest="tw_style",
                            help="引用体例；默认 auto 按正文特征推断（含体例混用检查）")
    tw_options.add_argument("--fail-on", choices=["any", "must_fix"], default="any",
                            dest="tw_fail_on",
                            help="--require-clean 的失败口径；默认 any（含人工复核），must_fix 只看必须修复项")
    tw_options.add_argument("--format", choices=["json", "text"], default="json",
                            dest="tw_format",
                            help="输出格式；默认 json 便于程序读取，text 为按严重度分组的可读报告")
    tw_options.add_argument("--stdin", action="store_true", dest="tw_stdin",
                            help="从标准输入读取 UTF-8 文本；与 draft.md 二选一")
    tw_selected = tw_options.parse_args()

    if tw_selected.tw_stdin and tw_selected.tw_manuscript is not None:
        print("输入冲突：draft.md 与 --stdin 只能选一个。", file=tw_sys.stderr)
        return 2
    if not tw_selected.tw_stdin and tw_selected.tw_manuscript is None:
        tw_options.print_usage(file=tw_sys.stderr)
        print("请提供 draft.md，或使用 --stdin 从标准输入读取文本。", file=tw_sys.stderr)
        return 2

    tw_is_text = tw_selected.tw_format == "text"
    if tw_is_text:
        for tw_stream in (tw_sys.stdout, tw_sys.stderr):
            tw_reconfigure = getattr(tw_stream, "reconfigure", None)
            if tw_reconfigure is not None:
                try:
                    tw_reconfigure(encoding="utf-8")
                except (OSError, ValueError):
                    pass

    try:
        if tw_selected.tw_stdin:
            tw_input = getattr(tw_sys.stdin, "buffer", tw_sys.stdin)
            tw_raw = tw_input.read()
            if isinstance(tw_raw, bytes):
                if len(tw_raw) > TW_BYTE_LIMIT:
                    raise ValueError("输入超过 8 MiB")
                tw_document = tw_raw.decode("utf-8-sig")
            else:
                tw_document = tw_raw.lstrip("\ufeff")
        else:
            if tw_selected.tw_manuscript.suffix.lower() not in {".md", ".markdown", ".txt"}:
                raise ValueError("仅支持 .md、.markdown 或 .txt")
            with tw_selected.tw_manuscript.open("rb") as tw_stream:
                tw_octets = tw_stream.read(TW_BYTE_LIMIT + 1)
            if len(tw_octets) > TW_BYTE_LIMIT:
                raise ValueError("输入超过 8 MiB")
            tw_document = tw_octets.decode("utf-8-sig")
        if "\x00" in tw_document:
            raise ValueError("输入含空字符，可能不是文本")
        tw_payload = tw_inspect(tw_document, tw_selected.tw_style)
    except (OSError, UnicodeError, ValueError) as tw_failure:
        if tw_is_text:
            print(f"检查失败：{tw_failure}", file=tw_sys.stderr)
        else:
            print(tw_json.dumps({"tw_read_error": str(tw_failure)}, ensure_ascii=True),
                  file=tw_sys.stderr)
        return 2

    if tw_is_text:
        print(tw_render_text(tw_payload))
    else:
        print(tw_json.dumps(tw_payload, ensure_ascii=True, indent=2))
    if tw_selected.tw_require_clean:
        if tw_selected.tw_fail_on == "must_fix":
            return int(tw_payload["tw_summary"]["tw_must_fix"] > 0)
        return int(bool(tw_payload["tw_observations"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(tw_run_cli())
