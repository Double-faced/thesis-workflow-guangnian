# 本地检查说明

附带 `scripts/manuscript_lint.py` 使用 Python 3.10+ 标准库。它只读取一个 UTF-8 或 UTF-8 BOM 的 Markdown / 纯文本文件，向终端输出 JSON，不联网、不写回文件，也不验证学术内容。

从本技能目录执行，或把脚本路径替换成当前安装目录中的绝对路径：

```sh
python scripts/manuscript_lint.py /path/to/draft.md                       # JSON（默认，便于程序读取）
python scripts/manuscript_lint.py /path/to/draft.md --format text         # 终端可读报告：分组、行号、改法
python scripts/manuscript_lint.py /path/to/draft.md --require-clean --fail-on must_fix
python scripts/manuscript_lint.py /path/to/draft.md --style gb7714-numeric
python scripts/manuscript_lint.py /path/to/draft.md --style apa
cat /path/to/draft.md | python scripts/manuscript_lint.py --stdin --format text
```

`--stdin` 按 UTF-8（允许 BOM）读取，与 `draft.md` 二选一；同时给出两者返回 2。跨平台管道可能改变编码，拿不准时优先传文件路径。

## 参数与退出码

| 参数 | 取值 | 作用 |
| --- | --- | --- |
| `--style` | `auto`（默认）/ `gb7714-numeric` / `apa` | 引用体例；auto 检测到数字编号优先判为顺序编码，否则判为作者年份 |
| `--require-clean` | 开关 | 有检查项时返回 1（配合 `--fail-on` 决定口径） |
| `--fail-on` | `any`（默认）/ `must_fix` | any：任一检查项即失败；must_fix：仅必须修复项失败，人工复核项不触发 |
| `--format` | `json`（默认）/ `text` | json 输出完整结构化字段；text 输出按严重度分组、带行号与具体改法的终端报告 |
| `--stdin` | 开关 | 从标准输入读取 UTF-8 文本；与 `draft.md` 二选一 |

默认发现问题仍返回 0；文件不存在、编码错误、格式不支持、输入冲突或文件超过 8 MiB 返回 2。`--require-clean` 未启用时，`--fail-on` 只影响帮助说明，不改变退出码。

输出字段：`tw_observations` 列出发现，每条含 `tw_rule`、`tw_detail`、`tw_row`、`tw_severity` 和 `tw_hint`；`tw_severity` 为 `must_fix`（应修复）或 `human_review`（需人工确认），`tw_hint` 由脚本根据本次发现的编号、作者、年份、命中原文行与全文引文清单现场生成（同一规则在不同稿件里提示不同；是线索，不是定论，静态文案仅作未知规则兜底）。`tw_summary` 汇总两类数量；`tw_style` 显示本次采用体例；`tw_citation_scope` 说明检查范围（`numbered_text` / `author_year_text` / `not_checked`）。没有发现仅表示本脚本所覆盖规则未发现问题。

## 可读报告与处理顺序

`--format text` 的典型输出：

```text
引文体例：gb7714-numeric ｜ 检查范围：numbered_text ｜ 必须修复：1 ｜ 人工复核：1
【必须修复】1 项
  第 3 行 [citation_without_item] 编号 3 没有对应书目
    → 建议：在书目区补上该编号的文献，或修正正文编号使其指向已有条目。
【人工复核】1 项
  第 3 行 [citation_order] 正文首次出现的引文编号不是从 1 依次增加；核对所用体例
    → 建议：按正文首次出现的顺序重新编号，或在确认体例后调整引用位置。
提示：仅检查支持的文本模式与体例；不证明来源真实、论述准确、格式合规或稿件可提交。
```

处理顺序：先按 `tw_hint` 修完 `must_fix`，重跑到该类归零；再逐条人工判断 `human_review`，脚本不替你决定编号是否为序号、机构别名是否同一实体。提示中的候选作者、编号和原文片段均取自本稿件，只作排查起点，仍须回原文确认。显示「未定位行」时按规则描述在文中搜索。若 `tw_citation_scope` 为 `not_checked`，不要对外表述为「引用已核对」。

## 覆盖范围

