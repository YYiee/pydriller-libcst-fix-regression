"""fixreg - 基于 PyDriller 与批量 git 的提交数据采集模块。

模块划分：
    mining    提交元数据采集（PyDriller）+ 文件改动明细汇总，生成冻结快照 data/raw/
    gitutils  批量 git 命令（log --name-status/--numstat、cat-file --batch）
    paths     改动路径规则（is_python / is_test 字段判定）

缺陷修复提交识别、LibCST 测试与断言识别、统计分析与命令行集成由其他模块实现。
"""

__version__ = "1.0.0"
