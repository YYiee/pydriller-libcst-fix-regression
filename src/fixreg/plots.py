"""D 部分：由统计表生成论文用图（不重新计算比例）。

所有图只读 reports/tables/d_*.csv；图形数字与统计表一致。使用 Agg 后端，
可在无桌面的 Windows/Linux 环境运行::

    python -m fixreg.plots
    python -m fixreg.stats          # 默认同时生成表、summary 与图

图文件：
    d01_overall_rates.png       总体证据构成
    d02_annual_trends.png       年度趋势（2026 仅展示）
    d03_project_differences.png 分项目差异与条件伴随率
    d04_size_gradient.png       非测试源码改动规模与伴随率
    d05_assertion_types.png     新增断言类型构成
    d06_sensitivity.png         敏感性口径对比
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
from matplotlib.patches import Patch
import numpy as np
import pandas as pd

from .stats import ANALYSIS_VERSION, PROJECT_ORDER, SCOPE_ORDER, TABLE_FILENAMES, _p

FIGURE_FILENAMES: Dict[str, str] = {
    "overall": "d01_overall_rates.png",
    "annual": "d02_annual_trends.png",
    "project": "d03_project_differences.png",
    "size": "d04_size_gradient.png",
    "assertions": "d05_assertion_types.png",
    "sensitivity": "d06_sensitivity.png",
}

PRIMARY = "#0B4F6C"
BLUE = "#0072B2"
LIGHT_BLUE = "#56B4E9"
ORANGE = "#D55E00"
GREEN = "#009E73"
PURPLE = "#CC79A7"
GREY = "#6B7280"
GRID = "#D1D5DB"
PROJECT_COLORS = {"pytest": "#0072B2", "requests": "#D55E00", "attrs": "#009E73"}
SCOPE_LABELS = {"all": "全部", "pytest": "pytest", "requests": "requests", "attrs": "attrs"}
FONT_CANDIDATES = ("Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "WenQuanYi Zen Hei", "DejaVu Sans")
FIGURE_DPI = 230


def chosen_font_family() -> str:
    names = {font.name for font in font_manager.fontManager.ttflist}
    return next((name for name in FONT_CANDIDATES if name in names), FONT_CANDIDATES[-1])


def figure_rendering_info() -> Dict[str, Any]:
    """返回写入 manifest 的绘图环境（DPI、字体族与字体文件哈希）。"""
    family = chosen_font_family()
    info: Dict[str, Any] = {"backend": "Agg", "dpi": FIGURE_DPI, "font_family": family}
    try:
        font_path = Path(font_manager.findfont(font_manager.FontProperties(family=[family]), fallback_to_default=False))
        info["font_file"] = font_path.name
        info["font_sha256"] = hashlib.sha256(font_path.read_bytes()).hexdigest()
    except (OSError, ValueError):
        info["font_file"] = None
        info["font_sha256"] = None
    return info


def _configure_style() -> None:
    candidates = list(FONT_CANDIDATES)
    chosen = chosen_font_family()
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": [chosen] + candidates,
            "axes.unicode_minus": False,
            "axes.edgecolor": "#D1D5DB",
            "axes.labelcolor": "#1F2937",
            "axes.titlesize": 12,
            "axes.labelsize": 10,
            "xtick.color": "#374151",
            "ytick.color": "#374151",
            "xtick.labelsize": 9,
            "ytick.labelsize": 9,
            "figure.facecolor": "white",
            "axes.facecolor": "white",
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "savefig.facecolor": "white",
        }
    )


def _save(fig: plt.Figure, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=FIGURE_DPI, bbox_inches="tight", pad_inches=0.16,
                metadata={"Software": "fixreg " + ANALYSIS_VERSION})
    plt.close(fig)
    return path


def _clean_axes(ax: plt.Axes, grid_axis: str = "y") -> None:
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, alpha=0.7)
    ax.set_axisbelow(True)


def _footnote(fig: plt.Figure, text: str, y: float = 0.005) -> None:
    fig.text(0.01, y, text, ha="left", va="bottom", fontsize=8, color=GREY, wrap=True)


def _supfootnote(fig: plt.Figure, text: str) -> None:
    """Put a footnote below the axes and let constrained layout reserve room."""
    fig.supxlabel(text, x=0.01, ha="left", va="bottom", fontsize=8, color=GREY)


def figure_overall(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    overall = tables["overall"].set_index("metric")
    specs = [
        ("has_regression_test", "严格回归测试证据（主结果）", PRIMARY),
        ("has_new_test_function", "有新增测试函数", LIGHT_BLUE),
        ("has_new_assertion", "有新增断言", "#7FB7D9"),
        ("has_test_changes", "有测试文件改动（粗口径）", "#A7B0BB"),
    ]
    rates = np.array([float(overall.loc[key, "rate"]) * 100 for key, _, _ in specs])
    low = np.array([float(overall.loc[key, "ci_low"]) * 100 for key, _, _ in specs])
    high = np.array([float(overall.loc[key, "ci_high"]) * 100 for key, _, _ in specs])
    colors = [color for _, _, color in specs]
    labels = [label for _, label, _ in specs]
    y = np.arange(len(specs))

    fig, ax = plt.subplots(figsize=(10.2, 4.5), layout="constrained")
    ax.barh(y, rates, height=0.58, color=colors, edgecolor="white")
    ax.errorbar(rates, y, xerr=np.vstack([rates - low, high - rates]), fmt="none",
                ecolor="#1F2937", elinewidth=1.4, capsize=4)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(0, min(90, float(high.max()) + 25))
    ax.set_xlabel("占全部修复候选的比例（%）")
    ax.set_title("总体：1,963 条修复候选的回归测试证据", fontsize=15, fontweight="bold", loc="left")
    _clean_axes(ax, "x")
    for index, (_, _, _) in enumerate(specs):
        key = specs[index][0]
        n = int(overall.loc[key, "denominator"])
        k = int(overall.loc[key, "numerator"])
        ax.text(max(high[index], rates[index]) + 1.4, index,
                "%.2f%%  (%s / %s)" % (rates[index], format(k, ","), format(n, ",")),
                va="center", ha="left", fontsize=9, color="#1F2937")
    conditional = overall.loc["has_regression_test_given_test_changes"]
    _supfootnote(fig,
                 "误差线为 Wilson 95%% 置信区间；四个指标不是互斥分类。\n"
                 "若分母限定为有测试改动的 1,114 条候选，严格伴随率为 %.2f%%。"
                 % (float(conditional["rate"]) * 100))
    return _save(fig, out_dir / FIGURE_FILENAMES["overall"])


def figure_annual(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    annual = tables["annual"].loc[tables["annual"]["scope"] == "all"].sort_values("year").reset_index(drop=True)
    project = tables["project_summary"].set_index("scope")
    fig, axes = plt.subplots(2, 1, figsize=(12.2, 8.6), layout="constrained")
    configs = [
        ("fix_share", "fix_share_ci_low", "fix_share_ci_high", "total_commits",
         "A. 预测修复候选占全部非合并提交的比例", BLUE, 25.0, "全部提交数"),
        ("regression_rate", "regression_ci_low", "regression_ci_high", "fix_candidates",
         "B. 修复候选中的严格回归测试伴随率", ORANGE, 85.0, "修复候选数"),
    ]
    for ax, (rate, lowcol, highcol, countcol, title, color, ymax, count_label) in zip(axes, configs):
        x = annual["year"].astype(int).to_numpy()
        value = annual[rate].astype(float).to_numpy() * 100.0
        low = annual[lowcol].astype(float).to_numpy() * 100.0
        high = annual[highcol].astype(float).to_numpy() * 100.0
        complete = annual["is_complete_year"].astype(int).to_numpy() == 1
        ax.axvspan(2025.5, 2026.5, color="#F1F5F9", zorder=0)
        ax.plot(x[complete], value[complete], marker="o", ms=4.6, lw=1.9, color=color, label="年度观测值", zorder=3)
        ax.fill_between(x[complete], low[complete], high[complete], color=color, alpha=0.17, linewidth=0, zorder=1)
        if (~complete).any():
            c = x[~complete][0]
            previous = x[complete][-1]
            ax.plot([previous, c], [value[complete][-1], value[~complete][0]],
                    ls=":", lw=1.5, color=color, zorder=3)
            ax.errorbar([c], [value[~complete][0]],
                        yerr=[[value[~complete][0] - low[~complete][0]], [high[~complete][0] - value[~complete][0]]],
                        fmt="o", mfc="white", mec=color, ecolor=color, capsize=3, zorder=4,
                        label="2026：不完整年度")
            ax.text(c, ymax * 0.955, "不完整", ha="center", va="top", fontsize=8, color=GREY)
        mean_value = float(project.loc["all", rate if rate == "fix_share" else "regression_rate"]) * 100.0
        ax.axhline(mean_value, ls="--", lw=1.1, color=GREY, zorder=2,
                   label="全期均值 %.2f%%" % mean_value)
        ax.set_title(title, loc="left", fontsize=12.5, fontweight="bold")
        ax.set_ylabel("比例（%）")
        ax.set_ylim(0, ymax)
        ax.set_xlim(2006.5, 2026.5)
        ax.set_xticks(x)
        ticklabels = ["%d\n%s" % (year, format(int(count), ",")) for year, count in zip(x, annual[countcol])]
        ax.set_xticklabels(ticklabels, fontsize=7.6)
        ax.tick_params(axis="x", pad=1.5)
        ax.set_xlabel("年份 / 下方数字为%s" % count_label, labelpad=2)
        _clean_axes(ax)
        ax.legend(loc="upper left", ncol=3, fontsize=8, frameon=False)
    fig.suptitle("年度趋势：修复候选占比与严格回归测试伴随率", fontsize=16, fontweight="bold")
    _supfootnote(fig,
                 "各点纵坐标为观测比例；阴影带为 Wilson 95% 置信区间。2026 年是只到快照截止日的部分年份，"
                 "只展示、不参与趋势检验。\n趋势检验的年份项与置信区间见 d_logistic_models.csv。")
    return _save(fig, out_dir / FIGURE_FILENAMES["annual"])


def figure_project(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    project = tables["project_summary"].set_index("scope")
    tests = tables["project_tests"].set_index("analysis_population")
    fig, axes = plt.subplots(1, 2, figsize=(11.8, 5.0), sharey=True, layout="constrained")
    panels = [
        ("A. 全部修复候选", "regression_rate", "regression_ci_low", "regression_ci_high",
         int(tests.loc["all_fix_candidates", "n"]), "regression_rate"),
        ("B. 仅限有测试文件改动的候选", "regression_given_test_changes", "regression_given_test_changes_ci_low",
         "regression_given_test_changes_ci_high", int(project.loc["all", "test_changes"]), "conditional"),
    ]
    for ax, (title, ratecol, lowcol, highcol, n_total, overall_key) in zip(axes, panels):
        rates = np.array([float(project.loc[p, ratecol]) * 100 for p in PROJECT_ORDER])
        low = np.array([float(project.loc[p, lowcol]) * 100 for p in PROJECT_ORDER])
        high = np.array([float(project.loc[p, highcol]) * 100 for p in PROJECT_ORDER])
        colors = [PROJECT_COLORS[p] for p in PROJECT_ORDER]
        x = np.arange(len(PROJECT_ORDER))
        ax.bar(x, rates, width=0.58, color=colors, edgecolor="white")
        ax.errorbar(x, rates, yerr=np.vstack([rates - low, high - rates]), fmt="none",
                    ecolor="#1F2937", elinewidth=1.4, capsize=4)
        for i, p in enumerate(PROJECT_ORDER):
            events = int(project.loc[p, "regression_tests"])
            n = int(project.loc[p, "test_changes"] if overall_key == "conditional" else project.loc[p, "fix_candidates"])
            ax.text(i, max(high[i], rates[i]) + 2.0,
                    "%d / %d\n%.2f%%" % (events, n, rates[i]), ha="center", va="bottom", fontsize=8.5)
        overall = float(project.loc["all", ratecol]) * 100
        ax.axhline(overall, ls="--", lw=1.1, color=GREY)
        ax.set_xticks(x, PROJECT_ORDER, fontsize=10)
        ax.set_ylim(0, 120)
        scope_key = "all_fix_candidates" if overall_key != "conditional" else "test_changing_subset"
        stat = tests.loc[scope_key, "statistic"]
        pvalue = float(tests.loc[scope_key, "p_value"])
        ax.set_title("%s（全体 %.2f%%）" % (title, overall), loc="left", fontsize=12, fontweight="bold")
        ax.text(0.03, 0.955, "χ²=%.2f, df=%d, p%s" % (stat, int(tests.loc[scope_key, "df"]), _p(pvalue)),
                transform=ax.transAxes, ha="left", va="top", fontsize=8.5, color="#374151",
                bbox={"facecolor": "white", "edgecolor": "none", "alpha": 0.88, "pad": 2.0})
    axes[1].tick_params(labelleft=False)
    axes[0].set_ylabel("严格回归测试伴随率（%）")
    _supfootnote(fig,
                 "误差线为 Wilson 95% 置信区间；虚线为对应口径的全体值。A 面板比较全部修复候选。\n"
                 "B 面板分母只取有测试文件改动的候选，显示项目差异主要出现在“是否改测试”这一层。")
    return _save(fig, out_dir / FIGURE_FILENAMES["project"])


def figure_size(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    q = tables["size_quartiles"].copy()
    group_order = ["no_source_change", "Q1", "Q2", "Q3", "Q4"]
    q = q.set_index("size_group").loc[group_order].reset_index()
    rates = q["regression_rate"].astype(float).to_numpy() * 100.0
    low = q["ci_low"].astype(float).to_numpy() * 100.0
    high = q["ci_high"].astype(float).to_numpy() * 100.0
    colors = [GREY, "#9DC3D4", "#6BAED6", "#3182BD", PRIMARY]
    x = np.arange(len(q))
    fig, ax = plt.subplots(figsize=(10.3, 5.0), layout="constrained")
    ax.bar(x, rates, width=0.64, color=colors, edgecolor="white")
    ax.errorbar(x, rates, yerr=np.vstack([rates - low, high - rates]), fmt="none",
                ecolor="#1F2937", elinewidth=1.4, capsize=4)
    ax.set_xticks(x, q["label"].tolist(), fontsize=9)
    ax.set_ylim(0, 80)
    ax.set_ylabel("严格回归测试伴随率（%）")
    ax.set_xlabel("非测试 Python 源码增删行数分组")
    ax.set_title("提交规模与严格回归测试伴随率", fontsize=15, fontweight="bold", loc="left")
    _clean_axes(ax)
    for i, row in q.iterrows():
        ax.text(i, max(high[i], rates[i]) + 1.8,
                "%.2f%%\n%d / %d" % (rates[i], int(row["regression_tests"]), int(row["n"])),
                ha="center", va="bottom", fontsize=8.4)
    _supfootnote(fig,
                 "误差线为 Wilson 95% CI。Q1–Q4 是正源码改动候选的四分位，无源码改动组单独展示。\n"
                 "控制年份和项目后，正值源码规模每翻一倍的伴随优势 OR=1.33（95% CI 1.24–1.42）。")
    return _save(fig, out_dir / FIGURE_FILENAMES["size"])


def figure_assertions(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    at = tables["assertion_types"]
    scopes = ["all", "pytest", "requests", "attrs"]
    core = ["assert", "pytest.raises", "unittest"]
    shares: List[List[float]] = []
    totals: List[int] = []
    for scope in scopes:
        part = at.loc[at["scope"] == scope].set_index("assertion_type")
        total = int(part["added_assertions"].sum())
        totals.append(total)
        counts = [int(part.loc[name, "added_assertions"]) for name in core]
        counts.append(total - sum(counts))
        shares.append([count / total * 100 for count in counts])
    shares_array = np.asarray(shares)
    labels = ["assert", "pytest.raises", "unittest", "其他"]
    colors = [PRIMARY, "#56B4E9", ORANGE, "#B8C0CA"]
    y = np.arange(len(scopes))
    fig, ax = plt.subplots(figsize=(10.5, 4.6), layout="constrained")
    left = np.zeros(len(scopes))
    for j, label in enumerate(labels):
        values = shares_array[:, j]
        ax.barh(y, values, left=left, height=0.6, color=colors[j], edgecolor="white", label=label)
        for i, value in enumerate(values):
            if value >= 5:
                text_color = "white" if j in (0, 1) else "#111827"
                ax.text(left[i] + value / 2, i, "%.1f%%" % value,
                        ha="center", va="center", fontsize=9, color=text_color)
        left += values
    ax.set_yticks(y, ["%s (n=%s)" % (SCOPE_LABELS[scope], format(total, ",")) for scope, total in zip(scopes, totals)])
    ax.invert_yaxis()
    ax.set_xlim(0, 100)
    ax.set_xlabel("新增断言条数占比（%）")
    ax.set_title("新增断言的类型构成（按项目）", fontsize=15, fontweight="bold", loc="left")
    _clean_axes(ax, "x")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=4, frameon=False, fontsize=9)
    _footnote(fig,
              "括号内 n 为该范围新增断言总数。“其他”含 pytest.warns、fail、mock、numpy.testing；"
              "requests 的 unittest 型断言占 43.06%，pytest 与 attrs 为 0。", y=-0.08)
    return _save(fig, out_dir / FIGURE_FILENAMES["assertions"])


def figure_sensitivity(tables: Mapping[str, pd.DataFrame], out_dir: Path) -> Path:
    s = tables["sensitivity"].set_index("analysis_id")
    order = [
        "primary_all_candidates", "high_confidence_only", "exclude_parse_fallback",
        "exclude_2026_partial_year", "exclude_zero_source_churn",
        "has_test_changes_broad", "regression_given_test_changes",
    ]
    s = s.loc[order].reset_index()
    kind_colors = {"primary": PRIMARY, "sensitivity": BLUE, "alternative_outcome": ORANGE,
                   "alternative_denominator": GREEN}
    y = np.arange(len(s))
    fig, ax = plt.subplots(figsize=(12.0, 5.6), layout="constrained")
    primary_rate = float(s.loc[s["kind"] == "primary", "rate"].iloc[0]) * 100.0
    ax.axvline(primary_rate, ls="--", lw=1.1, color=GREY, zorder=0)
    for i, row in s.iterrows():
        rate = float(row["rate"]) * 100.0
        low = float(row["ci_low"]) * 100.0
        high = float(row["ci_high"]) * 100.0
        color = kind_colors.get(row["kind"], GREY)
        marker = "o" if row["kind"] == "primary" else "s"
        ax.errorbar(rate, i, xerr=[[rate - low], [high - rate]], fmt=marker, color=color,
                    ecolor=color, ms=7, capsize=3.5, elinewidth=1.5, zorder=3)
        ax.text(105.0, i, "%.2f%% [%.2f, %.2f]" % (rate, low, high),
                va="center", ha="left", fontsize=8.4, color="#1F2937")
    label_map = {
        "primary_all_candidates": "主口径：全部修复候选",
        "high_confidence_only": "仅高规则置信度",
        "exclude_parse_fallback": "排除解析回退提交",
        "exclude_2026_partial_year": "仅 2007–2025 完整年份",
        "exclude_zero_source_churn": "排除零源码改动候选",
        "has_test_changes_broad": "替代结果：有测试改动",
        "regression_given_test_changes": "条件分母：有测试改动者",
    }
    ax.set_yticks(y, ["%s (n=%s)" % (label_map[aid], format(int(n), ",")) for aid, n in zip(s["analysis_id"], s["n"])])
    ax.invert_yaxis()
    ax.set_xlim(0, 133)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.set_xlabel("严格回归测试伴随率（%）")
    ax.set_title("主口径与候选集内的敏感性对比", fontsize=15, fontweight="bold", loc="left")
    _clean_axes(ax, "x")
    legend_items = [
        Patch(facecolor=kind_colors["primary"], label="主口径"),
        Patch(facecolor=kind_colors["sensitivity"], label="样本敏感性"),
        Patch(facecolor=kind_colors["alternative_outcome"], label="替代结果"),
        Patch(facecolor=kind_colors["alternative_denominator"], label="替代分母"),
    ]
    ax.legend(handles=legend_items, loc="lower right", bbox_to_anchor=(0.75, -0.25), ncol=4,
              frameon=False, fontsize=8)
    _footnote(fig,
              "误差线为 Wilson 95% 置信区间。除主口径外均为候选集内的样本筛选或替代口径；不改 B 标签或 C 定义。"
              "高置信是规则证据强度，不是准确率；“有测试改动”不是同一结果变量。", y=-0.06)
    return _save(fig, out_dir / FIGURE_FILENAMES["sensitivity"])


def generate_from_tables(tables: Mapping[str, pd.DataFrame], out_dir: str | Path) -> List[Path]:
    """Generate all six figures from an in-memory table mapping."""
    _configure_style()
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    builders = [figure_overall, figure_annual, figure_project, figure_size, figure_assertions, figure_sensitivity]
    return [builder(tables, target) for builder in builders]


def load_tables(tables_dir: str | Path) -> Dict[str, pd.DataFrame]:
    directory = Path(tables_dir)
    tables: Dict[str, pd.DataFrame] = {}
    for key, filename in TABLE_FILENAMES.items():
        path = directory / filename
        if not path.exists():
            raise FileNotFoundError("缺少 D 统计表: %s" % path)
        tables[key] = pd.read_csv(path)
    return tables


def generate_all(tables_dir: str | Path = "reports/tables", out_dir: str | Path = "reports/figures") -> List[Path]:
    return generate_from_tables(load_tables(tables_dir), out_dir)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="由 D 的统一统计表生成回归测试伴随率图")
    parser.add_argument("--tables-dir", default="reports/tables", help="D 统计表目录（默认 reports/tables）")
    parser.add_argument("--out-dir", default="reports/figures", help="图片输出目录（默认 reports/figures）")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    paths = generate_all(args.tables_dir, args.out_dir)
    for path in paths:
        print("wrote", path)
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