**两种体例通用**
- `〔补证：…〕`、`〔补证:…〕` 占位和 Markdown 标题跳级。
- 独立一行的书目标题（“参考文献”“主要参考文献”“参考书目”“引用文献”“引文”“References”“Reference”“Bibliography”“Works Cited”，大小写不敏感）及其 Markdown 标题；书目区到同级或更高级的下一标题截止，之后的附录仍参与正文扫描。
- 跳过围栏代码、行内代码和 Markdown 数字链接定义。
- `〔补证：…〕` 占位内的示例引文不计入正文引文统计（占位本身仍按 `open_evidence` 报告）；书目区内的方括号数字（如卷期 `10[1]`）与年份不参与体例判定。
- 顺序编码体例下正文的圆括号数字 `(1)` / `（1）` 给出 `paren_number_cite`（human_review）；它也可能是列举序号或年份，须人工确认，年份 `(1990)`–`(2099)` 自动跳过。
- 检测到与声明体例不符的另一种引文写法时给出 `style_mismatch`（must_fix）——体例混用会使正文引文无法被正确核对。
- 多个书目区时给出 `multiple_lists`（must_fix）：仅第一个参与核对，其余书目区内的文献不校验，需合并书目区或分别核对。

**must_fix 规则（应修复，否则文献核对不完整）**
- `catalog_duplicate_content`：两条书目归一化后内容相同，疑为同一文献重复登记。
- `author_year_no_year`：作者年份制书目中，形似条目但识别不到年份的行，无法与正文引文对应。
- `author_year_without_item`：正文作者年份引文无对应书目。
- `author_year_duplicate`：作者年份书目条目重复。
- `citation_without_item` / `catalog_absent` / `catalog_unreadable` / `catalog_empty_item` / `bad_catalog_number` / `repeated_catalog_number` / `citation_syntax`：编号体例下的对应缺失或格式错误。

**顺序编码制（gb7714-numeric）**
- 正文中的 `[1]`、`[1, 3]`、`[2-4]`、`[2–4]`、`[2—4]`、`[1，3]`、`[[1]](链接)` 和 `[1](链接)`。
- 每条书目以 `[数字]` 起行，允许条目内容换行。
- 引用缺少书目、书目未在正文引用、书目编号重复、编号列表存在空缺、正文首次引用顺序不是从 1 递增。
- 没有书目标题但正文有编号引文时明确提示缺少书目区。

**作者年份制（apa）**
- 正文中的 `(Smith, 2020)`、`(Smith et al., 2021)`、`（张三，2020）`、`张三（2020）`、`Smith (2020)` 形式；分号并列的多条引文分别解析。
- 引文前的学术引导词会剥离后再取作者：`see`/`see also`/`cf.`/`e.g.`/`i.e.`/`viz.`/`参见`/`例如` 等不计入作者名；若整串只有引导词（真实姓氏 `See`、`Cf` 等），则保留原文不剥离。书目条目一律不剥引导词。
- 书目区按含作者与年份的段落识别条目，中英文作者名归一化（含 `et al.`、`and`、`&`、`等`、尾点、中文间隔号 `·` 与姓名内空格、复姓、带撇号西文姓、外国作者名缩写）。详见 [GB/T 7714 作者形态识别](gb7714-guide.md)。
- 正文引文无对应书目（`author_year_without_item`）、书目未被正文引用（`author_year_not_used`）、书目条目重复（`author_year_duplicate`）。
- 机构作者缩写与他语/全称别名（如 WHO↔世界卫生组织）无法自动判定，除上述缺失项外另给 `corp_author_alias`（human_review）提示人工确认，不强行建立别名映射。该提示逐条配对判断：仅当正文未匹配引文与书目未引用条目**都存在机构形态作者**时才给出；普通人名不会因为文中别处出现机构名而被误报。

## 人工复核边界

作者年份解析为启发式：依赖段落与作者名的可识别性，复杂排版可能漏检或误配，**发现须人工确认**。脚注、上标、LaTeX、DOCX、PDF 和 RIS 等不做解析或格式合规判断。既无引文也无可识别书目区时标为 `not_checked`，不能作为引用完整证明。

普通方括号数字也可能是数学记法或数据，因此发现须人工确认。HTML 注释、复杂 Markdown、多个书目区，以及上述清单之外的书目标题或引用格式，可能不能正确识别。单个数字只接受 1 至 9999；连续范围最多展开 200 项，超出或倒序会提示检查。检查到一个未支持的写法不代表覆盖了所有未支持写法。

## 回归测试

技能附带 `tests/test_lint.py`（仅用 Python 标准库，无外部依赖），固化机构别名误报修复与历次积累的引文形态预期。改动检查脚本后运行 `python tests/test_lint.py`（加 `-v` 查看用例说明），全部通过再交付；用例失败表示行为回归或预期需随规则更新。

不按关键词判断因果错误或“AI 味”；不猜测书目字段，不要求每篇文章都有期号、页码范围或 DOI。来源真实性、同一研究重复发表、引文是否支持结论、统计正确性及视觉排版均由助手结合材料另行核对。字段级国标合规见 [GB/T 7714 核对清单](gb7714-guide.md)。
