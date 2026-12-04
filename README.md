# 词篇词汇摸底

手机优先的独立词汇审查站。五套页面共享“白底黑字 / 暖纸色”主题、搜索、单点高亮和本机实时保存。

| 入口 | 页面 | 唯一词数 | 路径 |
|---|---|---:|---|
| 中考 | 中考基础摸底 | 1431 | `/` |
| 高考 | 高考增量摸底 | 2212 | `/gaokao/` |
| 四级 | 四级增量摸底 | 1985 | `/cet4/` |
| 高考缺口 | 高考未见于四级摸底 | 646 | `/gaokao-missing-cet4/` |
| 六级 | 六级增量摸底 | 1092 | `/cet6/` |

“中考基础摸底”是既有中考命中范围，不宣称覆盖完整中考大纲。

## 操作

- 点单词一次：黄色高亮，表示“不熟或模糊”
- 再点一次：取消高亮
- 所有状态立即写入浏览器 `localStorage`
- 可搜索单词和来源编号
- 可筛选“全部 / 已高亮 / 未标记”
- “导出高亮”生成 TSV
- 默认白底黑字，可切换暖纸色
- 顶部“← 词篇”返回 `https://<账号>.github.io/cipian/#vocab`

## 固定数据口径

- 四级 PDF：5050 个词目，5048 个唯一拼写。
- 中考大纲与四级 PDF 的交集：1431 个唯一词。
- 高考大纲去掉中考重叠后的增量：2212 个唯一词。
- 四级去掉中考与高考重叠后的独有词：1985 个唯一词。
- 高考大纲中未见于四级：646 个唯一词。
- 646 个高考缺口中同时属于中考：66 个，必须全部保留，不能缩成 580。
- 中考大纲中未见于四级：110 个，仅审计，不设用户入口。
- 六级 PDF：5301 个词目，5296 个唯一拼写。
- 六级与四级、高考、中考分别重叠 4107 / 2714 / 1305 个词。
- 六级与三套词表并集重叠 4204 个词，六级增量固定为 1092 个。
- 禁止使用 2675 或 2858 作为主入口总数。

归一化规则：去首尾空格、转小写、压缩连续空白、统一弯引号；只做精确拼写匹配，不静默合并词形变化。

## 重建与审计

```powershell
py -3.13 tools\scope_audit.py
py -3.13 tools\build_review.py
py -3.13 tools\build_gaokao_review.py
py -3.13 tools\build_cet4_review.py
py -3.13 tools\build_cet6_review.py
py -3.13 -m unittest discover -s tests -v
py -3.13 tools\smoke_reviews.py
```

`scope_audit.json` 固定输出并断言 1431 / 2212 / 1985 / 646 / 1092、110 个中考缺口、66 个交集，以及六级 5301 / 5296 / 4204。失败时脚本非零退出。

`build_cet4_review.py` 一次生成 `/cet4/` 和 `/gaokao-missing-cet4/` 两个独立页面。旧的 2675 / 2858 合并页已移除。

`build_cet6_review.py` 生成 `/cet6/`，页面只显示 1092 个六级增量词。

## 数据来源

- [2026四级词汇闪过 PDF](https://static.beingfine.cn/pdf/bbdc_118518321_20261204170825.pdf)
- [六级词汇闪过 PDF](https://static.beingfine.cn/pdf/bbdc_CET6CHSG_uY5C.pdf)
- [初中英语大纲词汇 XLSX](https://github.com/lilinji/English)
- [高考英语大纲词汇表 XLSX](https://github.com/lilinji/English)
- 每页的 SHA-256 与来源口径见对应 `review_manifest.json`

这些页面只用于个人非商业学习摸底，不代表官方考试大纲。
