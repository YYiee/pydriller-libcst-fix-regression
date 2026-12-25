"""fixreg - 基于 PyDriller 与 LibCST 的缺陷修复提交回归测试实证研究工具包。

模块划分：
    mining    提交元数据采集（PyDriller）+ 文件改动明细汇总，生成冻结快照 data/raw/
    gitutils  批量 git 命令（log --name-status/--numstat、cat-file --batch）
    paths     改动路径规则（is_python / is_test 字段判定）
    commit_classifier  缺陷修复候选的可解释规则分类（成员 B）
    labeling           盲标材料、一致性、参考标签验证（成员 B）
    test_analyzer      LibCST 测试函数/七类断言识别（成员 C）
    stats / plots      统计分析、模型、摘要与图表（成员 D）
    cli                统一命令行入口、日志/退出码、doctor（成员 E）
"""

__version__ = "1.0.0"
