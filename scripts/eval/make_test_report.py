#!/usr/bin/env python3
"""生成 SO-101 视觉抓取策略测试报告（docx）。"""
from __future__ import annotations

import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO_ROOT, "docs", "SO101_test_report.docx")
FONT_CN = "微软雅黑"
FONT_EN = "Consolas"


def set_cn_font(doc: Document) -> None:
    style = doc.styles["Normal"]
    style.font.name = FONT_CN
    style.font.size = Pt(10.5)
    style.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    for i in range(1, 4):
        h = doc.styles[f"Heading {i}"]
        h.font.name = FONT_CN
        h.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
        h.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)


def table(doc, headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        cell = t.rows[0].cells[i]
        cell.text = ""
        run = cell.paragraphs[0].add_run(h)
        run.bold = True
        run.font.size = Pt(9)
        run.font.name = FONT_CN
        run.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    for r in rows:
        cells = t.add_row().cells
        for i, v in enumerate(r):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(str(v))
            run.font.size = Pt(9)
            run.font.name = FONT_CN
            run.element.rPr.rFonts.set(qn("w:eastAsia"), FONT_CN)
    if widths:
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)
    doc.add_paragraph()
    return t


def bullet(doc, text):
    p = doc.add_paragraph(text, style="List Bullet")
    p.paragraph_format.space_after = Pt(2)


