# extras/vocal_lang · 可选人声/语言扩展

当前版本以纯器乐为主；本目录不进入默认技能包。

保留的核心接口：
- `ms.vocal.available()` → False
- `ms.vocal.languages()` → 基础语言码
- `ms.author.write_vocal()` 仍可写段结构

实现（语言字典/人声合成/工具）在此目录，接入时把本目录加入
`sys.path`，或按需恢复对应模块。