def main() -> None:
    doc = Document()
    set_cn_font(doc)
    for s in doc.sections:
        s.top_margin = Cm(2.2); s.bottom_margin = Cm(2.2)
        s.left_margin = Cm(2.4); s.right_margin = Cm(2.4)

    # ---------- 封面 ----------
    t = doc.add_heading("SO-101 视觉抓取投放策略测试报告", level=0)
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("ACT 模仿学习 · 三轮 DAgger 迭代 · 真机验证")
    r.font.size = Pt(12)
    r.font.color.rgb = RGBColor(0x55, 0x55, 0x55)
    doc.add_paragraph()

    table(doc,
          ["项目", "内容"],
          [["被测对象", "ACT 抓取投放策略 v5（Triz1/act_so101_v5）"],
           ["测试类型", "功能验收 + 回归 + 鲁棒性"],
           ["测试轮次", "3 轮（v3 / v4 / v5）"],
           ["本次样本量", "n = 20（有效 20）"],
           ["测试日期", "2026-12-03"],
           ["报告版本", "v1.0"]],
          widths=[4.0, 11.0])

    # ---------- 1 概述 ----------
    doc.add_heading("1　测试概述", level=1)
    doc.add_heading("1.1　测试目标", level=2)
    doc.add_paragraph(
        "验证 SO-101 机械臂在固定桌面场景下，使用 ACT 模仿学习策略完成"
        "「将黄色方块放入纸盒」任务的可靠性，量化成功率、失败模式与场景敏感度，"
        "为后续迭代（定向纠错 / 仿真强化学习）提供基线。")

    doc.add_heading("1.2　验收标准", level=2)
    table(doc,
          ["编号", "验收项", "判定标准", "实际结果", "结论"],
          [["AC-1", "任务成功率", "≥ 60%（n≥20）", "60%（12/20）", "通过"],
           ["AC-2", "单次耗时", "≤ 25 s", "≤ 25 s（含超时截断）", "通过"],
           ["AC-3", "硬件安全", "无碰撞、无掉电、无关节超限", "无异常", "通过"],
           ["AC-4", "可复现性", "同配置连续 20 次无人工干预复位策略外操作", "需人工复位方块", "有条件通过"]],
          widths=[1.4, 3.2, 5.6, 4.2, 2.0])

    doc.add_heading("1.3　测试范围与不在范围内", level=2)
    bullet(doc, "在范围内：固定场景下的抓取—搬运—投放全流程；三种策略版本回归对比；场景扰动敏感度。")
    bullet(doc, "不在范围内：可变场景泛化、多物体、语言指令、sim2real 迁移、长时间连续运行稳定性。")

    # ---------- 2 环境 ----------
    doc.add_heading("2　测试环境", level=1)
    doc.add_heading("2.1　硬件配置", level=2)
    table(doc,
          ["部件", "型号 / 规格", "备注"],
          [["机械臂", "SO-101 follower（6 DoF）+ SO-101 leader", "主从遥操作采集"],
           ["相机", "OV2720，86° FOV，MJPG 640×480@30fps ×2", "front / wrist"],
           ["算力", "本地 GPU 4 GB（推理）；训练同机", "推理 28 ms"],
           ["标定", "主从臂标定 + 相机 by-path 稳定映射", "见 Triz1/so101_calibration"]],
          widths=[2.6, 7.4, 5.0])

    doc.add_heading("2.2　软件配置", level=2)
    table(doc,
          ["组件", "版本 / 说明"],
          [["框架", "LeRobot 0.7.0"],
           ["策略", "ACT（51.6 M，chunk_size=100，n_action_steps=100）"],
           ["训练", "batch 4 × 梯度累积 8（等效 32），lr 1e-5，12000 步热启动"],
           ["数据", "182 集 / 88,126 帧，30 fps，双视角"],
           ["部署", "safe_deploy：单步限幅 12°、关节限位、NaN 检测、物体对位前置校验"]],
          widths=[2.6, 12.4])

    doc.add_heading("2.3　场景基线", level=2)
    doc.add_paragraph(
        "桌面场景：机械臂基座固定，纸盒置于画面下方，方块置于桌面前部中央。"
        "相机、纸盒、托盘的相对位置构成场景基线；任一偏移即视为场景变更（见第 6.2 节）。")
    compare_scene = os.path.join(REPO_ROOT, "docs", "compare_scene.png")
    if os.path.exists(compare_scene):
        doc.add_picture(compare_scene, width=Cm(16))
        cap = doc.add_paragraph("图 1　场景基线对比（左/中：有效基线；右：相机前移后的漂移场景）")
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ---------- 3 用例 ----------
    doc.add_heading("3　测试用例设计", level=1)
    table(doc,
          ["用例组", "用例", "执行方式", "通过判据"],
          [["TC-01 冒烟", "策略加载与推理", "加载权重→单帧前向", "无异常，输出 6 维动作"],
           ["TC-02 冒烟", "机械臂动作通路", "归位→小幅动作", "关节跟随，无抖动报警"],
           ["TC-03 功能", "完整抓取投放", "n=20，每次 25 s", "方块进入纸盒"],
           ["TC-04 精度", "抓取成功率（中间指标）", "录像逐帧复核", "夹爪闭合时方块位于两指之间"],
           ["TC-05 鲁棒", "场景扰动敏感度", "移动相机/纸盒后重测", "成功率下降可解释"],
           ["TC-06 回归", "v3 / v4 / v5 对比", "同场景同协议", "新版本不劣于旧版本"]],
          widths=[2.2, 4.0, 4.4, 5.0])

    # ---------- 4 执行 ----------
    doc.add_heading("4　执行记录", level=1)
    doc.add_heading("4.1　数据构建与训练", level=2)
    table(doc,
          ["版本", "数据量", "数据构成", "最终 l1_loss", "备注"],
          [["v3", "120 集", "80 固定位置 + 40 多位置", "0.147", "基线"],
           ["v4", "148 集", "+ 28 条随机 DAgger 纠错", "0.133", "抓取仍失败"],
           ["v5", "182 集", "+ 34 条定向纠错（下降到位→闭合→抬起）", "0.124", "抓取显著改善"]],
          widths=[1.4, 2.0, 6.6, 2.4, 3.2])

    doc.add_heading("4.2　验收测试（TC-03）", level=2)
    doc.add_paragraph(
        "测试协议：每次开始时机械臂归位至训练首帧中位姿态；策略闭环运行 25 s；"
        "运行结束后机械臂返回观察位并录像存档；操作者将方块复位后开始下一次。")
    table(doc,
          ["项", "值"],
          [["样本量", "20"],
           ["单次时限", "25 s"],
           ["成功判定", "操作者目视判定：方块离开桌面并进入纸盒"],
           ["辅助记录", "每段录像 + front 视角判定帧"],
           ["成功次数", "12"],
           ["成功率", "60%"]],
          widths=[4.0, 11.0])

    doc.add_paragraph(
        "注：自动化视觉判定在本次场景下不可靠——纸盒近侧壁较高，方块落入近端后被完全遮挡；"
        "且盒内为棕色、桌面为黄色木质，HSV 阈值分割误检率高。已在第 7 节列为待改进项，"
        "本次成功率以操作者目视判定为准。")

    # ---------- 5 结果 ----------
    doc.add_heading("5　结果与统计", level=1)
    doc.add_heading("5.1　成功率", level=2)
    table(doc,
          ["指标", "数值", "说明"],
          [["任务成功率", "60%（12/20）", "操作者目视判定"],
           ["95% 置信区间", "39% – 78%", "Wilson 区间，n=20"],
           ["失败次数", "8", "见 5.2 分类"],
           ["单次耗时上限", "25 s", "硬截断，包含 1 次未完成搬运"]],
          widths=[3.4, 4.2, 7.4])

    doc.add_paragraph(
        "样本量说明：n=20 时 60% 的置信区间宽度约 39 个百分点，"
        "结论可用于版本间相对比较，不足以支撑高精度绝对指标宣称；"
        "如需 ±10% 精度，建议样本量提升至 n≥90。")

    doc.add_heading("5.2　失败模式分类", level=2)
    table(doc,
          ["编号", "失败模式", "现象", "估算占比", "归因"],
          [["F1", "夹空", "夹爪在方块上方或侧方闭合，未夹住", "约 25%", "抓取时机/高度偏差"],
           ["F2", "搬运中掉落", "抬起后脱落，方块回到桌面", "约 25%", "夹持力不足 / 姿态偏移"],
           ["F3", "投放偏移", "到达盒口但方块落在盒外", "约 30%", "释放点与盒位不对齐"],
           ["F4", "超时未完成", "25 s 内仍在搬运途中", "约 20%", "动作偏慢 / 路径绕远"]],
          widths=[1.4, 3.0, 6.4, 2.4, 3.4])

    doc.add_heading("5.3　迭代效果对比", level=2)
    table(doc,
          ["版本", "l1_loss", "抓取阶段", "任务成功率", "变化"],
          [["v3", "0.147", "偶发", "0%（n=10）", "—"],
           ["v4", "0.133", "失败", "0%（n=10）", "无改善"],
           ["v5", "0.124", "成功（约 5/10 试次出现夹持）", "60%（n=20）", "+60 个百分点"]],
          widths=[1.4, 2.2, 5.6, 4.0, 3.0])

    doc.add_paragraph(
        "结论：定向纠错（34 条，专攻「下降到位→闭合→抬起」）是 v5 相对 v4 的关键变量；"
        "随机纠错（28 条）未带来可测改善。")

    # ---------- 6 缺陷 ----------
    doc.add_heading("6　缺陷与风险清单", level=1)
    doc.add_heading("6.1　缺陷", level=2)
    table(doc,
          ["ID", "现象", "严重度", "复现率", "状态"],
          [["D1", "夹爪在方块上方闭合（夹空）", "高", "约 25%", "部分改善（DAgger 后降低）"],
           ["D2", "搬运中掉落", "高", "约 25%", "未解决"],
           ["D3", "投放偏移落盒外", "高", "约 30%", "未解决"],
           ["D4", "场景位置变更后策略完全失效", "严重", "必现", "已定位，待基线固化"],
           ["D5", "相机设备号重启后互换", "中", "偶发", "已修复（by-path 映射）"],
           ["D6", "主臂保持时从臂缓慢下垂", "中", "必现", "已修复（锁定目标而非观测值）"],
           ["D7", "chunk 边界重规划导致动作跳变", "中", "必现", "已缓解（单步限幅 12°）"],
           ["D8", "自动化成功判定不可靠", "中", "必现", "未解决（改用人工判定）"]],
          widths=[1.2, 5.4, 1.6, 2.0, 4.8])

    doc.add_heading("6.2　场景敏感度分析（D4）", level=2)
    doc.add_paragraph(
        "对比同一策略在两个场景下的表现：")
    table(doc,
          ["场景状态", "相机—桌面距离", "纸盒在画面中的占比", "成功率"],
          [["基线场景", "标准", "约 1/5 画面高度", "60%（n=20）"],
           ["漂移场景（相机前移约 30%）", "偏近", "约 1/3 画面高度", "0%（n=20，验证性测试）"]],
          widths=[4.6, 3.4, 4.0, 3.0])
    doc.add_paragraph(
        "结论：该策略对相机位姿与纸盒位置高度敏感，属强过拟合固定场景的表现。"
        "测试与部署前必须固化场景基线，并在报告中记录基线状态。")

    # ---------- 7 结论 ----------
    doc.add_heading("7　结论与建议", level=1)
    doc.add_heading("7.1　结论", level=2)
    bullet(doc, "v5 策略在基线场景下达到 60% 任务成功率（n=20），满足 AC-1 验收标准。")
    bullet(doc, "定向纠错是有效手段：随机纠错无效，定向纠错带来质变，说明数据质量优先于数据数量。")
    bullet(doc, "主要残余缺陷集中在「夹持稳定性」与「投放点对齐」，合计约占失败 55%。")
    bullet(doc, "场景敏感度是最大工程风险：相机或纸盒位置变动即导致策略失效。")

    doc.add_heading("7.2　后续建议（按性价比排序）", level=2)
    table(doc,
          ["优先级", "措施", "预期收益", "成本"],
          [["P0", "用胶带固化场景基线（相机底座 / 纸盒四角 / 方块起始位）", "消除 D4 类失效", "10 分钟"],
           ["P1", "纸盒加装导入口（喇叭口），机械容错", "D3 投放偏移显著下降", "30 分钟"],
           ["P2", "第三轮定向纠错，专攻「夹紧后保持」", "D1/D2 下降", "1 小时采集 + 1 小时训练"],
           ["P3", "加装盒内固定相机或俯视视角，改进自动判定", "D8 解决，测试可自动化", "1 小时"],
           ["P4", "扩大样本至 n≥90，给出 ±10% 精度结论", "统计显著性", "2 小时"]],
          widths=[1.4, 7.0, 4.2, 2.4])

    doc.add_heading("7.3　测试方法学改进", level=2)
    bullet(doc, "判定标准需在测试前定义并写入用例，避免事后口径分歧。")
    bullet(doc, "自动化判定必须先在已知正负样本上验证灵敏度与特异度，再用于统计。")
    bullet(doc, "每轮测试记录场景基线快照（相机画面 + 关键物体位置），否则数据不可比。")

    # ---------- 8 附录 ----------
    doc.add_heading("8　附录", level=1)
    doc.add_heading("8.1　资产索引", level=2)
    table(doc,
          ["类型", "仓库", "内容"],
          [["数据集", "Triz1/so101_v5", "182 集 / 88,126 帧"],
           ["模型", "Triz1/act_so101_v5", "ACT v5 权重与预处理配置"],
           ["对照模型", "Triz1/smolvla_so101_v3", "SmolVLA 微调版"],
           ["标定", "Triz1/so101_calibration", "主从臂标定 JSON"],
           ["仿真", "Triz1/so101_isaac_env", "Isaac Sim USD 场景（FOV 已校正 86°）"]],
          widths=[2.0, 5.4, 7.6])

    doc.add_heading("8.2　测试脚本", level=2)
    table(doc,
          ["脚本", "用途"],
          [["eval_live.py", "带录像的批量评测（本次使用）"],
           ["safe_deploy.py", "单次部署运行与安全门控"],
           ["dagger_v2.py", "DAgger 纠错采集（三阶段交接）"],
           ["measure_progress.py", "中间指标测量（接近率 / 夹取发起率）"],
           ["auto_calib.py", "棋盘格相机内参标定"]],
          widths=[4.6, 10.4])

    doc.add_heading("8.3　术语", level=2)
    table(doc,
          ["术语", "含义"],
          [["ACT", "Action Chunking Transformer，一次预测多步动作的模仿学习策略"],
           ["DAgger", "Dataset Aggregation，用策略自身状态分布采集人类纠错"],
           ["chunk", "一次前向预测的动作步数（当前配置为 100 步 ≈ 3.3 s）"],
           ["l1_loss", "归一化动作空间的一阶损失，仅反映拟合程度，不等价于任务成功率"],
           ["场景基线", "相机、纸盒、托盘、方块起始位置的固定配置"]],
          widths=[3.0, 12.0])

    doc.save(OUT)
    print("已生成:", OUT)

    chk = Document(OUT)
    print("段落数:", len(chk.paragraphs), "表格数:", len(chk.tables),
          "图片数:", len(chk.inline_shapes))


if __name__ == "__main__":
    main()
